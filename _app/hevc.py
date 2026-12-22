"""Incremental access-unit framing for single-layer, Annex B HEVC.

TCP read boundaries are unrelated to frame boundaries.  Look only as far
ahead as the next start code, NAL header and first-slice flag.  No frame
rate or assumed count of slices is required.  Times are local arrival times
passed to feed(), never camera capture times or synthesized media PTS.
"""

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class AccessUnit:
    data: bytes
    first_ns: int  # First byte, including any prefix NALs
    last_ns: int  # Last byte, before lookahead
    key: bool  # IRAP, including IDR / CRA
    headers: bytes  # Latest complete VPS/SPS/PPS, or b'' if incomplete
    nal_types: tuple[int, ...]
    slices: int
    first_vcl_ns: int  # First byte of the first coded slice
    ready_ns: int  # When the following header made the boundary known
    partial: tuple = ()
    cached: bool = False
    codec: str = "hevc"


_START = b"\0\0\1"
_PREFIX = frozenset((32, 33, 34, 35, 39, *range(41, 45), *range(48, 56)))
_PARAMS = (32, 33, 34)


class AnnexB:
    """One instance per TCP stream. feed() and flush() return lists.

    Parameter sets assume a single active set of each type, as is typical
    for a live camera. The original parameter NALs stay in the data.
    Prepending cached headers is only needed for a newly started decoder.
    """

    def __init__(self, max_bytes=16 * 1024 * 1024):
        self.max_bytes = max_bytes
        self.dropped_bytes = 0
        self.orphan_slices = 0
        self._params = {}
        self.partial = ()
        self.headers = b""
        self._buf = bytearray()
        self._base = 0
        self._scan = 0
        self._marks = deque()  # (absolute exclusive end offset, time)
        self._current = None  # (NAL type, first-slice flag)
        self._reset_au()

    def _reset_au(self):
        self._parts = []
        self._types = []
        self._slices = 0
        self._size = 0
        self._key = False
        self._first = self._vcl = self._last = 0

    def _time_of(self, i):
        # All timestamp lookups go forward, so each mark is visited once.
        while self._marks[0][0] <= self._base + i:
            self._marks.popleft()
        return self._marks[0][1]

    def _close_nal(self, start, end):
        if start == end:
            return
        if self._current is None:
            self.dropped_bytes += end - start
            return
        typ, first = self._current
        if not self._slices and not first and typ not in _PREFIX:
            # Joined in the middle of a picture, or saw a standalone suffix.
            if typ < 32:
                self.orphan_slices += 1
            self.dropped_bytes += end - start
            return
        if not self._parts:
            self._first = self._time_of(start)
        if typ < 32:
            if first:
                self._vcl = self._time_of(start)
                self._key = 16 <= typ <= 23
            self._slices += 1
        self._last = self._time_of(end - 1)
        part = bytes(memoryview(self._buf)[start:end])
        if typ in _PARAMS:
            self._params[typ] = part
            self.partial = tuple(self._params.items()) if len(self._params) < 3 else ()
            if len(self._params) == 3:
                self.headers = b"".join(self._params[k] for k in _PARAMS)
        self._parts.append(part)
        self._types.append(typ)
        self._size += len(part)

    def _emit(self, out, ready_ns):
        if self._slices:
            out.append(
                AccessUnit(
                    b"".join(self._parts),
                    self._first,
                    self._last,
                    self._key,
                    self.headers,
                    tuple(self._types),
                    self._slices,
                    self._vcl,
                    ready_ns,
                    self.partial,
                )
            )
        else:
            self.dropped_bytes += self._size
        self._reset_au()

    def _discard(self, n):
        del self._buf[:n]
        self._base += n
        while self._marks and self._marks[0][0] <= self._base:
            self._marks.popleft()

    def feed(self, chunk, arrival_ns):
        """Process one bytes-like read and its monotonic timestamp in ns."""
        if not chunk:
            return []
        out = []
        b = self._buf
        b.extend(chunk)
        self._marks.append((self._base + len(b), arrival_ns))
        start = 0
        scan = self._scan
        while True:
            match = b.find(_START, scan)
            if match < 0:
                # The last two bytes may be part of a split start code.
                scan = max(scan, len(b) - 2)
                break
            head = match + 3
            if head + 2 > len(b):
                scan = match
                break
            typ = (b[head] >> 1) & 63
            if typ < 32 and head + 3 > len(b):
                scan = match
                break
            # A fourth zero preceding the 3-byte pattern belongs to the
            # next start code, including when the pattern spans reads.
            pos = match - 1 if match > start and b[match - 1] == 0 else match
            self._close_nal(start, pos)
            start = pos
            scan = head + 2
            if (b[head] & 128) or not (b[head + 1] & 7):
                # Invalid forbidden_zero_bit or nuh_temporal_id_plus1.
                self._current = None
                continue
            first = typ < 32 and bool(b[head + 2] & 128)
            if self._slices and (first or typ in _PREFIX):
                self._emit(out, arrival_ns)
            self._current = typ, first
        if start:
            self._discard(start)
        self._scan = scan - start
        if self._size + len(b) > self.max_bytes:
            # Resync after an invalid or non-Annex-B stream, bounding memory.
            keep = min(3, len(b))
            self.dropped_bytes += self._size + len(b) - keep
            self._reset_au()
            self._discard(len(b) - keep)
            self._scan = 0
            self._current = None
        return out

    def flush(self):
        """End of a complete recording. On abrupt disconnect the last AU
        may be truncated, so a live viewer can simply discard this parser.
        """
        out = []
        ready_ns = self._marks[-1][1] if self._marks else self._last
        self._close_nal(0, len(self._buf))
        self._emit(out, ready_ns)
        self._discard(len(self._buf))
        self._scan = 0
        self._current = None
        return out
