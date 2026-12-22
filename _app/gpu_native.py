"""Typed boundary to the x64 GPU component. No pointers into PyAV objects."""

import ctypes as C
from functools import lru_cache
from pathlib import Path
import os
import threading
from time import perf_counter_ns as now

import av

from paths import APP

Ptr, Int, I64 = C.c_void_p, C.c_int, C.c_int64
ERROR_SIZE = 512


class GPUError(Exception):
    """Capability or driver failure requiring the conventional viewer."""


@lru_cache(maxsize=1)
def window_api():
    """Use the same DLL instance as pygame-ce and keep its C entry points."""
    import pygame as pg

    if os.name != "nt" or C.sizeof(Ptr) != 8:
        raise GPUError("Direct GPU output requires 64-bit Windows")
    sdl = C.CDLL(str(Path(pg.__file__).with_name("SDL2.dll")))
    sdl.SDL_PumpEvents.argtypes = []
    sdl.SDL_PumpEvents.restype = None
    sdl.SDL_GetWindowFromID.argtypes = [C.c_uint32]
    sdl.SDL_GetWindowFromID.restype = Ptr
    sdl.SDL_GetVersion.argtypes = [Ptr]
    sdl.SDL_GetVersion.restype = None
    sdl.SDL_GetWindowWMInfo.argtypes = [Ptr, Ptr]
    sdl.SDL_GetWindowWMInfo.restype = Int
    return sdl


def diagnostics_events():
    """Pump only on the main thread. Windows may stay here for a whole drag."""
    import pygame as pg
    # CDLL releases the GIL for the native modal loop so USB packet handling,
    # ACKs and decoding can continue. Do not pump again while draining events.
    window_api().SDL_PumpEvents()
    return pg.event.get(pump=False)


def hwnd_for(window):
    """Get the HWND of pygame-ce's own SDL2 window, without a second renderer."""
    sdl = window_api()
    pointer = sdl.SDL_GetWindowFromID(window.id)
    # SDL_SysWMinfo: version, pad, subsystem, native union (64 bytes).
    info = (C.c_uint8 * 72)()
    sdl.SDL_GetVersion(info)
    if not pointer or info[0] != 2 or not sdl.SDL_GetWindowWMInfo(pointer, info):
        raise GPUError("SDL2 could not identify the viewer window")
    hwnd = Ptr.from_buffer(info, 8).value
    if C.c_int.from_buffer(info, 4).value != 1 or not hwnd:
        raise GPUError("Windows desktop video output unavailable")
    return hwnd


class Picture(C.Structure):
    _fields_ = [
        ("frame", Ptr),
        ("idx", I64),
        ("width", Int),
        ("height", Int),
        ("corrupt", Int),
        ("hardware", Int),
    ]


class Texture:
    """Retain an AVFrame rather than only the shared decoder array texture."""

    __slots__ = ("api", "handle", "pts", "is_corrupt", "width", "height")

    def __init__(self, api, pic):
        self.api = api
        self.handle = pic.frame
        self.pts = pic.idx
        self.is_corrupt = bool(pic.corrupt)
        self.width = pic.width
        self.height = pic.height

    def close(self):
        if self.handle:
            p, self.handle = self.handle, None
            self.api.dll.ft_release(p)

    def __del__(self):
        self.close()


class API:
    def __init__(self, dll, codec, util):
        self.dll = dll
        self.libs = (codec, util)
        # Serialize additional context draws with the single-thread decoder.
        self.gate = threading.RLock()

        def declare(name, params, result=Int):
            fn = getattr(dll, "ft_" + name)
            fn.argtypes = params + ([Ptr, Int] if result else [])
            fn.restype = result

        declare("bind", [Ptr, Ptr])
        declare("new", [C.POINTER(Ptr), Int])
        declare("close", [Ptr], None)
        declare("send", [Ptr, Ptr, Int, I64])
        declare("get", [Ptr, C.POINTER(Picture)])
        declare("release", [Ptr], None)
        declare("prepare", [C.POINTER(Ptr), Ptr, Ptr, Ptr, Int, Int])
        declare("show", [Ptr])
        declare("blank", [Ptr])
        declare("drop", [Ptr], None)
        self.call("bind", codec._handle, util._handle)

    def call(self, name, *params):
        err = C.create_string_buffer(ERROR_SIZE)
        try:
            rc = getattr(self.dll, "ft_" + name)(*params, err, ERROR_SIZE)
        except OSError as ex:
            raise GPUError(str(ex)) from ex
        if rc < 0:
            text = err.value.decode("utf8", "replace") or (
                "Native call failed at " + name
            )
            if rc == -2 and name in ("send", "get"):
                raise ValueError(text)
            raise GPUError(text)
        return rc

    @classmethod
    def load(cls):
        if os.name != "nt" or C.sizeof(Ptr) != 8:
            raise GPUError("Direct GPU output requires Windows x64")
        lib = Path(av.__file__).resolve().parent.parent / "av.libs"

        def unique(pattern):
            matches = list(lib.glob(pattern))
            if len(matches) != 1:
                raise GPUError("Expected the bundled PyAV 16.1.0 x64 libraries")
            return C.CDLL(str(matches[0]))

        # Importing PyAV first ensures its private FFmpeg dependencies are loaded.
        return cls(
            C.CDLL(str(APP / "native" / "videogpu.dll")),
            unique("avcodec-62-*.dll"),
            unique("avutil-60-*.dll"),
        )

    def decoder(self, avc=False):
        return Decoder(self, avc)


class Decoder:
    def __init__(self, api, avc):
        self.api = api
        self.handle = Ptr()
        self.is_hwaccel = True
        api.call("new", C.byref(self.handle), int(avc))

    def decode(self, packet):
        buf, size, idx = (
            (packet.buffer_ptr, packet.size, packet.pts)
            if packet is not None
            else (None, 0, 0)
        )
        return self._decode(buf, size, idx)

    def compressed(self, data, idx):
        # Native code copies only the compressed packet into FFmpeg.
        return self._decode(data, len(data), idx)

    def _decode(self, buf, size, idx):
        with self.api.gate:
            return self._receive(buf, size, idx)

    def _receive(self, buf, size, idx):
        self.api.call("send", self.handle, buf, size, idx)
        frames = []
        while True:
            pic = Picture()
            if not self.api.call("get", self.handle, C.byref(pic)):
                return frames
            if not pic.frame or not pic.hardware:
                if pic.frame:
                    self.api.dll.ft_release(pic.frame)
                raise GPUError("No GPU texture from decoder")
            frames.append(Texture(self.api, pic))

    def close(self):
        if self.handle:
            p, self.handle = self.handle, None
            with self.api.gate:
                self.api.dll.ft_close(p)

    def __del__(self):
        self.close()


class Display:
    def __init__(self, api, window):
        self.api = api
        self.handle = Ptr()
        self.hwnd = hwnd_for(window)
        self.framer = None
        self.framing_error = ""
        self.pipeline = None
        self.overlay_error = ""
        self.overlay_retry_at = 0

    def reset_overlay(self):
        if self.pipeline:
            self.pipeline.close()
            self.pipeline = None
        self.overlay_error = ""
        self.overlay_retry_at = 0

    def overlay_failed(self, receiver, exc):
        self.reset_overlay()
        self.overlay_error = str(exc) or type(exc).__name__
        self.overlay_retry_at = now() + 500_000_000
        receiver.say("Hybrid overlay unavailable. " + self.overlay_error)

    def reset_framing(self):
        if self.framer:
            self.framer.close()
            self.framer = None
        self.framing_error = ""

    def framing_failed(self, receiver, exc):
        self.reset_framing()
        self.framing_error = str(exc) or type(exc).__name__
        if receiver is not None:
            receiver.say("Image adjustments unavailable. " + self.framing_error)

    def prepare(self, frame, badge, receiver=None, framing=None, *, preview_badge=None):
        if not frame.handle:
            raise GPUError("The frame has already been released")
        buf, w, h = badge if badge else (None, 0, 0)
        if buf is not None and (
            not (0 < w <= 640 and 0 < h <= 52) or len(buf) != 4 * w * h
        ):
            raise GPUError("Invalid overlay dimensions")
        aux = getattr(receiver, "aux", None)
        if (aux and self.overlay_error and now() >= self.overlay_retry_at
                and (aux.fetch() is not None or aux.fetch_preview() is not None)):
            self.reset_overlay()
        if aux and not self.overlay_error and self.pipeline is None:
            try:
                from overlay import Pipeline, programs
                programs()
                self.pipeline = Pipeline()
            except Exception as exc:
                self.overlay_failed(receiver, exc)
        # Raw never passes framing. Disabled and neutral settings use the
        # original path, with no extra GPU draw or intermediate texture.
        adjust = None
        if framing is None or not framing.active:
            if self.framer or self.framing_error:
                self.reset_framing()
        elif not self.framing_error:
            if not self.framer:
                try:
                    from framing import Framer
                    self.framer = Framer()
                except Exception as exc:
                    self.framing_failed(receiver, exc)
            if self.framer:
                def adjust(viewer):
                    try:
                        self.framer.apply(viewer, frame, framing)
                    except Exception as exc:
                        self.framing_failed(receiver, exc)
        hybrid = aux and not self.overlay_error
        if not hybrid and adjust is None:
            return self.api.call(
                "prepare", C.byref(self.handle), self.hwnd, frame.handle, buf, w, h
            )
        with self.api.gate:
            ok = self.api.call("prepare", C.byref(self.handle), self.hwnd,
                               frame.handle, None, 0, 0)
            if ok and not hybrid:
                from overlay import Viewer, write_badge
                viewer = Viewer.from_address(Ptr.from_address(self.handle.value).value)
                adjust(viewer)
                write_badge(viewer, badge)
            elif ok:
                provisional = False
                try:
                    item = aux.fetch()
                    if item is None and preview_badge and receiver.raw_session is None:
                        item = aux.fetch_preview()
                        if item is not None:
                            # The diagnostic warning and these pixels must travel together.
                            provisional = True
                            badge = preview_badge
                    self.pipeline.apply(self.handle, frame, item, badge, receiver.session, adjust)
                except Exception as exc:
                    self.overlay_failed(receiver, exc)
                    if provisional:
                        return False  # Never present a partial draw without the warning.
            return ok

    def present(self):
        return self.api.call("show", self.handle)

    def blank(self):
        return self.api.call("blank", self.handle)

    def close(self):
        self.reset_overlay()
        self.reset_framing()
        if self.handle:
            self.api.dll.ft_drop(self.handle)
            self.handle = Ptr()
