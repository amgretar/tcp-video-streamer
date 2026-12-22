"""Software presentation of the complete USB Liveview picture during fallback."""

import ctypes as C
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import av
import pygame as pg

from color_lut import resolve_lut
from diagnostic_strip import bundled_font
from framing import layout
from theme import DANGER, TEXT, WARNING


# Owned by the Diagnostics thread. A failed graph is remembered until the
# dimensions, effective coefficients or resolved LUT change.
_lens_state = None
_lens_warned = False


def reset_lens():
    """Release the cached software filter and its FFmpeg worker pool."""
    global _lens_state
    _lens_state = None


def _lens_graph(width, height, k1, k2, lut=None):
    graph = av.filter.Graph()
    nodes = [graph.add_buffer(width=width, height=height, format="bgra",
                              time_base=Fraction(1, 10**9))]
    if k1 or k2:
        # Keep the warp in RGB. A LUT alone accepts BGRA directly.
        nodes.append(graph.add("format", "pix_fmts=gbrp"))
        nodes.append(graph.add("lenscorrection", f"cx=0.5:cy=0.5:k1={k1:.8f}:k2={k2:.8f}:i=bilinear"))
    if lut is not None:
        # PyAV 16 encodes keyword values as ASCII. Pass FFmpeg a quoted
        # UTF-8 option instead, including the Windows drive colon in the quote.
        path = lut.path.as_posix().replace("'", "'\\''")
        nodes.append(graph.add("lut3d", f"file='{path}':interp=trilinear".encode("utf-8")))
    graph.link_nodes(*nodes, graph.add("format", "pix_fmts=bgra"), graph.add("buffersink"))
    graph.configure()
    return graph


def _correct(frame, k1, k2, lut=None):
    """Use one immediate push/pull. Never show an old filter output on error."""
    global _lens_state, _lens_warned
    key = (frame.width, frame.height, k1, k2, lut)
    if _lens_state is not None and _lens_state[0] == key:
        _, graph, table = _lens_state
        if graph is None:
            return frame
    else:
        reset_lens()
        graph, table = None, lut
    while True:
        try:
            if graph is None:
                graph = _lens_graph(frame.width, frame.height, k1, k2, table)
                _lens_state = key, graph, table
            graph.push(frame)
            corrected = graph.pull()
            _lens_warned = False
            return corrected
        except (av.FFmpegError, LookupError, ValueError, OSError, RuntimeError, MemoryError) as exc:
            _lens_state = key, None, None
            if not _lens_warned:
                _lens_warned = True
                feature = "LUT" if table is not None else "lens correction"
                print(f"USB fallback {feature} unavailable. {exc}", flush=True)
            if table is None or not (k1 or k2):
                return frame
            # If FFmpeg cannot read a validated LUT, keep the camera warp.
            # Cache this reduced graph under the original key to avoid retries.
            graph, table = None, None


@lru_cache(maxsize=1)
def _window_functions():
    # SDL keeps the previous surface size when a window is minimized. Use the
    # same SDL2 library as pygame so the window ID belongs to this instance.
    sdl = C.CDLL(str(Path(pg.__file__).with_name("SDL2.dll")))
    lookup = sdl.SDL_GetWindowFromID
    lookup.argtypes, lookup.restype = [C.c_uint32], C.c_void_p
    flags = sdl.SDL_GetWindowFlags
    flags.argtypes, flags.restype = [C.c_void_p], C.c_uint32
    return lookup, flags


def _hidden(win):
    if not pg.display.get_init():
        return getattr(win, "minimized", False) is True
    lookup, flags = _window_functions()
    handle = lookup(win.id)
    return not handle or bool(flags(handle) & (0x08 | 0x40))  # hidden or minimized


def _line(text, color, size, limit):
    face = bundled_font(size)
    ink = face.render(text, True, color)
    ink = ink.subsurface(ink.get_bounding_rect())
    if ink.get_width() > limit:
        ink = pg.transform.smoothscale(ink, (limit, ink.get_height()))
    return ink


@lru_cache(maxsize=6)
def _banner(width):
    """Fit both complete sentences without wrapping or clipping either one."""
    pad = max(8, width // 60)
    limit = width - 2 * pad
    first = _line(
        "Fell back to high-latency UDP stream because the native stream was unavailable.",
        TEXT, max(14, width // 36), limit,
    )
    second = _line(
        "Do not use this high-latency stream for fpv flying.",
        WARNING, max(19, width // 32), limit,
    )
    height = first.get_height() + second.get_height() + 3 * pad
    panel = pg.Surface((width, height), 0, 32)
    panel.fill(DANGER)
    panel.fill(WARNING, (0, 0, max(4, pad // 3), height))
    panel.blit(first, first.get_rect(midtop=(width // 2, pad)))
    panel.blit(second, second.get_rect(midbottom=(width // 2, height - pad)))
    return panel


def draw_udp(win, frame, warning, strip=None, framing=None):
    """Present a retained PyAV BGRA frame. The caller owns the warning timer."""
    if frame is None or _hidden(win):
        return False
    width, height = frame.width, frame.height
    if width < 1 or height < 1 or frame.format.name != "bgra":
        return False
    canvas = win.get_surface()
    w, h = canvas.get_size()
    if w < 16 or h < 16:
        return False
    plane = frame.planes[0]
    pitch = plane.line_size
    if pitch < width * 4 or plane.buffer_size < pitch * height:
        return False
    adjusted = framing is not None and framing.geometry_active
    k1, k2 = framing.coefficients if adjusted else (0, 0)
    lut = resolve_lut(framing.lut) if framing and framing.enabled and framing.lut_on else None
    if k1 or k2 or lut is not None:
        frame = _correct(frame, k1, k2, lut)
        plane = frame.planes[0]
        pitch = plane.line_size
    elif _lens_state is not None:
        reset_lens()
    # pygame-ce accepts a pitch in bytes. No Python pixel copy or row packing.
    image = pg.image.frombuffer(plane, (width, height), "BGRA", pitch=pitch)
    image.set_alpha(None)
    if adjusted:
        sx, sy, sw, sh, dx, dy, dw, dh = layout(width, height, w, h, framing)
        image = image.subsurface((sx, sy, sw, sh))
        target = pg.Rect(dx, dy, dw, dh)
    else:
        target = image.get_rect().fit(canvas.get_rect())
    if not target.w or not target.h:
        return False
    if target.w < w:
        canvas.fill("black", (0, 0, target.left, h))
        canvas.fill("black", (target.right, 0, w - target.right, h))
    if target.h < h:
        canvas.fill("black", (0, 0, w, target.top))
        canvas.fill("black", (0, target.bottom, w, h - target.bottom))
    if target.size == image.get_size():
        canvas.blit(image, target)
    elif canvas.get_bytesize() == 4 and canvas.get_masks()[:3] == image.get_masks()[:3]:
        # Write directly to the fitted rectangle on the usual Windows surface.
        pg.transform.scale(image, target.size, canvas.subsurface(target))
    else:
        canvas.blit(pg.transform.scale(image, target.size), target)

    if warning:
        margin = min(24, w // 64, h // 12)
        panel = _banner(min(1800, max(460, w - 2 * margin)))
        if panel.get_width() > w - 2 * margin or panel.get_height() > h - 2 * margin:
            area = canvas.get_rect().inflate(-2 * margin, -2 * margin)
            panel = pg.transform.smoothscale(panel, panel.get_rect().fit(area).size)
        canvas.blit(panel, panel.get_rect(midtop=(w // 2, margin)))
    elif strip:
        buf, bw, bh = strip
        canvas.blit(pg.image.frombuffer(buf, (bw, bh), "BGRA"), (0, 0))
    win.flip()
    return True
