"""Diagnostics framing. The software USB fallback shares the same rectangles."""

import ctypes as C
from hashlib import sha256
from functools import lru_cache
import struct

from overlay import F, P, U, Resources, compile_programs, method, verify_bridge
from paths import APP
from color_lut import resolve_lut


@lru_cache(maxsize=8)
def layout(width, height, canvas_width, canvas_height, framing):
    """Visible corrected source and destination rectangles, both as x, y, w, h."""
    left, top, w, h = 0, 0, width, height
    if framing.crop_on:
        left = round(width * framing.left / 100)
        top = round(height * framing.top / 100)
        w = max(1, width - left - round(width * framing.right / 100))
        h = max(1, height - top - round(height * framing.bottom / 100))
    # Fit the cropped image without stretching. Zoom can fill unused bars
    # before the corresponding axis has to be clipped at the window edges.
    scale = min(canvas_width / w, canvas_height / h)
    if framing.zoom_on and framing.zoom != 100:
        scale = scale * framing.zoom / 100
    dw = min(canvas_width, max(1, round(w * scale)))
    dh = min(canvas_height, max(1, round(h * scale)))
    sw = min(w, max(1, round(canvas_width / scale)))
    sh = min(h, max(1, round(canvas_height / scale)))
    return (left + (w - sw) // 2, top + (h - sh) // 2, sw, sh,
            (canvas_width - dw) // 2, (canvas_height - dh) // 2, dw, dh)


# Index bits are lens, edge and LUT. Compile each fixed combination only once.
PIXELS = ("fitOnly", "lensOnly", "edgeOnly", "reframe",
          "fitLut", "lensLut", "edgeLut", "reframeLut")
ENTRIES = ('vertex', *PIXELS)
HEADER = struct.Struct('<32s9I')
CACHE_SHA256 = "7d68c55ad71dda3ff4ec2b58c4cd7780dc1232ef1932a11d5ef998285e74b24f"


@lru_cache(maxsize=1)
def shaders():
    """Use only pinned shader bytes built from the accompanying source."""
    verify_bridge()
    native = APP / 'native'
    try:
        bundle = (native / 'framing.cso').read_bytes()
    except OSError:
        bundle = b''
    if sha256(bundle).hexdigest() == CACHE_SHA256:
        digest, *lengths = HEADER.unpack_from(bundle)
        if digest == sha256((native / 'framing.hlsl').read_bytes()).digest():
            codes = {}
            offset = HEADER.size
            for name, length in zip(ENTRIES, lengths):
                codes[name] = bundle[offset:offset + length]
                offset += length
            return codes
    return compile_programs('framing.hlsl', ENTRIES)


class InitialData(C.Structure):
    _fields_ = [("data", P), ("pitch", U), ("slice_pitch", U)]


class Framer(Resources):
    """An immediate D3D11 pass over the fitted image. No frame queue or readback."""
    def __init__(self):
        super().__init__()
        self.codes = shaders()  # verifies the bridge before reading a Viewer
        self.color = Resources()
        self.table = None

    def close(self):
        self.color.close()
        self.table = None
        super().close()

    def set_lut(self, table):
        """Upload only when the selected table or device changes."""
        if self.table is table:
            return
        self.color.close()
        self.table = None
        if table is not None:
            n = table.size
            # D3D11_TEXTURE3D_DESC, RGBA16F, immutable, shader resource.
            desc = (U*9)(n, n, n, 1, 10, 1, 8, 0, 0)
            pixels = C.c_char_p(table.pixels)
            initial = InitialData(C.cast(pixels, P), n*8, n*n*8)
            self.color.device = self.device
            texture = self.color.create(6, (P, desc), (P, C.byref(initial)))
            self.color_view = self.color.create(7, (P, texture), (P, None))
            self.table = table

    def setup(self, v, w, h):
        self.device = v.device
        self.view, self.texture_in = self.texture(w, h)
        self.vs = self.create(12, (P, self.codes['vertex']),
                              (C.c_size_t, len(self.codes['vertex'])), (P, None))
        self.pixels = {}
        linear = struct.pack('<4IfII6f', 0x15, 3, 3, 3, 0, 1, 1, 0, 0, 0, 0, 0, 100)
        self.sampler = self.create(23, (P, linear))
        # D3D11_BUFFER_DESC, 3 float4 registers, default usage, constant buffer.
        self.buffer = self.create(3, (P, (U*6)(48, 0, 4, 0, 0, 0)), (P, None))
        self.settings = None
        self.has_lut = False
        ctx = v.context
        self.resource = method(ctx, 8, None, U, U, P)
        self.pixel = method(ctx, 9, None, P, P, U)
        self.sampling = method(ctx, 10, None, U, U, P)
        self.vertex = method(ctx, 11, None, P, P, U)
        self.draw = method(ctx, 13, None, U, U)
        self.constants = method(ctx, 16, None, U, U, P)
        self.topology = method(ctx, 24, None, U)
        self.target = method(ctx, 33, None, U, P, P)
        self.viewport = method(ctx, 44, None, U, P)
        self.copy = method(ctx, 46, None, P, U, U, U, U, P, U, P)
        self.update = method(ctx, 48, None, P, U, P, P, U, U)

    def apply(self, v, frame, framing):
        if not framing.active:
            return
        table = resolve_lut(framing.lut) if framing.lut_on else None
        if table is None and not framing.geometry_active:
            return
        width, height = frame.width, frame.height
        # Match renderer.cpp fit() exactly, including odd window dimensions.
        w, h = v.w, v.h
        if w * height > h * width:
            w = max(1, (h * width + height // 2) // height)
        else:
            h = max(1, (w * height + width // 2) // width)
        key = (v.device, w, h)
        if key != self.key:
            self.close()
            self.setup(v, w, h)
            self.key = key
        self.set_lut(table)
        settings = (width, height, v.w, v.h, framing)
        if settings != self.settings or self.has_lut != (table is not None):
            k1, k2 = framing.coefficients
            variant = int(bool(k1)) | (int(bool(k2)) << 1) | (int(table is not None) << 2)
            if variant not in self.pixels:
                code = self.codes[PIXELS[variant]]
                self.pixels[variant] = self.create(15, (P, code), (C.c_size_t, len(code)), (P, None))
            self.ps = self.pixels[variant]
            self.has_lut = table is not None
            sx, sy, sw, sh, dx, dy, dw, dh = layout(*settings)
            diag2 = width * width + height * height
            data = (F*12)(sx/width, sy/height, sw/width, sh/height,
                          dx, dy, 1/dw, 1/dh, 4*width*width/diag2,
                          4*height*height/diag2, k1, k2)
            self.update(self.buffer, 0, None, data, 0, 0)
            self.settings = settings
        x, y = (v.w - w) // 2, (v.h - h) // 2
        self.copy(self.texture_in, 0, 0, 0, 0, v.back, 0, (U*6)(x, y, 0, x+w, y+h, 1))
        try:
            self.topology(4)
            self.vertex(self.vs, None, 0)
            self.pixel(self.ps, None, 0)
            self.sampling(0, 1, C.byref(P(self.sampler)))
            self.resource(0, 1, C.byref(P(self.view)))
            if self.has_lut:
                self.resource(1, 1, C.byref(P(self.color_view)))
            self.constants(0, 1, C.byref(P(self.buffer)))
            self.viewport(1, (F*6)(0, 0, v.w, v.h, 0, 1))
            self.target(1, C.byref(P(v.rtv)), None)
            self.draw(3, 0)
        finally:
            # Leave the context clean for hybrid compositing and ResizeBuffers.
            null = C.byref(P())
            self.target(0, None, None)
            self.resource(0, 1, null)
            if self.has_lut:
                self.resource(1, 1, null)
            self.constants(0, 1, null)
            self.sampling(0, 1, null)
            self.pixel(None, None, 0)
            self.vertex(None, None, 0)
