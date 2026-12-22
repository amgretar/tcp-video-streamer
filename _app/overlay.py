"""D3D11 hybrid rendering for the pinned Windows x64 bridge.

Use only the project's own Display and Viewer prefixes (bridge.cpp,
renderer.cpp). No FFmpeg or PyAV object layout is read. All context methods
run on the GUI thread while the decoder gate is held. No mapping in playback.
"""
import ctypes as C
import hashlib
from functools import lru_cache
from paths import APP

P, I, U, F = C.c_void_p, C.c_int, C.c_uint, C.c_float
BGRA, FLOAT4 = 87, 2
BINARY = "a749f90b7a23fd079ad19916f1262aa3dd8f78497be8b946848710073de61ce8"


class Viewer(C.Structure):
    _fields_ = [(x,P) for x in "window device context video vc chain back rtv enumerator processor out tmp badge".split()] + [(x,U) for x in "w h".split()]


def method(handle, index, result, *types):
    table = C.cast(handle,C.POINTER(C.POINTER(P)))[0]
    fn = C.WINFUNCTYPE(result,P,*types)(table[index])
    def invoke(*args):
        return fn(handle,*args)
    return invoke


def release(ptr):
    if ptr:
        method(ptr,2,U)()


def check(rc, operation):
    if rc < 0:
        raise RuntimeError(f"{operation} failed (0x{rc & 0xffffffff:08x})")


def blob(p):
    address = method(p,3,P)()
    size = method(p,4,C.c_size_t)()
    return C.string_at(address,size)


def verify_bridge():
    if C.sizeof(P)!=8 or hashlib.sha256((APP/'native/videogpu.dll').read_bytes()).hexdigest()!=BINARY:
        raise RuntimeError("Hybrid requires the matching bundled GPU component")


def compile_programs(filename, entries):
    verify_bridge()
    src = (APP/'native'/filename).read_bytes()
    compile_shader = C.WinDLL("d3dcompiler_47.dll", winmode=0x800).D3DCompile
    compile_shader.argtypes=[P,C.c_size_t,P,P,P,P,P,U,U,P,P]
    compile_shader.restype=I
    codes = {}
    for name in entries:
        buf,err=P(),P()
        try:
            rc=compile_shader(src,len(src),None,None,None,name.encode(),
                              b'vs_5_0' if name=='vertex' else b'ps_5_0',
                              0,0,C.byref(buf),C.byref(err))
            if rc<0 and err:
                raise RuntimeError(blob(err).decode(errors='replace'))
            check(rc,'Compile '+name)
            codes[name]=blob(buf)
        finally:
            release(err)
            release(buf)
    return codes


ENTRIES = ("vertex", "compareFrames", "selectFrame", "extract", "composite")
OSD_SHA256 = "10425f08862ae7ba37c70da69dafddb43ba68717b34eb3ffb586ac883e1a5332"


@lru_cache(maxsize=1)
def programs():
    """Avoid a startup compile in the presentation path. Honor edited HLSL."""
    import struct
    verify_bridge()
    native = APP / 'native'
    try:
        bundle = (native / 'overlay.cso').read_bytes()
    except OSError:
        bundle = b''
    if hashlib.sha256(bundle).hexdigest() == OSD_SHA256:
        header = struct.Struct('<32s5I')
        digest, *lengths = header.unpack_from(bundle)
        if digest == hashlib.sha256((native / 'overlay.hlsl').read_bytes()).digest():
            offset = header.size
            codes = {}
            for name, length in zip(ENTRIES, lengths):
                codes[name] = bundle[offset:offset + length]
                offset += length
            return codes
    return compile_programs('overlay.hlsl', ENTRIES)


class Resources:
    def __init__(self):
        self.owned=[]
        self.key=None

    def close(self):
        while self.owned:
            release(self.owned.pop())
        self.key=None

    def create(self,index,*args):
        out=P()
        fn=method(self.device,index,I,*[typ for typ,x in args],P)
        check(fn(*(x for typ,x in args),C.byref(out)),f'D3D11 create {index}')
        self.owned.append(out.value)
        return out.value

    def texture(self,w,h,fmt=BGRA,slots=1,target=False):
        desc=(U*11)(w,h,1,slots,fmt,1,0,0,8+(32 if target else 0),0,0)
        texture=self.create(5,(P,desc),(P,None))
        view=self.create(7,(P,texture),(P,None))
        if target:
            return view, self.create(9,(P,texture),(P,None))
        return view,texture


class Pipeline(Resources):
    """Shared-image masks outlive resizes. No swap-chain view is retained."""
    def __init__(self):
        super().__init__()
        self.history=Resources()
        self.serial=None
        self.error=""
        self.frames=0
        self.preview_draws=self.flagged_draws=0
        self.last_preview=False
        self.updates=0
        self.active=False

    def close(self):
        self.history.close()
        super().close()
        self.serial=None
        self.active=False

    def setup(self,v,sw,sh):
        self.device=v.device
        self.context=v.context
        self.shaders={}
        for name,code in programs().items():
            self.shaders[name]=self.create(12 if name=='vertex' else 15,
                (P,code),(C.c_size_t,len(code)),(P,None))
        import struct
        linear=struct.pack('<4IfII6f',0x15,3,3,3,0,1,1,0,0,0,0,0,100)
        self.sampler=self.create(23,(P,linear))
        # Premultiplied mask over the original, low-latency back buffer.
        blend=(U*66)(0,0,1,2,6,1,2,6,1,15)
        self.blend=self.create(20,(P,blend))
        self.blending=method(self.context,35,None,P,P,U)
        b,self.upload=self.texture(sw,sh)
        d,self.winner=self.texture(1,1,FLOAT4,target=True)
        e,self.overlay=self.texture(sw,sh,target=True)
        self.inputs=(P*5)(None,b,None,d,e)
        self.zero=(P*5)()
        ctx=self.context
        self.resource=method(ctx,8,None,U,U,P)
        self.pixel=method(ctx,9,None,P,P,U)
        self.sampling=method(ctx,10,None,U,U,P)
        self.vertex=method(ctx,11,None,P,P,U)
        self.draw=method(ctx,13,None,U,U)
        self.topology=method(ctx,24,None,U)
        self.target=method(ctx,33,None,U,P,P)
        self.viewport=method(ctx,44,None,U,P)
        self.copy=method(ctx,46,None,P,U,U,U,U,P,U,P)
        self.update=method(ctx,48,None,P,U,P,P,U,U)
        self.clear=method(ctx,50,None,P,P)

    def resize_history(self,w,h):
        # Only the native references depend on the fitted window dimensions.
        # Extraction and upload stay at the shared source's resolution.
        history=self.history
        history.close()
        history.device=self.device
        self.slots=max(2,min(8,(96*1024*1024)//(w*h*4)))
        self.position=self.filled=0
        self.inputs[0],self.ring=history.texture(w,h,slots=self.slots)
        self.inputs[2],self.scores=history.texture(self.slots,6,FLOAT4,target=True)
        history.key=(w,h)

    def render(self,name,target,count,w,h,left=0,top=0):
        self.target(1,C.byref(P(target)),None)
        self.resource(0,count,self.inputs)
        self.viewport(1,(F*6)(left,top,w,h,0,1))
        self.pixel(self.shaders[name],None,0)
        self.draw(3,0)

    def apply(self,display,frame,item,badge,session,adjust=None):
        self.active=self.last_preview=False
        if self.error:
            return
        programs()
        v=Viewer.from_address(P.from_address(display.value).value)
        w,h=v.w,v.h
        if w*frame.height>h*frame.width:
            w=max(1,(h*frame.width+frame.height//2)//frame.height)
        else:
            h=max(1,(w*frame.height+frame.width//2)//frame.width)
        x,y=(v.w-w)//2,(v.h-h)//2
        try:
            if item and item[0] < 0 and (not badge or badge[1] > v.w or badge[2] > v.h):
                item = None  # Never crop away a provisional warning.
            if not item:
                self.serial=None
                self.filled=self.position=0
                if adjust:
                    adjust(v)
                return
            generation,first,source=item
            sw,sh=source.width,source.height
            key=(v.device,v.context,frame.width,frame.height,sw,sh,session,generation)
            if key!=self.key:
                self.close()
                self.setup(v,sw,sh)
                self.key=key
            if self.history.key!=(w,h):
                self.resize_history(w,h)
            box=(U*6)(x,y,0,x+w,y+h,1)
            self.copy(self.ring,self.position,0,0,0,v.back,0,box)
            # The ring must always hold the original camera picture. Transform
            # only the live view, before drawing the screen-anchored OSD.
            if adjust:
                adjust(v)
            self.position=(self.position+1)%self.slots
            self.filled=min(self.filled+1,self.slots)
            self.topology(4)
            self.vertex(self.shaders['vertex'],None,0)
            self.sampling(0,1,C.byref(P(self.sampler)))
            try:
                if self.serial!=first:
                    plane=source.planes[0]
                    self.update(self.upload,0,None,plane.buffer_ptr,plane.line_size,0)
                    # selectFrame scans the entire score texture. Exclude
                    # unwritten slices using its initial worst score of 1.
                    if self.filled<self.slots:
                        self.clear(self.scores,(F*4)(0,0,0,1))
                    self.render('compareFrames',self.scores,2,self.filled,6)
                    self.render('selectFrame',self.winner,3,1,1)
                    self.render('extract',self.overlay,4,sw,sh)
                    self.serial=first
                    self.updates+=1
                # Use the side bars for DJI indicators on a wide window.
                # In narrower windows compress just the overlay to fit.
                ow=min(v.w,max(w,round(h*sw/sh)))
                oh=min(v.h,max(h,round(w*sh/sw)))
                self.blending(self.blend,None,0xffffffff)
                self.render('composite',v.rtv,5,ow,oh,(v.w-ow)//2,(v.h-oh)//2)
                self.active=True
                self.frames+=1
                self.last_preview=generation<0
                if self.last_preview:
                    self.preview_draws+=1
            finally:
                # Swap-chain views must never stay bound across ResizeBuffers.
                self.blending(None,None,0xffffffff)
                self.resource(0,5,self.zero)
                self.target(0,None,None)
                self.pixel(None,None,0)
                self.vertex(None,None,0)
                self.sampling(0,1,self.zero)
        finally:
            write_badge(v,badge)


def write_badge(v,badge):
    if badge:
        data,bw,bh=badge
        box=(U*6)(0,0,0,min(bw,v.w),min(bh,v.h),1)
        method(v.context,48,None,P,U,P,P,U,U)(v.back,0,box,data,4*bw,0)
