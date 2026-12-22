"""DJI Wi-Fi Liveview. Share only packet parsing and reassembly with USB.

Keep the original 3.0 wireless handshake and periodic ACK type.
The wired adapter binding and USB session parameters belong to liveview.py.
"""
import socket
import struct
from time import perf_counter_ns as now

import av

from liveview import AVC, MS, SEQ, Session as BaseSession, distance, message
from wifi_adapter import IP_UNICAST_IF, bind_wifi
from wifi_timing import SocketTiming


INIT = bytes.fromhex(
    "64006400c0051400000a00 64006400c00514000064001400 6400c00514000064000101040a02"
)


class PictureStall(TimeoutError):
    """The link carries video, but no usable decoded pictures."""


class Session(BaseSession):
    def __init__(self, patience=5):
        super().__init__()
        # Give the first refresh extra time to collect late parts. Complete
        # units still leave immediately. Restore the steady-state budget on output.
        self.units.gap_wait = 100 * MS
        self.binding = ""
        self.patience = patience
        self.first_reply = self.first_video = self.last_video = 0
        self.usable = self.damaged = self.last_good = self.idrs = 0
        self.primed = self.warmed = self.previews = self.last_preview = 0
        self.last_warm = 0
        self.hellos = self.soft_retries = 0
        self.controls = 0
        self.last_progress = 0
        self.retired = self.expirations = self.resumed = 0
        self.waiting_resume = False
        self.sender_end = None
        self.interface = 0
        self.status_end = None
        self.status_tick = 0
        self.probe_end = None
        self.probe_round = self.probe_tick = 0
        self.probes = self.tail_ids = self.tail_returns = 0
        self.requested = set()
        self.timing = None
        self.sample_start = self.longest_gap = 0

    def sample_timing(self, r, tick, final=False):
        """The sole socket reader publishes only aggregate counts and durations."""
        if self.timing is None:
            return
        elapsed = tick - self.sample_start
        if elapsed < 1000 * MS and not final:
            return
        if self.last_progress:
            self.longest_gap = max(self.longest_gap, tick - self.last_progress)
        gap = f"{self.longest_gap/MS:.1f} ms" if self.last_progress else "unknown"
        msg = (f"Wi-Fi timing {r.session} over {elapsed/MS:.1f} ms, {self.timing.summary()}, "
               f"max fresh fragment gap {gap}. Link totals {self.packets} video packets, "
               f"{self.controls} controls, {self.units.duplicates} duplicates, "
               f"{self.units.lost} gaps, {self.units.recovered} retransmissions, "
               f"{self.units.late_resends} late, {self.requests} requests, "
               f"{self.usable} usable, {self.previews} provisional, {self.damaged} damaged.")
        r.events.put((tick, msg))
        self.sample_start = tick
        self.longest_gap = 0

    def hello(self):
        return message(self.id, 0, struct.pack("<H", self.seed) + INIT)

    def receive(self, data, tick):
        duplicates = self.units.duplicates
        before = self.holes()
        ack = super().receive(data, tick)
        if ack is None:
            return None
        kind = data[6]
        if kind in (1, 2):
            # A sender hint must never advance the receiver's upper bound.
            self.sender_end = struct.unpack_from("<H", data, 10)[0] & SEQ
        if kind == 1:
            self.status_end, self.status_tick = self.sender_end, tick
            return 4
        if kind == 2 and self.units.duplicates == duplicates:
            if self.last_progress:
                self.longest_gap = max(self.longest_gap, tick - self.last_progress)
            self.last_progress = tick
            if self.requested:
                seq = struct.unpack_from("<H", data, 4)[0] & SEQ
                if seq in self.requested:
                    self.requested.remove(seq)
                    self.tail_returns += 1
                if distance(self.video.end, self.probe_end) > 64:
                    self.requested.clear()
            # Report repairs as well as new gaps, including middle fragments.
            if self.holes() != before:
                return 4
        return ack

    def tail_count(self, tick):
        """Look for missing originals beyond the last observed packet."""
        if (not self.last_progress or tick - self.last_progress < 16*MS
                or self.waiting_resume or self.holes()):
            return 0
        end = self.video.end
        if end != self.probe_end:
            self.probe_end, self.probe_round = end, 0
            self.requested.clear()
        if self.probe_round >= 3 or (self.probe_round and tick - self.probe_tick < 32*MS):
            return 0
        # The fragment count establishes the tail of an incomplete unit.
        # A fresh status can also identify a fully missing subsequent burst.
        for base, unit in self.units.pending.items():
            index = distance(end, base)
            if 0 <= index < unit.count - 1:
                return min(16, unit.count - index - 1)
        if self.status_end is not None and tick - self.status_tick <= 200*MS:
            ahead = distance(self.status_end, end)
            if 0 < ahead <= 128:
                return min(16, ahead)
        return 0

    def ack(self, kind=4, tick=None):
        count = self.tail_count(tick) if tick is not None else 0
        if not count:
            return super().ack(kind)
        # Preserve both observed frontiers. Only the ordered missing list
        # contains the additional IDs. No guessed bytes enter the parser.
        window = self.video
        ids = [(window.end + 8*i) & SEQ for i in range(1, count+1)]
        self.probe_round += 1
        self.probe_tick = tick
        self.probes += 1
        self.requests += count
        self.tail_ids += count
        self.requested.update(ids)
        video = struct.pack("<HHH" + "H"*count, window.start, window.end, count, *ids)
        tail = struct.pack("<5H", self.seed, self.seed, 0, 0, 0)
        return message(self.id, 4, video + self.control.encode() + tail)

    def holes(self):
        return distance(self.video.end, self.video.start) - len(self.video.stored)

    def retire(self, floor):
        # Drop a prefix only. Remaining requests must begin at the first gap.
        before = self.holes()
        self.video.advance(floor)
        self.retired += before - self.holes()

    def feedback(self, tick):
        """After draining, ask only for fragments that can still be used."""
        q, window = self.units, self.video
        if not window.started or q.next is None:
            return False
        changed = False
        floor = (q.next - 8) & SEQ
        if distance(floor, window.start) > 0 and distance(window.end, floor) >= 0:
            self.retire(floor)
            changed = True
        # No complete successor can release a partial tail. Give it more
        # time than a normal gap, then release the window on this socket.
        if ((q.pending or window.stored) and self.last_progress
                and tick - self.last_progress >= 200*MS):
            self.retire(window.end)
            q.pending.clear()
            q.next = (window.end + 8) & SEQ
            q.lost += 1
            self.expirations += 1
            self.waiting_resume = True
            self.requested.clear()
            changed = True
        return changed

    def keep_connection(self, tick):
        """R must not discard a working reference chain. K always releases it."""
        fresh = max(self.last_good, self.last_preview, self.last_warm, self.first_video)
        if (fresh and self.last_progress and tick - self.last_progress < 3000*MS
                and tick - fresh < 3000*MS):
            self.soft_retries += 1
            return True
        return False

    def previewed(self, tick):
        self.last_preview = tick
        self.previews += 1
        self.units.gap_wait = 50 * MS

    def decoded(self, damaged, tick):
        # Called by the decoder for both Diagnostics and Raw on this link.
        if damaged:
            self.damaged += 1
        else:
            self.last_good = tick
            self.usable += 1
            self.units.gap_wait = 50 * MS
            if self.usable >= 30:
                self.patience = 5

    def check_progress(self, tick, last_reply, start):
        if self.last_video and tick - self.last_video >= 3000*MS:
            if tick - last_reply >= 3000*MS:
                raise TimeoutError("No reply. Check the goggles Wi-Fi connection and Share Liveview.")
            raise TimeoutError("Wi-Fi video stopped for 3 seconds. Rejoining Liveview.")
        if self.last_progress and tick - self.last_progress >= 3000*MS:
            raise TimeoutError("No new Wi-Fi fragments for 3 seconds. Rejoining Liveview.")
        if tick - (last_reply or start) >= 5500*MS:
            raise TimeoutError("No reply. Check the goggles Wi-Fi connection and Share Liveview.")
        if not self.first_video:
            if self.first_reply and tick - self.first_reply >= 12000*MS:
                raise TimeoutError("No video. Check the air unit and live view sharing.")
            return
        # Allow a stalled transport to report its own cause. An isolated
        # corrupt P-frame must never trigger a new join by itself.
        # An active mid-stream join can go many seconds without an IDR.
        # Keep its decoder alive while reference pictures are rebuilding.
        last_picture = max(self.last_good, self.last_preview)
        joining = (self.damaged or self.primed) and not last_picture and not self.idrs
        limit = max(15, self.patience) if joining else self.patience
        # A slow link can take longer than 15 s to supply 48 real pictures.
        # Only the bounded warm-up can extend the initial join this way.
        progress = last_picture or self.last_warm or self.first_video
        if (tick - self.last_video < 500*MS and tick - progress >= limit*1000*MS):
            raise PictureStall(f"No usable Wi-Fi picture for {limit} seconds. Rejoining Liveview.")

    def statistics(self):
        return (f"{self.binding or 'No Wi-Fi binding'}, {self.controls} control replies, "
                f"{self.idrs} IDR pictures, {self.usable} usable, {self.damaged} damaged, "
                f"{self.requests} missing sequence requests, {self.units.late_resends} late retransmissions, "
                f"{self.holes()} pending holes, {self.retired} retired, "
                f"{self.expirations} tail expirations, {self.resumed} in-session resumptions, "
                f"receiver end {self.video.end}, sender end {self.sender_end}, "
                f"{self.probes} tail requests, {self.tail_ids} requested tail IDs, "
                f"{self.tail_returns} requested tail arrivals, {self.hellos} hellos, "
                f"{self.primed} neutral starts, {self.warmed} warm-up pictures, "
                f"{self.previews} provisional pictures, {self.soft_retries} retained retries")


def run_link(r, patience=5):
    """Select and pin the local Wi-Fi endpoint anew on every attempt."""
    opts = r.opts
    peer = f"{opts.host}:{opts.port}"
    link = Session(patience)
    r.radio = link
    parser = AVC(earliest=True)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, (opts.buffer_kib or 4096)*1024)
        link.binding = bind_wifi(sock, opts.host)
        if not link.binding.startswith("Loopback"):
            try:
                link.interface = sock.getsockopt(socket.IPPROTO_IP, IP_UNICAST_IF)
            except OSError:
                pass  # Optional diagnostics must not prevent an already bound join.
        sock.connect((opts.host, opts.port))
        sock.settimeout(0.008)
        r.buf = sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
        r.pending = -1
        r.say(f"Waiting for {peer} via {link.binding}. Check Share Liveview.")
        link.timing = SocketTiming()
        start = link.sample_start = now()
        last_reply = next_ack = next_hello = 0
        warned = False
        waiting_headers = True
        while not r.cancelled():
            tick = now()
            if not last_reply and tick >= next_hello:
                sock.send(link.hello())
                link.hellos += 1
                next_hello = tick + 250*MS
            link.check_progress(tick, last_reply, start)
            if last_reply and tick - (link.last_video or link.first_reply) > 2200*MS and not warned:
                r.say("Goggles replied. Waiting for video. Check Share Liveview and the camera.")
                warned = True
            ack = None
            before = now()
            try:
                data = sock.recv(65535)
            except socket.timeout:
                tick = now()
                link.timing.observe(before, tick, None)
            else:
                tick = now()
                link.timing.observe(before, tick, sock)
                ack = link.receive(data, tick)
                if ack is not None:
                    if not last_reply:
                        link.first_reply = tick
                        r.connected.set()
                        r.say("DJI Liveview connected. Waiting for H.264 video.")
                        r.events.put((tick, f"Wi-Fi handshake accepted after {link.hellos} "
                                      f"requests in {(tick-start)/MS:.1f} ms."))
                    last_reply = tick
                    if data[6] == 2:
                        if not link.first_video:
                            link.first_video = tick
                            r.say("Receiving Wi-Fi packets. Waiting for H.264 settings.")
                        link.last_video = tick
                        warned = False
                        if r.raw_session is None:
                            r.total += len(data)-20
                            r.lastread = tick
                    else:
                        link.controls += 1
            # Update the ACK frontier after reassembly but before codec work.
            ready = tuple(link.units.drain(tick)) if link.units.pending else ()
            if ready and link.waiting_resume:
                link.resumed += 1
                link.waiting_resume = False
            if link.feedback(tick):
                ack = 4
            if last_reply and (ack or tick >= next_ack):
                sock.send(link.ack(ack or 4, tick))
                next_ack = tick + 16*MS
            if tick - link.sample_start >= 1000 * MS:
                link.sample_timing(r, tick)
            if waiting_headers and link.first_video and tick-link.first_video > 3000*MS and not parser.headers:
                waiting_headers = False
                r.say("Wi-Fi data received without H.264 settings. Restart sharing or reconnect.")
            for chunk, first in ready:
                for picture in parser.feed(chunk, first, tick):
                    if picture.key:
                        link.idrs += 1
                        if link.idrs == 1:
                            r.events.put((tick, f"Wi-Fi session {r.session} received first IDR."))
                    r.push(picture)


def stream(r):
    patience = 5
    while not r.stop.is_set():
        if r.cut.is_set():
            r.reset.clear()
            r.released.set()
            r.hold()
            while not r.stop.is_set() and not r.reset.wait(0.1):
                pass
        if r.stop.is_set():
            return
        if r.reset.is_set():
            patience = 5
        r.released.clear()
        r.reset.clear()
        r.begin()
        r.radio = None
        try:
            run_link(r, patience)
        except (OSError, ValueError, av.FFmpegError) as exc:
            if not r.cancelled():
                if isinstance(exc, PictureStall):
                    patience = min(20, r.radio.patience * 2)
                elif r.radio and r.radio.usable >= 30:
                    patience = 5
                hint = ("No response. Check the goggles Wi-Fi and Liveview sharing."
                        if isinstance(exc, (ConnectionResetError, ConnectionRefusedError)) else str(exc))
                r.say(f"Retrying DJI Wi-Fi. {hint}")
        finally:
            r.connected.clear()
            if r.radio:
                link = r.radio
                link.sample_timing(r, now(), final=True)
                r.events.put((now(), f"Wi-Fi session {r.session} ended. "
                              f"{link.packets} video packets, {link.units.lost} gaps, "
                              f"{link.units.recovered} retransmissions, {link.invalid} rejected. "
                              f"{link.statistics()}."))
        if not r.cancelled():
            until = now() + 1300*MS
            while not r.cancelled() and now() < until:
                r.stop.wait(0.05)

