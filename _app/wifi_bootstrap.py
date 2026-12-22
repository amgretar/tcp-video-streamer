"""Local synthetic H.264 references for decoders joining midstream.

For progressive 8-bit 4:2:0 AVC only. The generated picture contains no source
pixels. Discard its output, keep real pictures provisional, and never pass the
synthetic access unit to a recorder, packet log, or socket.
"""

import re

_START = re.compile(b"\x00\x00\x00?\x01")
_PREFIX = b"\x00\x00\x00\x01"


def _units(blob):
    previous = 0
    for mark in _START.finditer(blob):
        if not previous:
            if mark.start() > 3 or any(blob[:mark.start()]):
                raise ValueError
        else:
            yield blob[previous:mark.start()].rstrip(b"\x00")
        previous = mark.end()
    if not previous:
        raise ValueError
    yield blob[previous:].rstrip(b"\x00")


class _Bits:
    """Only used for bounded parameter sets and the first few slice bytes."""

    def __init__(self, nal):
        raw = nal[1:].replace(b"\x00\x00\x03", b"\x00\x00")
        self.bits = "".join(f"{n:08b}" for n in raw)
        self.at = 0

    def read(self, width):
        start = self.at
        self.at += width
        if self.at > len(self.bits):
            raise ValueError
        return int(self.bits[start:self.at], 2)

    def ue(self, limit):
        zeros = self.bits.index("1", self.at) - self.at
        if zeros > 16:
            raise ValueError
        self.at += zeros
        value = self.read(zeros + 1) - 1
        if value > limit:
            raise ValueError
        return value


def _sequence(nal):
    s = _Bits(nal)
    profile = s.read(8)
    s.read(16)  # constraints, level
    sid = s.ue(31)
    if profile == 100:
        if s.ue(3) != 1 or s.ue(6) or s.ue(6) or s.read(2):
            raise ValueError  # high bit depth, bypass or scaling matrices
    elif profile not in (66, 77, 88):
        raise ValueError
    frame_bits = 4 + s.ue(12)
    order = s.ue(2)
    if order == 1:
        raise ValueError
    poc_bits = 4 + s.ue(12) if order == 0 else 0
    if not s.ue(16):
        raise ValueError
    s.read(1)  # gaps_in_frame_num_value_allowed_flag
    cols, rows = 1 + s.ue(255), 1 + s.ue(255)
    if cols * rows > 36864 or not s.read(1):
        raise ValueError  # progressive frames only
    s.read(1)
    if s.read(1):
        if s.ue(32767) + s.ue(32767) >= cols * 8:
            raise ValueError
        if s.ue(32767) + s.ue(32767) >= rows * 8:
            raise ValueError
    s.read(1)  # optional VUI does not affect the synthetic picture
    if "1" not in s.bits[s.at:]:
        raise ValueError
    return sid, frame_bits, poc_bits, cols * rows


def _ue(value):
    code = f"{value + 1:b}"
    return code.zfill(2 * len(code) - 1)


def _nal(header, bits):
    # Append rbsp_stop_one_bit, align, then insert emulation prevention.
    bits += "1"
    bits += "0" * (-len(bits) % 8)
    raw = int(bits, 2).to_bytes(len(bits) // 8, "big")
    result = bytearray(_PREFIX)
    result.append(header)
    zeros = 0
    for value in raw:
        if zeros >= 2 and value <= 3:
            result.append(3)
            zeros = 0
        result.append(value)
        zeros = zeros + 1 if not value else 0
    return bytes(result)


def _prior(value, step, width):
    return format((value - step) % (1 << width), f"0{width}b")


def _pcm_slice(prefix, blocks, seed):
    """Emit one flat I_PCM slice using the current SPS and temporary PPS."""
    # In an I slice mb_type 25 selects I_PCM. Pad with zero bits up to
    # the first luma byte. Remove the trailing 0x80 added by _nal until
    # all the macroblocks are in place.
    bits = prefix + _ue(25)
    first = _nal(0x61, bits + "0" * (-len(bits) % 8))[:-1]
    y, u, v = seed
    samples = bytes([y]) * 256 + bytes([u]) * 64 + bytes([v]) * 64
    # Each following mb_type starts byte-aligned. Its code and padding
    # are 0x0d00. The fixed sample values all exceed 3, so the remaining
    # bytes never require an emulation-prevention byte.
    return first + samples + (b"\x0d\x00" + samples) * (blocks - 1) + b"\x80"


def make_reference(headers: bytes, data: bytes, *, seed=None) -> bytes | None:
    """Default to Wi-Fi gray. USB probes use two distinct fixed YUV seeds."""
    if seed is not None and (
            type(seed) is not tuple or len(seed) != 3 or any(type(c) is not int for c in seed)
            or seed not in ((16, 32, 224), (235, 224, 32))):
        return None
    if not isinstance(headers, bytes) or not isinstance(data, bytes):
        return None
    if not 0 < len(headers) <= 8192 or not 0 < len(data) <= 8 * 1024 * 1024:
        return None
    try:
        sps, pps = _units(headers)
        if sps[0] & 159 != 7 or pps[0] & 159 != 8:
            return None
        sid, frame_bits, poc_bits, blocks = _sequence(sps)
        if seed is not None and blocks > 8192:
            return None
        p = _Bits(pps)
        pid = p.ue(255)
        if p.ue(31) != sid:
            return None
        p.read(2)
        if p.ue(7):
            return None  # no slice groups
        p.ue(31)
        p.ue(31)
        p.read(3)
        p.ue(52)
        p.ue(52)
        p.ue(24)
        if p.read(3) & 1 or "1" not in p.bits[p.at:]:
            return None  # no redundant pictures
        for unit in _units(data[:65536]):
            kind = unit[0] & 31
            if unit[0] & 128 or kind not in (1, 6, 7, 8, 9, 12):
                return None
            if kind == 1:
                break
        else:
            return None
        r = _Bits(unit[:32])
        if r.ue(blocks - 1) or r.ue(9) not in (0, 5) or r.ue(255) != pid:
            return None
        numbering = _prior(r.read(frame_bits), 1, frame_bits)
        if poc_bits:
            numbering += _prior(r.read(poc_bits), 2, poc_bits)
        if len(r.bits) - r.at < 5:
            return None
    except (ValueError, IndexError):
        return None

    # ITU-T H.264 7.3.2.2. Use a separate PPS so CABAC in the live stream
    # remains intact. CAVLC, one group, no weighting, QP 26, deblock control.
    temporary = _ue(1 if pid == 0 else 0)
    params = temporary + _ue(sid) + "00" + "111" + "000" + "111" + "100"
    # I slice, short term reference, QP delta zero, disable deblocking.
    prefix = _ue(0) + _ue(7) + temporary + numbering + "01" + _ue(1)
    if seed is None:
        # Per macroblock: I_16x16 DC, chroma DC, QP delta zero, zero DC coeffs.
        picture = _nal(0x61, prefix + "00100111" * blocks)
    else:
        picture = _pcm_slice(prefix, blocks, seed)
    # Local recovery point, count zero, inexact match, broken link. Decoder
    # output flags after this packet do NOT establish source synchronization.
    sei = _PREFIX + b"\x06\x06\x01\xa4\x80"
    return headers + _nal(0x68, params) + sei + picture

