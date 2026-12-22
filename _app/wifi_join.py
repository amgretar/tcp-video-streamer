"""Decoder-local recovery for a Wi-Fi join between real H.264 refreshes."""

from time import perf_counter_ns

import av

from gpu_native import GPUError
from liveview import MS, START
from wifi_bootstrap import make_reference


def recovery_message(data):
    """Let the original decoder follow an actual recovery-point SEI first."""
    for nal in START.split(data):
        if not nal or nal[0] & 31 != 6:
            continue
        body = nal[1:65537].replace(b"\0\0\3", b"\0\0")
        i = 0
        while i + 1 < len(body):
            fields = []
            for _ in range(2):
                n = 0
                while i < len(body) and body[i] == 255:
                    n += 255
                    i += 1
                if i >= len(body):
                    return False
                fields.append(n + body[i])
                i += 1
            kind, length = fields
            if kind == 6 and 0 < length <= len(body) - i:
                return True
            i += length
    return False


class Join:
    """A neutral reference enables a preview, never a synchronization claim."""
    def __init__(self, link, say):
        self.link = link
        self.say = say
        self.inputs = self.flagged = self.warmed = 0
        self.started = self.grace = 0
        self.finished = self.visible = False
        self.trials = 0

    def consider(self, picture, factory):
        if self.finished or self.started:
            return None
        if picture.key:
            self.finished = True
            return None
        self.inputs += 1
        if not self.grace and 6 in picture.nal_types and recovery_message(picture.data):
            # A genuine recovery countdown can span several dozen pictures.
            self.grace = self.inputs + 90
        if self.inputs < self.grace or (self.flagged < 8 and self.inputs <= 24):
            return None
        bootstrap = make_reference(picture.headers, picture.data)
        if bootstrap is None:
            self.trials += 1
            if self.trials >= 8:
                self.say("Unsupported Wi-Fi preview format. Waiting for a stream refresh.")
                self.finished = True
            return None
        # Keep the original decoder intact if the driver rejects this startup.
        # PTS zero is reserved. Real inputs have positive IDs or negative Raw
        # timestamps. Even delayed output for the neutral picture is discarded.
        self.finished = True
        candidate = None
        try:
            candidate = factory(avc=True)
            packet = av.Packet(bootstrap)
            packet.pts = 0
            for frame in candidate.decode(packet):
                frame.close()
        except (GPUError, OSError, RuntimeError, av.FFmpegError, ValueError):
            if candidate is not None:
                candidate.close()
            self.say("Wi-Fi preview unavailable. Waiting for a stream refresh.")
            return None
        self.started = perf_counter_ns()
        if self.link:
            self.link.primed += 1
        self.say("Wi-Fi connected. Rebuilding the picture from a neutral reference.")
        return candidate

    def accept(self, tag, damaged, tick):
        """Classify real output only. Never promote a preview based on elapsed time."""
        if damaged:
            self.flagged += 1
            if self.link:
                self.link.decoded(True, tick)
            return False
        self.finished = True
        if self.started and tag.key:
            self.started = 0
            self.say("Wi-Fi synchronized on a new stream keyframe.")
        if not self.started:
            if self.link:
                self.link.decoded(False, tick)
            return True
        # This is a settling interval, not evidence of a complete refresh.
        # Keep a permanent warning and refuse Raw before a real IDR.
        if self.warmed < 48 or tick - self.started < 750*MS:
            self.warmed += 1
            if self.link:
                self.link.warmed += 1
                self.link.last_warm = tick
            return False
        if tick - tag.first >= 350*MS:
            return False
        tag.provisional = True
        if self.link:
            self.link.previewed(tick)
        if not self.visible:
            self.visible = True
            self.say("Wi-Fi recovery preview. Waiting for a stream keyframe.")
        return True
