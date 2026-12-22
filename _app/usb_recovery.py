"""Conservative, provisional USB OSD when joining a progressive AVC stream late.

Compare two independent histories. Agreement only tests dependence on those
histories. It cannot prove the output is correct, so keep it out of clean paths.
The caller also invalidates the pair on any transport, queue or session gap.
"""
import av
from wifi_bootstrap import _Bits, _sequence, _units, make_reference


def _pixels(plane):
    """Bytes from visible 8-bit rows only. Decoder padding is unspecified."""
    width, height, pitch = plane.width, plane.height, plane.line_size
    view = memoryview(plane)
    if pitch == width:
        return bytes(view[:width * height])
    if pitch < width:
        raise ValueError("unsupported plane layout")
    return b"".join(view[i:i + width] for i in range(0, height * pitch, pitch))


def _agree(a, b):
    if (a.width, a.height, a.format.name) != (b.width, b.height, b.format.name):
        raise ValueError("different recovery formats")
    return all(_pixels(x) == _pixels(y) for x, y in zip(a.planes, b.planes))


def _one(decoder, data, serial):
    packet = av.Packet(data)
    packet.pts = serial
    outputs = decoder.decode(packet)
    if len(outputs) != 1:
        raise ValueError("delayed recovery frame")
    frame = outputs[0]
    if (frame.pts != serial or frame.is_corrupt or
            frame.format.name not in ("yuv420p", "yuvj420p") or len(frame.planes) != 3):
        raise ValueError("unusable recovery frame")
    return frame


class PairRecovery:
    def __init__(self):
        self._reset()

    def _reset(self):
        self.decoders = []
        self.headers = None
        self.last_ref = None
        self.count = self.matches = 0
        self.start = 0

    def _prime(self, picture):
        refs = []
        for seed in ((16, 32, 224), (235, 224, 32)):
            data = make_reference(picture.headers, picture.data, seed=seed)
            if not data:
                return False
            decoder = av.CodecContext.create("h264", "r")
            decoder.thread_count = 2
            decoder.thread_type = "SLICE"
            decoder.flags |= av.codec.context.Flags.low_delay | av.codec.context.Flags.output_corrupt
            refs.append(_one(decoder, data, 0))
            self.decoders.append(decoder)
        if _agree(*refs):
            return False
        self.headers = picture.headers
        sps = next(n for n in _units(self.headers) if n and n[0] & 31 == 7)
        self.bits = _sequence(sps)[1]
        self.start = picture.ready_ns
        return True

    def _check_sequence(self, data):
        # Detect entirely missing reference pictures, even without a UDP gap.
        nal = next(n for n in _units(data[:65536]) if n and n[0] & 31 in (1, 5))
        reader = _Bits(nal[:32])
        if nal[0] & 31 != 1 or reader.ue(36863) != 0 or reader.ue(9) not in (0, 5, 2, 7):
            raise ValueError("unsupported slice")
        reader.ue(255)
        number = reader.read(self.bits)
        if nal[0] & 0x60:
            if self.last_ref is not None and number != (self.last_ref + 1) % (1 << self.bits):
                raise ValueError("missing reference")
            self.last_ref = number

    def decode(self, picture):
        """Return a matching real frame, or None. Never emit the seed."""
        if (picture.key or not picture.headers or self.headers not in (None, picture.headers)
                or (self.count and picture.ready_ns < self.start)):
            self._reset()
            return None
        try:
            if not self.decoders and not self._prime(picture):
                self._reset()
                return None
            self._check_sequence(picture.data)
            self.count += 1
            a, b = (_one(d, picture.data, self.count) for d in self.decoders)
            self.matches = self.matches + 1 if _agree(a, b) else 0
            if (self.matches >= 8 and self.count >= 48 and
                    picture.ready_ns - self.start >= 750_000_000):
                a.pts = picture.first_vcl_ns
                return a
        except (ValueError, StopIteration, av.error.FFmpegError):
            self._reset()
        return None
