"""Portable 3D .cube tables. File I/O and conversion stay off the video thread."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import math
from pathlib import Path
import struct

from paths import HOME

LUT_DIR = HOME / "LUTs"
DEFAULT_LUT = "Mild contrast.cube"
MAX_BYTES = 16 * 1024 * 1024
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Color LUT")
_cache = OrderedDict()  # Owned by the UI thread. At most three pending/decoded tables.


@dataclass(frozen=True, eq=False)
class Lut:
    path: Path
    size: int
    pixels: bytes
    stamp: tuple


def valid_name(name):
    return (isinstance(name, str) and 5 < len(name) <= 255
            and name.lower().endswith(".cube")
            and not any(c in '<>:"/\\|?*' or ord(c) < 32 for c in name)
            and not Path(name).is_reserved())


def _stamp(path):
    # A user-selected file must stay in the portable folder, even with junctions.
    if LUT_DIR.is_symlink() or LUT_DIR.is_junction() or path.is_symlink() or not path.is_file():
        raise OSError("Not a local LUT file")
    info = path.stat()
    return info.st_size, info.st_mtime_ns


def load_cube(path):
    """Accept one RGB cube in red-fastest order, with the standard unit domain."""
    stamp = _stamp(path)
    if stamp[0] > MAX_BYTES:
        raise ValueError("LUT exceeds 16 MiB.")
    size = offset = 0
    pixels = bytearray()
    pack = struct.Struct("<4e").pack_into
    with path.open("r", encoding="utf-8-sig") as stream:
        for raw in stream:
            line = raw.partition("#")[0].strip()
            if not line:
                continue
            fields = line.split()
            key = fields[0]
            if key == "TITLE" and not offset:
                continue
            if key in ("DOMAIN_MIN", "DOMAIN_MAX") and not offset:
                if list(map(float, fields[1:])) != [float(key == "DOMAIN_MAX")] * 3:
                    raise ValueError("LUT needs a 0 to 1 input domain.")
                continue
            if key == "LUT_3D_SIZE" and not size and len(fields) == 2:
                size = int(fields[1])
                if not 2 <= size <= 65:
                    raise ValueError("LUT size must be 2 to 65.")
                pixels = bytearray(8 * size**3)
                continue
            if len(fields) != 3 or offset >= len(pixels):
                raise ValueError("Expected a 3D .cube file.")
            rgb = tuple(map(float, fields))
            if not all(map(math.isfinite, rgb)):
                raise ValueError("Invalid LUT value.")
            pack(pixels, offset, *(min(1., max(0., x)) for x in rgb), 1.)
            offset += 8
    if not size or offset != len(pixels) or stamp != _stamp(path):
        raise ValueError("Incomplete or changed LUT.")
    return Lut(path, size, bytes(pixels), stamp)


def choices():
    """Rescan on opening Image settings. No file polling during presentation."""
    available = {}
    try:
        for path in LUT_DIR.iterdir():
            if valid_name(path.name):
                try:
                    available[path.name] = _stamp(path)
                except OSError:
                    continue
    except OSError:
        pass
    for name, entry in list(_cache.items()):
        if isinstance(entry, str) or (isinstance(entry, Lut) and
                (available.get(name) != entry.stamp or entry.path.parent != LUT_DIR)):
            del _cache[name]
    return tuple(sorted(available, key=str.casefold))


def resolve_lut(name):
    """Nonblocking. Missing or malformed tables leave the other effects intact."""
    entry = _cache.get(name)
    if entry is None:
        if not valid_name(name):
            return None
        if len(_cache) >= 3:
            _, oldest = _cache.popitem(last=False)
            if hasattr(oldest, "cancel"):
                oldest.cancel()
        entry = _cache[name] = _worker.submit(load_cube, LUT_DIR / name)
    if isinstance(entry, Lut):
        return entry
    if isinstance(entry, str) or not entry.done():
        return None
    try:
        table = entry.result()
    except (OSError, ValueError, OverflowError, MemoryError) as exc:
        _cache[name] = ("LUT missing or unreadable. Check the LUTs folder." if isinstance(exc, OSError)
                        else "Invalid LUT. Choose a 3D .cube with size 2 to 65.")
        print(f"Color LUT unavailable: {name!r} ({exc!a})", flush=True)
        return None
    _cache[name] = table
    return table


def status(name):
    if resolve_lut(name) is not None:
        return ""
    entry = _cache.get(name)
    return entry if isinstance(entry, str) else "Loading color LUT..."
