"""Last known working HEVC settings per TCP endpoint. Never store picture bytes."""

import hashlib
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from concurrent.futures import ThreadPoolExecutor

import av
from hevc import AnnexB
from paths import local_path

LIMIT = 65536
START = re.compile(b"\x00\x00\x00?\x01")
WAIT_NS = 750_000_000
HELP = "Keep the viewer and goggles on. On the bench, restart the air unit with the drone disarmed. If still blank, use Reconnect."
MISSING = "No saved settings. " + HELP
NEXT = "Using saved settings. Waiting for a full picture. " + HELP
BAD = "Saved settings did not work. " + HELP
LEARN = "Reading video settings. Keep the goggles and video source on."
TRY = "Trying saved video settings. " + HELP


def split_sets(data):
    if not data or len(data) > LIMIT:
        return {}
    parts = START.split(data)
    if len(parts) != 4 or parts[0]:
        return {}
    result = {}
    for typ, part in zip((32, 33, 34), parts[1:]):
        if len(part) < 4 or part[0] != 2 * typ or part[1] != 1:
            return {}
        result[typ] = part.rstrip(b"\x00")
    return result


def digest(data):
    return hashlib.sha256(data).digest()


def read_file(path):
    try:
        with path.open("rb") as f:
            buf = f.read(LIMIT + 33)
        data = buf[32:]
        if digest(data) == buf[:32] and split_sets(data):
            return data
    except OSError:
        pass
    return b""


def write_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as out:
            tmp = Path(out.name)
            out.write(digest(data) + data)
        os.replace(tmp, path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


def from_clip(path):
    """Import only HEVC setup data from a user-selected local recording."""
    fmt = {".mkv": "matroska", ".hevc": "hevc"}.get(path.suffix.lower())
    if not fmt or not path.is_file():
        return b""
    parser = AnnexB()
    with path.open("rb") as src, av.open(src, format=fmt) as movie:
        video = movie.streams.video[0]
        if video.codec_context.name != "hevc":
            return b""
        bs = av.bitstream.BitStreamFilterContext("hevc_mp4toannexb", video)
        for i, packet in enumerate(movie.demux(video)):
            if i > 600:
                break
            for p in bs.filter(packet):
                parser.feed(bytes(p), 1)
                if split_sets(parser.headers):
                    return parser.headers
    return b""


class Cache:
    def __init__(self, opts, announce):
        root = local_path("settings/headers")
        key = digest(f"{opts.host.lower()}:{opts.port}".encode()).hex()
        self.path = root / (key + ".bin")
        self.announce = announce
        self.data = read_file(self.path)
        self.persisted = self.data
        self.writer = None
        clip = getattr(opts, "settings_from", None)
        if clip:
            try:
                seed = from_clip(clip)
            except (
                OSError,
                av.FFmpegError,
                ValueError,
                IndexError,
                OverflowError,
                RuntimeError,
            ):
                seed = b""
            if seed:
                self.data = seed
                announce("Loaded recording settings for a live check")
            else:
                announce(
                    "Could not read settings from the recording. Try an MKV or HEVC clip from this viewer."
                )

    def confirm(self, data):
        if not data or self.persisted == data or not split_sets(data):
            return
        self.data = self.persisted = data
        if self.writer is None:
            self.writer = ThreadPoolExecutor(
                max_workers=1, thread_name_prefix="Save settings"
            )
        self.writer.submit(self._write, data)

    def _write(self, data):
        try:
            write_file(self.path, data)
        except OSError:
            self.announce(
                "Video settings work for this run. Check folder access to save them."
            )
        else:
            self.announce("Video settings saved for next time")

    def close(self):
        if self.writer:
            self.writer.shutdown(wait=True)


class Startup:
    """Keep the live parser independent. Never mix unmatched partial headers."""

    def __init__(self, cache, announce):
        self.saved = cache.data
        self.parts = split_sets(self.saved)
        self.announce = announce
        self.active = False
        self.ready = False
        self.deadline = None
        self.last_message = None
        self.partial = None

    def message(self, msg):
        if self.last_message != msg:
            self.last_message = msg
            self.announce(msg)

    def choose(self, au, partial, reset):
        """Return headers for this picture or empty bytes to withhold input."""
        if au.headers:
            if self.active and au.headers != self.saved:
                reset()
                self.announce(
                    "New video settings received. Switching to the live source."
                )
            self.ready = True
            return au.headers
        if self.deadline is None:
            self.deadline = au.ready_ns + WAIT_NS
        if partial is not self.partial:
            self.partial = partial
            if self.saved and any(
                START.sub(b"", v, count=1).rstrip(b"\x00") != self.parts[k]
                for k, v in partial
            ):
                if self.active:
                    reset()
                self.active = False
                self.saved = b""
                self.parts = {}
                self.message(BAD)
        if self.active:
            return self.saved
        # Never miss a rare random-access frame while the grace timer runs.
        if self.saved and (au.key or au.ready_ns >= self.deadline):
            self.active = True
            self.message(TRY if au.key else NEXT)
            return self.saved
        if self.last_message != BAD:
            self.message(LEARN if au.ready_ns < self.deadline else MISSING)
        return b""
