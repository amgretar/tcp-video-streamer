"""DJI Goggles 3 Liveview. Video-only UDP client. No camera or flight commands.

Wired handshake and ACK layout follow the Goggles 3 notes in the
Evols/dji-goggles-bridge PROTOCOL.md. Only the goggles can supply OSD pixels.
The decoder consumes H.264 access units, not individual transport fragments.
"""
from collections import deque
from dataclasses import dataclass
from functools import reduce
from operator import xor
import re
import secrets
import socket
import struct
from time import perf_counter_ns as now

import av
from hevc import AccessUnit
import preferences

MS = 1_000_000
# IP Liveview initialization parameters. Only the session and seed are variable.
INIT = bytes.fromhex(
    "64006400c0051400006400 00019001c00514000064001400 6400c00514000064000101040102"
)
HEADER = struct.Struct("<HHHB")
SEQ = 0xfff8


def message(session, kind, body, sequence=0):
    prefix = HEADER.pack(0x8000 | (8 + len(body)), session, sequence, kind)
    return prefix + bytes([reduce(xor, prefix)]) + body


def unpack(data, session):
    if len(data) < 8:
        return None
    size, sid, number, kind = HEADER.unpack_from(data)
    if sid != session or size != (len(data) | 0x8000) or len(data) > 32767:
        return None
    if reduce(xor, data[:8]):
        return None
    return kind, number & SEQ


def distance(a, b):
    """Signed count of original packets across the 16-bit sequence wrap."""
    return (((a - b) + 32768) % 65536 - 32768) // 8


class Window:
    """Last contiguous and highest received sequence, with bounded gap tracking."""
    def __init__(self, seed):
        self.start = self.end = seed
        self.stored = set()
        self.started = False

    def advance(self, floor):
        floor &= SEQ
        if self.started and distance(floor, self.start) > 0:
            self.start = floor
            if distance(floor, self.end) > 0:
                self.end = floor
            self.stored = {x for x in self.stored if distance(x, floor) > 0}
            self.collapse()

    def collapse(self):
        while (nxt := (self.start + 8) & SEQ) in self.stored:
            self.stored.remove(nxt)
            self.start = nxt

    def note(self, seq, part=0):
        if not self.started:
            self.start = self.end = (seq - 8 * (part + 1)) & SEQ
            self.started = True
        if distance(seq, self.start) <= 0:
            return
        if distance(seq, self.start) > 512:
            self.advance((seq - 512*8) & SEQ)
        if distance(seq, self.end) > 0:
            self.end = seq
        self.stored.add(seq)
        self.collapse()

    def encode(self):
        missing = []
        for index in range(1, distance(self.end, self.start)):
            seq = (self.start + 8*index) & SEQ
            if seq not in self.stored:
                missing.append(seq)
                if len(missing) == 32:
                    break
        return struct.pack("<HHH" + "H"*len(missing),
                           self.start, self.end, len(missing), *missing)


@dataclass
class Unit:
    frame: int
    count: int
    first: int
    parts: dict


class Reorder:
    """Allow one short retransmit interval before skipping an incomplete unit."""
    def __init__(self):
        self.gap_wait = 22 * MS
        self.late_resends = 0
        self.pending = {}
        self.next = None
        self.lost = self.duplicates = self.recovered = 0

    def add(self, seq, frame, count, part, payload, tick, resent):
        base = (seq - 8*part) & SEQ
        if self.next is None:
            self.next = base
        if distance(base, self.next) < 0:
            if resent:
                self.late_resends += 1
            self.duplicates += 1
            return
        if base not in self.pending:
            if len(self.pending) >= 48:
                self.pending.clear()
                self.next = base
                self.lost += 1
            self.pending[base] = Unit(frame, count, tick, {})
        unit = self.pending[base]
        if (frame, count) != (unit.frame, unit.count) or part in unit.parts:
            self.duplicates += 1
            return
        unit.parts[part] = payload
        if resent:
            self.recovered += 1

    def drain(self, tick):
        while self.pending:
            unit = self.pending.get(self.next)
            if not unit or len(unit.parts) < unit.count:
                complete = [k for k, u in self.pending.items() if len(u.parts) == u.count]
                if not complete:
                    return
                base = min(complete, key=lambda k: distance(k, self.next))
                if tick - self.pending[base].first < self.gap_wait and len(self.pending) < 12:
                    return
                self.lost += 1
                self.next = base
                self.pending = {k: u for k, u in self.pending.items() if distance(k, base) >= 0}
                unit = self.pending[base]
            del self.pending[self.next]
            self.next = (self.next + 8*unit.count) & SEQ
            yield b"".join(unit.parts[i] for i in range(unit.count)), unit.first


START = re.compile(b"\x00\x00\x00?\x01")


class AVC:
    """Handle transport units that split or combine multiple Annex B pictures."""
    def __init__(self, *, earliest=False):
        self.earliest = earliest
        self.params = {}
        self.headers = b""
        self.reset()

    def reset(self):
        self.parser = av.CodecContext.create("h264", "r")
        self.arrivals = deque()
        self.buffered = 0

    def feed(self, chunk, first, tick):
        self.buffered += len(chunk)
        if self.buffered > 8*1024*1024:
            self.reset()
            raise ValueError("No H.264 boundaries in 8 MiB of input")
        self.arrivals.append([len(chunk), first, tick])
        for packet in self.parser.parse(chunk):
            data = bytes(packet)
            remaining = len(data)
            begin = self.arrivals[0][1] if self.arrivals else first
            end = begin
            while remaining and self.arrivals:
                head = self.arrivals[0]
                if self.earliest:
                    # Wi-Fi units can arrive out of order across one picture.
                    begin = min(begin, head[1])
                end = max(end, head[2])
                n = min(remaining, head[0])
                self.buffered -= n
                head[0] -= n
                remaining -= n
                if not head[0]:
                    self.arrivals.popleft()
            types = []
            for nal in START.split(data)[1:]:
                if not nal:
                    continue
                kind = nal[0] & 31
                types.append(kind)
                if kind in (7, 8) and len(nal) <= 65536:
                    self.params[kind] = b"\0\0\0\1" + nal
                    if len(self.params) == 2:
                        self.headers = self.params[7] + self.params[8]
            slices = sum(1 <= k <= 5 for k in types)
            if slices and self.headers:
                yield AccessUnit(data, begin, end, 5 in types, self.headers,
                                 tuple(types), slices, begin, tick, codec="h264")


class Session:
    def __init__(self):
        self.id = secrets.randbits(16) | 1
        self.seed = secrets.randbits(16) & SEQ
        self.video = Window(self.seed)
        self.control = Window(self.seed)
        self.units = Reorder()
        self.invalid = self.packets = self.requests = 0

    def hello(self):
        return message(self.id, 0, struct.pack("<H", self.seed) + INIT)

    def ack(self, kind=4):
        video = self.video.encode()
        self.requests += (len(video)-6)//2
        tail = struct.pack("<5H", self.seed, self.seed, 0, 0, 0)
        return message(self.id, kind, video + self.control.encode() + tail)

    def receive(self, data, tick):
        info = unpack(data, self.id)
        if info is None:
            self.invalid += 1
            return None
        kind, seq = info
        if kind == 0:
            return 4
        if kind == 1 and len(data) >= 24:
            self.video.advance(struct.unpack_from("<H", data, 8)[0])
            self.control.advance(struct.unpack_from("<H", data, 16)[0])
            return 0
        if kind == 3 and len(data) >= 16:
            self.control.advance(struct.unpack_from("<H", data, 8)[0])
            self.control.note(seq)
            return 4
        if kind == 2 and 20 < len(data) <= 4096:
            count = data[17] & 127
            part = (data[17] >> 7) | ((data[18] & 31) << 1)
            if part < count <= 64:
                self.video.advance(struct.unpack_from("<H", data, 8)[0])
                self.video.note(seq, part)
                self.packets += 1
                self.units.add(seq, data[16], count, part, data[20:], tick, data[4] & 7)
                return 4 if part == count-1 else 6 if part == 0 else 0
        self.invalid += 1
        return None


def run_link(r):
    """Use the Windows route to the selected peer. Never switch networks."""
    opts = r.opts
    host, port = opts.host, preferences.OSD_PORT
    peer = f"{host}:{port}"
    link = Session()
    r.link = link
    parser = AVC()
    losses = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, (opts.buffer_kib or 4096)*1024)
        # Use the USB network adapter for the stock Goggles 3 endpoint.
        # An alternate IP uses Windows routing. Never change adapter settings.
        local = "192.168.60.1" if host == "192.168.60.2" else ""
        try:
            sock.bind((local, 12346))
        except OSError as exc:
            if getattr(exc, "winerror", None) in (10048, 10013):
                raise OSError("UDP 12346 unavailable. Close other viewers and retry.") from exc
            if getattr(exc, "winerror", None) == 10049:
                raise OSError("Check the USB connection and the PC address 192.168.60.1.") from exc
            raise
        sock.connect((host, port))
        sock.settimeout(0.008)
        r.buf = sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
        r.pending = -1
        r.say(f"Waiting for {peer}. Enable Share Liveview and Camera View Recording on the goggles.")
        start = now()
        last_reply = last_video = next_ack = next_hello = 0
        first_video = next_check = 0
        warned = False
        waiting_headers = True
        while not r.cancelled():
            tick = now()
            if first_video and tick >= next_check:
                next_check = tick + 50*MS
                r.check_video(tick, first_video)
                if r.cancelled():
                    return
            if not last_reply and tick >= next_hello:
                sock.send(link.hello())
                next_hello = tick + 1000*MS
            if tick - (last_reply or start) > 5500*MS:
                raise TimeoutError("No reply. Check USB and Share Liveview on the goggles.")
            if last_reply and tick - (last_video or start) > 12000*MS:
                raise TimeoutError("No video. Check the camera, Share Liveview and Camera View Recording.")
            if last_reply and tick - (last_video or start) > 2200*MS and not warned:
                r.say("Goggles replied. Waiting for video. Check Share Liveview and the camera.")
                warned = True
            ack = None
            try:
                data = sock.recv(65535)
            except socket.timeout:
                tick = now()
            else:
                tick = now()
                ack = link.receive(data, tick)
                if ack is not None:
                    if not last_reply:
                        r.connected.set()
                        r.say("DJI Liveview connected. Waiting for H.264 video.")
                    last_reply = tick
                    if data[6] == 2:
                        if not last_video:
                            first_video = tick
                            r.say("Receiving shared USB video. Waiting for H.264 settings.")
                        last_video = tick
                        warned = False
                        if r.raw_session is None:
                            r.total += len(data)-20
                            r.lastread = tick
            if last_reply and (ack or tick >= next_ack):
                sock.send(link.ack(ack or 6))
                next_ack = tick + 16*MS
            if waiting_headers and last_video and tick-start > 3000*MS and not parser.headers:
                waiting_headers = False
                r.say("Shared video received without H.264 settings. Restart sharing or reconnect.")
            for chunk, first in link.units.drain(tick):
                if losses != link.units.lost:
                    # Drop any partial NAL spanning a gap. Retain SPS/PPS.
                    parser.reset()
                    losses = link.units.lost
                for picture in parser.feed(chunk, first, tick):
                    r.push(picture)


def stream(r):
    while not r.stop.is_set():
        if r.cut.is_set():
            r.reset.clear()
            r.released.set()
            r.hold()
            while not r.stop.is_set() and not r.reset.wait(0.1):
                pass
        if r.stop.is_set():
            return
        r.released.clear()
        r.reset.clear()
        r.begin()
        r.link = None
        try:
            run_link(r)
        except (OSError, ValueError, av.FFmpegError) as exc:
            if not r.cancelled():
                hint = ("No response. Check USB and Liveview sharing on the goggles."
                        if isinstance(exc, (ConnectionResetError, ConnectionRefusedError)) else str(exc))
                r.say(f"Retrying shared USB video. {hint}")
        finally:
            r.connected.clear()
            if r.link:
                link = r.link
                r.events.put((now(), f"Goggles OSD session {r.session} ended. "
                              f"{link.packets} video packets, {link.units.lost} gaps, "
                              f"{link.units.recovered} retransmissions, {link.invalid} rejected."))
        if not r.cancelled():
            until = now() + 1300*MS
            while not r.cancelled() and now() < until:
                r.stop.wait(0.05)

