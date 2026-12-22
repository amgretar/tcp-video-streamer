"""TCP HEVC with optional USB overlay, or the shared Wi-Fi H.264 picture.

Packet IDs correlate decoder output with input. They never pace playback.
"""

import ctypes
import errno
import select
from collections import deque
from contextlib import contextmanager, ExitStack
import os
import queue
import socket
import threading
from dataclasses import dataclass, replace
from time import perf_counter_ns as now

import av

from gpu_native import GPUError
from hevc import AnnexB
from header_cache import Cache, Startup, BAD, HELP, NEXT
from paths import local_path

MS = 1_000_000
USB_RETRY_NS = 1_000 * MS
USB_DECODER_ERRORS = (GPUError, OSError, RuntimeError, av.FFmpegError, ValueError)

if os.name == "nt":
    _io = ctypes.WinDLL("Ws2_32.dll").ioctlsocket
    _io.argtypes = [ctypes.c_size_t, ctypes.c_long, ctypes.POINTER(ctypes.c_ulong)]
    _io.restype = ctypes.c_int

    def unread(sock):
        n = ctypes.c_ulong()
        return -1 if _io(sock.fileno(), 0x4004667F, ctypes.byref(n)) else n.value
else:
    import array
    import fcntl
    import termios

    def unread(sock):
        n = array.array("i", [0])
        try:
            fcntl.ioctl(sock, termios.FIONREAD, n, True)
            return n[0]
        except OSError:
            return -1


@dataclass(slots=True)
class Stamp:
    session: int
    idx: int
    first: int
    last: int
    ready: int
    pending: int
    size: int
    slices: int
    key: bool
    start: int = 0
    done: int = 0
    clean: bool = False
    corrupt: bool = False
    hw: bool = False
    settings: bytes = b""
    cached: bool = False
    provisional: bool = False


@contextmanager
def video_socket():
    # Only the reader touches Winsock. Every path out of the loop, including
    # a failed connect, goes through shutdown and close before any retry.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            yield sock
        finally:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # Connection already gone, or never established.


class Receiver:
    """One reliable compressed FIFO and a separate latest-decoded-frame mailbox."""

    def __init__(self, opts, native_decoder=None):
        self.opts = opts
        self.native_decoder = native_decoder
        self.failure = None
        self.stop = threading.Event()
        self.workers = []
        self.connected = threading.Event()
        self.released = threading.Event()
        self.reset = threading.Event()
        self.cut = threading.Event()
        self.cut_ns = 0
        self.q = queue.Queue(maxsize=40)
        self.await_key = False
        self.overflows = 0
        self.dropped = 0
        self.events = queue.SimpleQueue()
        self.frames = queue.SimpleQueue()
        self.session = self.total = self.pictures = self.idx = self.errors = 0
        self.pending = -1
        self.buf = self.lastread = 0
        self.status = "Starting"
        self.mode = "Direct GPU"
        self.latest = None
        self.lock = threading.Lock()
        self.headers = False
        self.end = False
        self.recorder = None
        self.cache = None
        self.wifi = opts.source == "wifi"
        # Managed on the Diagnostics thread. Never hold packets, frames or addresses.
        self.wifi_recent = deque(maxlen=60) if self.wifi else None
        # A UDP session lasts for one connection, even if begin() resets
        # the decoder after a queue overflow.
        self.radio = None
        self.allow_flagged = opts.source == "usb"
        self.aux = None
        if opts.source == "usb" and opts.osd:
            from auxiliary import Auxiliary
            self.aux = Auxiliary(opts)
        self.recording_error = False
        # Only the interactive Direct GPU viewer switches in place. A session
        # number ties a switch to a specific, already working stream.
        self.raw_session = None
        self.raw_available = threading.Event()
        self.raw_issue = None

    def toggle_overlay(self, opts):
        """Change the secondary connection without disturbing HEVC or its recorder."""
        enabled = opts.source == "usb" and opts.osd
        if enabled and self.aux is None:
            from auxiliary import Auxiliary
            aux = Auxiliary(opts)
            if self.released.is_set() or self.cut.is_set():
                aux.cut.set()
            self.aux = aux
            aux.start()
        elif not enabled and self.aux is not None:
            aux, self.aux = self.aux, None
            aux.close()

    def enable_recording(self):
        from recorder import Recorder

        self.recorder = Recorder(local_path("recordings"))

    def say(self, s):
        self.status = s
        self.events.put((now(), s))

    def start(self):
        self.workers = []
        if self.aux:
            self.aux.start()
        for fun in [self.decode, self.source]:
            t = threading.Thread(target=self.worker, args=(fun,), daemon=True)
            self.workers.append(t)
            t.start()

    def worker(self, fun):
        try:
            fun()
        except Exception as e:
            import traceback

            traceback.print_exc()
            self.failure = str(e)
            self.say("Worker error: " + self.failure)
            self.end = True
            self.stop.set()

    def close(self):
        self.stop.set()
        if self.aux:
            self.aux.close()
        for t in self.workers:
            if t is not threading.current_thread():
                t.join(1.0)
        if self.recorder:
            self.recorder.close()
        if self.cache:
            self.cache.close()
        if self.native_decoder:
            pair = self.fetch()
            if pair:
                pair[1].close()

    def switch_raw(self, session):
        """Change presentation policy without interrupting the decoder or socket."""
        if session is not None and self.recorder:
            self.recorder.stop()
        with self.lock:
            self.raw_session = session
            self.raw_issue = None
            old, self.latest = self.latest, None
            self.raw_available.clear()
        if old:
            old[1].close()

    def fetch_raw(self):
        with self.lock:
            pair, self.latest = self.latest, None
            self.raw_available.clear()
        return pair

    def fresh_pending(self, tick):
        """Check a Diagnostics frame after a window drag without consuming it."""
        with self.lock:
            if self.latest is None or self.raw_session is not None:
                return False
            tag, _ = self.latest
            origin = tag.first if self.wifi else tag.done
            return tag.session == self.session and tick - origin < 350 * MS

    def fetch(self):
        with self.lock:
            pair = self.latest
            self.latest = None
        return pair

    def push(self, a):
        if (
            self.raw_session == self.session
            and not self.await_key
            and not self.q.full()
        ):
            # Keep every compressed dependency, but skip packet statistics,
            # recorder checks and Stamp allocations in Raw.
            self.q.put_nowait((a, self.session))
            return
        if self.raw_session is None and self.recorder:
            self.recorder.feed(a, self.session)
        self.idx += 1
        if self.q.full() or self.await_key:
            if not self.await_key:
                self.overflows += 1
                self.await_key = True
                self.say(
                    "Fell 40 pictures behind. Recovering video. If still blank, use Reconnect."
                )
                while True:
                    try:
                        self.q.get_nowait()
                        self.dropped += 1
                    except queue.Empty:
                        break
            # Wi-Fi can restart H.264 mid-stream with its current SPS/PPS.
            # Drop any damaged output while references are rebuilding.
            if not a.headers or (not self.wifi and not a.key):
                self.dropped += 1
                return
            self.begin()
            self.say("Fresh picture received. Resuming video.")
        m = Stamp(
            self.session,
            self.idx,
            a.first_vcl_ns,
            a.last_ns,
            a.ready_ns,
            self.pending,
            len(a.data),
            a.slices,
            a.key,
            settings=a.headers if a.key else b"",
            cached=a.cached,
        )
        self.headers = bool(a.headers)
        # Single producer. Only complete groups are abandoned at overload.
        self.q.put_nowait((a, m))

    def begin(self):
        self.await_key = False
        self.session += 1
        self.headers = False
        self.lastread = 0
        with self.lock:
            old, self.latest = self.latest, None
        if old and self.native_decoder:
            old[1].close()
        while True:
            try:
                self.q.get_nowait()
            except queue.Empty:
                break

    def cancelled(self):
        return self.stop.is_set() or self.reset.is_set() or self.cut.is_set()

    def connect(self, sock, addr):
        # Poll nonblocking connect so quit also works during SYN_SENT.
        sock.setblocking(False)
        result = sock.connect_ex(addr)
        if result:
            if result not in (
                errno.EINPROGRESS,
                errno.EWOULDBLOCK,
                errno.EALREADY,
                errno.EINTR,
                10035,
                10036,
                10037,
            ):
                raise OSError(result, "Connection refused or unavailable")
            deadline = now() + 3000 * MS
            while not self.cancelled():
                _, writable, failed = select.select([], [sock], [sock], 0.08)
                if writable or failed:
                    code = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                    if code or failed:
                        raise OSError(code, "Connection refused or unavailable")
                    break
                if now() > deadline:
                    raise TimeoutError("Goggles did not accept the connection")
        if self.cancelled():
            return False
        sock.settimeout(0.1)
        return True

    def source(self):
        if self.wifi:
            from wifi_liveview import stream

            return stream(self)
        self.cache = Cache(self.opts, self.say)
        while not self.stop.is_set():
            if self.cut.is_set():
                self.reset.clear()
                self.released.set()
                self.hold()
                self.say("Connection released. Use Reconnect")
                while not self.stop.is_set() and not self.reset.wait(0.1):
                    pass
            if self.stop.is_set():
                break
            self.released.clear()
            self.reset.clear()
            self.begin()
            addr = (self.opts.host, self.opts.port)
            self.say("Connecting to %s:%d" % addr)
            failure = None
            try:
                p = AnnexB()
                startup = Startup(self.cache, self.say)
                with video_socket() as s:
                    if self.opts.buffer_kib:
                        s.setsockopt(
                            socket.SOL_SOCKET,
                            socket.SO_RCVBUF,
                            self.opts.buffer_kib * 1024,
                        )
                    if not self.connect(s, addr):
                        continue
                    self.connected.set()
                    self.buf = s.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
                    self.say("Connected. Check that the goggles show live video.")
                    t = now()
                    warned = False
                    first = self.idx
                    while not self.cancelled():
                        try:
                            b = s.recv(65536)
                        except socket.timeout:
                            # Do not churn an established session during O4 startup.
                            if now() - t > 6000 * MS and not warned:
                                self.say(
                                    "No video arriving. Check the TCP source and HEVC output."
                                    if self.opts.source == "tcp" else
                                    "No video arriving. Check live view and enable Native Video Output in Visor."
                                )
                                warned = True
                            if now() - t > 30000 * MS:
                                raise TimeoutError("No data for 30 seconds")
                            continue
                        t = now()
                        if not b:
                            raise ConnectionError("Stream closed by goggles")
                        warned = False
                        if self.raw_session is None:
                            self.total += len(b)
                            self.pending = unread(s)
                            self.lastread = t
                        for a in p.feed(b, t):
                            if self.idx == first:
                                self.say("Video data received")
                            if startup is not None:
                                settings = startup.choose(a, a.partial, self.begin)
                                if startup.ready:
                                    startup = None
                                elif not settings:
                                    self.idx += 1
                                    continue
                                elif (
                                    self.raw_session is None
                                    or self.q.full()
                                    or self.await_key
                                ):
                                    a = replace(a, headers=settings, cached=True)
                            self.push(a)
            except (OSError, BufferError, ValueError) as e:
                failure = str(e)
            finally:
                if self.connected.is_set():
                    self.connected.clear()
                    self.say("Video socket closed")
            if failure and not self.cancelled():
                self.say("Retrying TCP: " + failure)
                deadline = now() + 3000 * MS
                while now() < deadline and not self.cancelled():
                    self.stop.wait(0.1)

    def hold(self):
        if self.recorder:
            self.recorder.stop()
        self.cut_ns = now()
        self.say("Disconnected. Use Reconnect")
        try:
            self.q.put((None, self.session), timeout=0.05)
        except queue.Full:
            self.say("Cut while overloaded. Incomplete decoder drain")
        self.cut.clear()

    def raw_picture(self, session, frame):
        """Publish a current decoded frame from the active Raw session."""
        old = None
        with self.lock:
            if self.raw_session == session == self.session:
                old, self.latest = self.latest, None
                if self.wifi and self.radio:
                    self.radio.decoded(frame.is_corrupt, now())
                # Preserve the 2.9 USB behavior during a late join. Wi-Fi
                # and custom TCP must wait for an unflagged Raw surface.
                if frame.is_corrupt and not self.allow_flagged:
                    self.raw_issue = "Decoder flagged damaged pictures"
                else:
                    self.raw_issue = None
                    self.latest = (session, frame)
                    frame = None
                self.raw_available.set()
        if old:
            old[1].close()
        if frame is not None:
            frame.close()

    def decode(self):
        # Keep the decoder's lifetime separate from the TCP session. Closing
        # the stack releases the current handle even on a worker exception.
        with ExitStack() as owner:
            self._decode(owner)

    def _decode(self, owner):
        c = None
        sent = False
        session = -1
        index = {}
        usb = self.opts.source == "usb"
        raw_errors = USB_DECODER_ERRORS if usb else (ValueError,)
        decode_errors = USB_DECODER_ERRORS if usb else (av.FFmpegError, ValueError, RuntimeError)
        retry_at = 0
        bad_packets = 0

        def retry_usb(exc):
            # Never call begin() here. A decoder outage must not reconnect
            # TCP, split a recording or interrupt the independent USB feed.
            nonlocal c, session, sent, retry_at
            with self.lock:
                old, self.latest = self.latest, None
                if self.raw_session is not None:
                    self.raw_issue = "USB video decoder unavailable"
                    self.raw_available.set()
            if old:
                old[1].close()
            c = None
            session = -1
            sent = False
            index.clear()
            owner.close()
            retry_at = now() + USB_RETRY_NS
            self.errors += 1
            self.say("Retrying USB video decoder. " + str(exc)[:120])

        while not self.stop.is_set():
            try:
                a, m = self.q.get(timeout=0.1)
            except queue.Empty:
                continue
            if a is not None and isinstance(m, int):
                # Already running native decoder. Never flush it for a mode switch.
                # Negative tokens distinguish arrival times from positive
                # diagnostic IDs even if outputs cross a mode boundary.
                if m != self.session or m != session or not sent:
                    continue
                try:
                    frames = c.compressed(a.data, -a.first_vcl_ns)
                    bad_packets = 0
                except raw_errors as exc:
                    bad_packets += 1
                    if usb and (not isinstance(exc, ValueError) or bad_packets >= 3):
                        retry_usb(exc)
                        continue
                    clean = False
                    self.raw_issue = "Decoder rejected video input"
                    self.raw_available.set()
                    continue
                for f in frames:
                    if f.pts >= 0:
                        index.pop(f.pts, None)
                        f.close()
                        continue
                    if f.is_corrupt:
                        clean = False
                    elif a.key:
                        clean = True
                    self.raw_picture(m, f)
                continue
            if a is None:
                if m != session or session != self.session or not sent:
                    continue
                try:
                    frames = c.decode(None)
                    done = now()
                except decode_errors as err:
                    if usb:
                        retry_usb(err)
                        continue
                    self.say("Drain failed: " + str(err))
                    continue
            else:
                if m.session != self.session:
                    continue
                if session != m.session:
                    # Drain queued input during the cooldown. The source keeps
                    # reading and recording. Raw returns to Diagnostics first.
                    if retry_at and (now() < retry_at or not a.headers):
                        continue
                    session = m.session
                    radio = self.radio if self.wifi else None
                    if self.wifi:
                        from wifi_join import Join
                        join = Join(radio, self.say)
                    attempts = outputs = 0
                    owner.close()
                    try:
                        c = self.native_decoder(avc=self.wifi)
                    except USB_DECODER_ERRORS as exc:
                        if not usb:
                            raise
                        retry_usb(exc)
                        continue
                    owner.callback(c.close)
                    retry_at = bad_packets = 0
                    self.mode = "Direct GPU"
                    if not a.cached:
                        self.say(
                            "Wi-Fi settings received. Waiting for a stream refresh." if self.wifi
                            else "Video settings received. If still blank, use Reconnect."
                        )
                    sent = False
                    clean = False
                    index.clear()
                    failures = 0
                if not sent and not a.headers:
                    self.say("Waiting for Wi-Fi H.264 settings." if self.wifi else HELP)
                    continue
                if attempts >= 60 and outputs == 0 and not a.key:
                    self.say("Waiting for a decodable Wi-Fi picture." if self.wifi
                             else NEXT if a.cached else HELP)
                    attempts = 0
                attempts += 1
                if self.wifi and not join.finished:
                    candidate = join.consider(a, self.native_decoder)
                    if candidate is not None:
                        owner.close()
                        c = candidate
                        owner.callback(c.close)
                        index.clear()
                        sent = True  # Reference packet included the current SPS/PPS.
                        clean = False
                        failures = 0
                raw = a.data
                params = (7, 8) if self.wifi else (32, 33, 34)
                if not sent and not all(k in a.nal_types for k in params):
                    raw = a.headers + raw
                pkt = av.Packet(raw)
                pkt.pts = (
                    m.idx
                )  # Match the decoded image to its own input even after reordering
                index[m.idx] = m
                while len(index) > 256:
                    del index[next(iter(index))]
                m.start = now()
                try:
                    frames = c.decode(pkt)
                    done = now()
                    sent = True
                    bad_packets = 0
                except decode_errors as e:
                    # Invalid data can be a single damaged packet. Repeated
                    # rejections or a hardware error warrant a fresh decoder.
                    bad_packets += 1
                    if usb and (not isinstance(e, ValueError) or bad_packets >= 3):
                        retry_usb(e)
                        continue
                    failures += 1
                    clean = False
                    self.errors += 1
                    index.pop(m.idx, None)
                    if failures == 1 or failures % 100 == 0:
                        self.events.put((now(), a.codec + ": " + str(e)[:96]))
                        if self.wifi:
                            self.say("Wi-Fi decode error. Check the signal and live view sharing.")
                        else:
                            self.say((BAD if a.key else NEXT) if a.cached else HELP)
                    continue
            for f in frames:
                if session != self.session:
                    f.close()
                    continue
                failures = 0
                if self.native_decoder and (f.pts < 0 or (self.wifi and f.pts == 0)):
                    # Final Raw output released by a diagnostic packet.
                    f.close()
                    continue
                tag = index.pop(f.pts, None)
                if tag is None:
                    f.close()
                    self.errors += 1
                    if self.errors % 100 == 1:
                        self.say("Missing frame ID")
                    continue
                if self.wifi and not join.accept(tag, f.is_corrupt, done):
                    if f.is_corrupt:
                        clean = False
                        self.errors += 1
                        if self.errors % 100 == 1:
                            self.say("Wi-Fi picture incomplete. Waiting for a stream refresh.")
                    f.close()
                    continue
                if tag.cached and (f.is_corrupt or (not clean and not tag.key)):
                    clean = False
                    f.close()
                    if tag.key:
                        self.say(BAD)
                    elif self.status not in (NEXT, BAD):
                        self.say(NEXT)
                    continue
                outputs += 1
                if outputs == 1 and not tag.provisional:
                    self.say("First picture decoded using " + self.mode)
                tag.done = done
                tag.corrupt = bool(f.is_corrupt)
                tag.hw = bool(c.is_hwaccel)
                if tag.corrupt:
                    clean = False
                elif tag.key:
                    clean = True
                tag.clean = clean and not tag.provisional
                if session != self.session:
                    f.close()
                    continue
                if (
                    tag.settings
                    and tag.clean
                    and self.cache
                    and self.raw_session is None
                ):
                    self.cache.confirm(tag.settings)
                self.pictures += 1
                with self.lock:
                    if self.raw_session is not None:
                        f.close()
                        continue
                    old = self.latest
                    self.latest = (tag, f)
                if old:
                    if self.native_decoder:
                        old[1].close()
                    self.frames.put(old[0])
