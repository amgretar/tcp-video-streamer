"""Independent USB Liveview source for the hybrid OSD.

The network worker only assembles compressed pictures and sends ACKs. Software
decode and BGRA conversion stay off both the socket and native display threads.
"""
from collections import deque
from copy import copy
from threading import Condition, Event, Thread
from time import perf_counter_ns as now

import av

import liveview
from usb_recovery import PairRecovery


MAX_AGE_NS = 120_000_000
LIVE_GAP_NS = 1_000_000_000
START_GAP_NS = 4_000_000_000
# A mid-stream join can span many seconds of dependent pictures. Preserve
# decoder history only while real AVC pictures continue to reach the queue.
REFRESH_LIMIT_NS = 30_000_000_000
IDR_DECODE_NS = 250_000_000


class _SessionEvents(deque):
    """Bounded USB session transitions, drained by Diagnostics."""
    put = deque.append


class Auxiliary:
    def __init__(self, opts):
        self.opts = copy(opts)
        self.stop, self.cut, self.reset = Event(), Event(), Event()
        self.connected, self.released = Event(), Event()
        self.events = _SessionEvents(maxlen=16)
        self.raw_session = None
        self.total = self.lastread = self.buf = 0
        self.pending = -1
        self.status = "Starting USB OSD"
        self.session = self.count = self.rejected = 0
        self.restarts = 0
        self.inputs = self.idrs = 0
        self._last_input = self._first_idr = None
        self.waiting_refresh = False
        self._last_clean = None
        self.link = self.latest = None
        self.previews = self.comparisons = self.best_match = 0
        self._preview = self._last_preview = None
        self._input_losses = self._input_headers = None
        self._allow_preview = bool(getattr(opts, "osd", False))
        self._ready = Condition()
        self._pictures = deque(maxlen=6)
        self._generation = 0
        self._workers = []

    def start(self):
        for target in (self._decode, self._source):
            worker = Thread(target=target, name="OSD" + target.__name__, daemon=True)
            worker.start()
            self._workers.append(worker)

    def close(self):
        self.stop.set()
        self.reset.set()
        with self._ready:
            self._discard()
        for worker in self._workers:
            worker.join(1.0)

    def fetch(self):
        """A non-consuming snapshot. Never wait for the shared feed."""
        item = self.latest
        if (item and item[0] == self.session and self.connected.is_set()
                and not self.cancelled() and 0 <= now() - item[1] <= MAX_AGE_NS):
            return item
        return None

    def _losses(self):
        link = self.link
        return getattr(getattr(link, "units", None), "lost", 0), getattr(link, "invalid", 0)

    def fetch_preview(self):
        """Diagnostics only. Use a distinct GPU history and never promote to fetch()."""
        entry = self._preview
        if entry is not None:
            generation, losses, item = entry
            if (generation == self._generation and self._first_idr is None
                    and self._last_clean is None and self.connected.is_set()
                    and not self.cancelled() and losses == self._losses()
                    and 0 <= now() - item[1] <= MAX_AGE_NS):
                return item
        return None

    def _withdraw(self, tick, reason):
        if self._preview is not None:
            self._event(tick, "Withdrew unverified OSD. " + reason)
            self.say("USB OSD waiting for a keyframe.")
        self._preview = self._last_preview = None

    def _source(self):
        while not self.stop.is_set():
            try:
                liveview.stream(self)
            except Exception as exc:
                # Normal link errors are already handled by liveview.stream.
                self.connected.clear()
                self.say(f"USB OSD retrying. {exc}")
                self.stop.wait(1.0)

    def cancelled(self):
        return self.stop.is_set() or self.cut.is_set() or self.reset.is_set()

    def say(self, message):
        self.status = message

    def _discard(self):
        # Called under _ready. Invalidate even a conversion already in progress.
        self._generation += 1
        self._pictures.clear()
        self._withdraw(now(), "Decoder reset.")
        self._input_losses = self._input_headers = None
        self.latest = None
        self._ready.notify()

    def hold(self):
        with self._ready:
            self._discard()
            self.say("USB OSD disconnected")
            self.cut.clear()

    def begin(self):
        with self._ready:
            self._discard()
            self._last_clean = None
            self.inputs = self.idrs = self.previews = self.comparisons = self.best_match = 0
            self._last_input = self._first_idr = None
            self.waiting_refresh = False
            self.session += 1
            self.total = self.lastread = 0

    def drain_events(self):
        # Single consumer. No locks on the GUI thread or disk work on UDP.
        while self.events:
            yield self.events.popleft()

    def _event(self, tick, text):
        self.events.put((tick, f"USB OSD session {self.session}. {text}"))

    def check_video(self, tick, first_video):
        """Called by the UDP worker, even when the Windows GUI is busy.

        A link can keep replying indefinitely with unusable H.264. Rejoin
        only that link. Never extend the lifetime of the displayed picture.
        """
        with self._ready:
            if self.cancelled() or not self.connected.is_set():
                return
            last = self._last_clean
            if last is not None:
                if tick - last < LIVE_GAP_NS:
                    return
                reason = "Lost clean output"
            elif tick - first_video < START_GAP_NS:
                return
            elif self._first_idr is not None:
                # A keyframe may have arrived just before this check. Let
                # the decoder publish it before discarding its generation.
                if tick - self._first_idr < IDR_DECODE_NS:
                    return
                reason = "No clean output after IDR"
            elif self._last_input is None or tick - self._last_input >= LIVE_GAP_NS:
                reason = "No recent H.264 pictures"
            elif self._last_preview is not None and tick - self._last_preview < LIVE_GAP_NS:
                # Do not interrupt a converged feed just to request a keyframe.
                return
            elif tick - first_video >= REFRESH_LIMIT_NS:
                reason = "No initial refresh within 30 seconds"
            else:
                if not self.waiting_refresh:
                    self.waiting_refresh = True
                    self._event(tick, "Mid-stream join. Waiting for a USB keyframe.")
                self.say("USB OSD waiting for a keyframe.")
                return
            self.restarts += 1
            self.waiting_refresh = False
            self._event(tick, f"Rejoining. {reason}. {self.inputs} inputs, {self.idrs} IDRs.")
            self.say("Reconnecting USB OSD. No clean picture.")
            self.reset.set()
            self._discard()

    def push(self, picture):
        with self._ready:
            if self.cancelled():
                return
            if len(self._pictures) == self._pictures.maxlen:
                # A dropped reference invalidates dependent pictures.
                self._discard()
                self.say("USB OSD fell behind. Resuming live video.")
            if self._allow_preview and self._last_clean is None and self._first_idr is None:
                losses = self._losses()
                if self._input_losses is not None and (
                        self._input_losses != losses or self._input_headers != picture.headers):
                    self._discard()
                    self._event(picture.ready_ns, "Restarting OSD comparison after gap or header change.")
                self._input_losses, self._input_headers = losses, picture.headers
            # Only a newly parsed picture counts. Control replies, duplicate
            # fragments and header-only traffic must not postpone a retry.
            self.inputs += 1
            self._last_input = picture.ready_ns
            if picture.key:
                self.idrs += 1
                if self._first_idr is None:
                    self._first_idr = picture.ready_ns
                    self._withdraw(picture.ready_ns, "Received IDR.")
                    self.waiting_refresh = False
                    self._event(picture.ready_ns, f"First IDR at input {self.inputs}.")
            self._pictures.append(picture)
            self._ready.notify()

    def _decode(self):
        decoder = None
        generation = -1
        pair = None
        while True:
            with self._ready:
                while not self._pictures and not self.stop.is_set():
                    if generation != self._generation:
                        decoder = pair = None
                    self._ready.wait()
                if self.stop.is_set():
                    return
                picture = self._pictures.popleft()
                if generation != self._generation:
                    decoder = pair = None
                    received = 0
                    generation = self._generation
            try:
                data = picture.data
                if decoder is None:
                    decoder = av.CodecContext.create("h264", "r")
                    decoder.thread_count = 3
                    decoder.thread_type = "SLICE"
                    # Permit a mid-stream start, but check every output below.
                    flags = av.codec.context.Flags
                    decoder.flags |= flags.low_delay | flags.output_corrupt
                    if not (7 in picture.nal_types and 8 in picture.nal_types):
                        data = picture.headers + data
                packet = av.Packet(data)
                packet.pts = picture.first_vcl_ns
                for frame in decoder.decode(packet):
                    self.count += 1
                    self._publish(generation, frame)
            except Exception as exc:
                decoder = pair = None
                received = 0
                with self._ready:
                    if generation == self._generation and self.connected.is_set():
                        self.latest = None
                        self.rejected += 1
                        self._withdraw(now(), "Main decoder error.")
                        self.say(f"USB OSD decode retry. {exc}")
                continue
            received += 1
            if (not self._allow_preview or received < 8 or self._first_idr is not None
                    or self._last_clean is not None or generation != self._generation):
                pair = None
                continue
            # Ordinary AVC decoding always runs first. Temporary decoder
            # failures cannot tear it down or make its output appear clean.
            try:
                if pair is None:
                    pair = PairRecovery()
                    self._event(now(), "Comparing two USB OSD reference histories.")
                frame = pair.decode(picture)
                self._publish_preview(generation, frame, pair.matches, pair.count > 0)
                if not pair.decoders:
                    # Unsupported stream or discontinuity. Bound repeated setup work.
                    received = 0
            except Exception as exc:
                pair = None
                received = 0
                with self._ready:
                    if generation == self._generation:
                        self._withdraw(now(), "Comparison error.")
                        self._event(now(), f"OSD comparison unavailable. {exc}")

    def _publish_preview(self, generation, frame, matches, compared):
        with self._ready:
            if generation != self._generation:
                return
            if compared:
                self.comparisons += 1
                self.best_match = max(self.best_match, matches)
            if frame is None:
                self._withdraw(now(), "No current match.")
                return
            if self._pictures or not self._can_preview(frame.pts, now()):
                return
        bgra = frame.reformat(format="bgra")
        with self._ready:
            tick = now()
            if generation != self._generation or self._pictures or not self._can_preview(frame.pts, tick):
                return
            if self._preview is None:
                self._event(tick, f"Unverified USB OSD available at input {self.inputs}. Waiting for keyframe.")
            self._preview = generation, self._input_losses, (-self.session, frame.pts, bgra)
            self._last_preview = tick
            self.previews += 1
            self.say("USB OSD unverified. Waiting for a keyframe.")

    def _can_preview(self, first, tick):
        return (self.connected.is_set() and not self.cancelled()
                and self._first_idr is None and self._last_clean is None
                and self._input_losses == self._losses()
                and first is not None and 0 <= tick - first <= MAX_AGE_NS)

    def _publish(self, generation, frame):
        first = frame.pts
        with self._ready:
            if generation != self._generation or not self.connected.is_set():
                return
            if frame.is_corrupt:
                self.rejected += 1
                self.latest = None
                if not self.waiting_refresh and self._preview is None:
                    self.say("Damaged USB OSD. Waiting for a clean picture.")
                return
            # Keep decoding references when behind, but skip costly conversions.
            if first is None or now() - first > MAX_AGE_NS or self._pictures:
                return
        bgra = frame.reformat(format="bgra")
        with self._ready:
            tick = now()
            if (generation == self._generation and self.connected.is_set()
                    and not self.cancelled() and 0 <= tick - first <= MAX_AGE_NS):
                self.latest = (self.session, first, bgra)
                if self._last_clean is None:
                    self._withdraw(tick, "Clean decoder took over.")
                    self._event(tick, f"First clean publication. {self.inputs} inputs, {self.idrs} IDRs.")
                    self.waiting_refresh = False
                self._last_clean = tick
                self.say("USB OSD live")
