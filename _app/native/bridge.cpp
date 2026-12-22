// TCP Video Streamer. Only public FFmpeg 8.0 APIs and headers.
// FFmpeg owns all pictures. The mailbox retains each AVFrame until it is drawn
// or superseded. No decoded image data passes through Python or CPU memory.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#define API extern "C" __declspec(dllexport)
#else
#include <dlfcn.h>
#define API extern "C" __attribute__((visibility("default")))
#endif
extern "C" {
#include <libavcodec/avcodec.h>
#include <libavutil/hwcontext.h>
}
#ifndef FT_TEST_SOFTWARE
#include <libavutil/hwcontext_d3d11va.h>
extern "C" int ft_draw(void **, void *, void *, int, int, int, char *, int);
extern "C" int ft_badge(void *, const void *, int, int, char *, int);
extern "C" int ft_present(void *, char *, int);
extern "C" int ft_clear(void *, char *, int);
extern "C" void ft_render_free(void **);
#endif

#define CODEC_FUNCTIONS(X) \
 X(avcodec_version) X(avcodec_find_decoder_by_name) X(avcodec_alloc_context3) \
 X(avcodec_free_context) X(avcodec_open2) X(av_packet_alloc) X(av_new_packet) \
 X(av_packet_free) X(avcodec_send_packet) X(avcodec_receive_frame)
#define UTIL_FUNCTIONS(X) \
 X(avutil_version) X(av_frame_alloc) X(av_frame_free) X(av_strerror) \
 X(av_buffer_ref) X(av_buffer_unref) X(av_hwdevice_ctx_create)

#define DECLARE(fn) decltype(&fn) fn##_ptr;
struct Functions { CODEC_FUNCTIONS(DECLARE) UTIL_FUNCTIONS(DECLARE) };
static Functions api;
static bool ready = false;
static int fail(char *error, int capacity, const char *reason, int code=0) {
    char detail[180] = {};
    if (code && ready) api.av_strerror_ptr(code, detail, sizeof(detail));
    if (error && capacity>0)
        snprintf(error, capacity, "%s%s%s", reason, code?" - ":"", detail);
    return code==AVERROR_INVALIDDATA ? -2 : -1;
}
#ifdef _WIN32
#define RESOLVE(h,n) GetProcAddress((HMODULE)h, n)
#else
#define RESOLVE(h,n) dlsym(h,n)
#endif
#define LOOKUP(module,fn) do { \
    table.fn##_ptr=reinterpret_cast<decltype(&fn)>(RESOLVE(module, #fn)); \
    if (!table.fn##_ptr) return fail(err, n, "Missing FFmpeg symbol " #fn); \
} while (0);
#define CF(fn) LOOKUP(codec,fn)
#define UF(fn) LOOKUP(util,fn)

// Called once on the main thread with handles to the libraries already loaded
// by the hash-pinned PyAV wheel. No library search, downloads or path changes.
API int ft_bind(void *codec,void *util,char *err,int n) {
    if(!codec || !util) return fail(err,n,"Missing FFmpeg module");
    Functions table = {};
    CODEC_FUNCTIONS(CF)
    UTIL_FUNCTIONS(UF)
    if (table.avcodec_version_ptr()!=LIBAVCODEC_VERSION_INT ||
        table.avutil_version_ptr()!=LIBAVUTIL_VERSION_INT)
        return fail(err,n,"Expected FFmpeg 8.0 (avcodec 62.11.100, avutil 60.8.100)");
    if(!ready) { api=table; ready=true; }
    return 1;
}
#ifndef FT_TEST_SOFTWARE
static AVPixelFormat choose_format(AVCodecContext*, const AVPixelFormat *formats) {
    for (; formats && *formats!=AV_PIX_FMT_NONE; ++formats)
        if (*formats==AV_PIX_FMT_D3D11) return *formats;
    return AV_PIX_FMT_NONE;
}
#endif
API int ft_new(void **decoder, int avc, char *err, int n) {
    if (!ready || !decoder || *decoder) return fail(err,n,"Bad decoder state");
    const AVCodec *codec=api.avcodec_find_decoder_by_name_ptr(avc ? "h264" : "hevc");
    if (!codec) return fail(err,n,"Video decoder missing");
    AVCodecContext *ctx=api.avcodec_alloc_context3_ptr(codec);
    if (!ctx) return fail(err,n,"Cannot allocate Video context");
    int status;
#ifndef FT_TEST_SOFTWARE
    status=api.av_hwdevice_ctx_create_ptr(&ctx->hw_device_ctx, AV_HWDEVICE_TYPE_D3D11VA,
                                           nullptr,nullptr,0);
    if (status<0) {
        api.avcodec_free_context_ptr(&ctx);
        return fail(err,n,"Cannot initialize D3D11VA",status);
    }
    ctx->get_format=choose_format;
    // Keep the displayed picture and a waiting picture outside the decoder picture buffer.
    ctx->extra_hw_frames=4;
#endif
    ctx->thread_count=1;
    ctx->thread_type=FF_THREAD_SLICE;
    ctx->flags|=AV_CODEC_FLAG_LOW_DELAY|AV_CODEC_FLAG_OUTPUT_CORRUPT;
    ctx->flags2|=AV_CODEC_FLAG2_SHOW_ALL;
    status=api.avcodec_open2_ptr(ctx,codec,nullptr);
    if(status<0) {
        api.avcodec_free_context_ptr(&ctx);
        return fail(err,n,"Video open failed",status);
    }
    *decoder=ctx;
    return 1;
}
API void ft_close(void *decoder) {
    AVCodecContext *ctx=(AVCodecContext*)decoder;
    if (ctx && ready) api.avcodec_free_context_ptr(&ctx);
}
API int ft_send(void *decoder,const uint8_t *bytes, int size, int64_t idx, char *err, int n) {
    if (!decoder || size<0 || size>64*1024*1024 || (size && !bytes))
        return fail(err,n,"Invalid packet");
    AVPacket *pkt=nullptr;
    if (size) {
        pkt=api.av_packet_alloc_ptr();
        if(!pkt) return fail(err,n,"Cannot allocate packet");
        int rc=api.av_new_packet_ptr(pkt,size);
        if(rc<0) {
            api.av_packet_free_ptr(&pkt);
            return fail(err,n,"Cannot allocate compressed input",rc);
        }
        memcpy(pkt->data,bytes,size);
        pkt->pts=idx; // correlation only, no synthetic frame pacing
    }
    int rc=api.avcodec_send_packet_ptr((AVCodecContext*)decoder,pkt);
    if(pkt) api.av_packet_free_ptr(&pkt);
    return rc<0 ? fail(err,n,"Video input",rc) : 1;
}
struct Picture {
    void *frame;
    int64_t idx;
    int width, height, corrupt, hardware;
};
API int ft_get(void *decoder, Picture *out, char *err,int n) {
    if (!decoder || !out) return fail(err,n,"Invalid output");
    *out={};
    AVFrame *f=api.av_frame_alloc_ptr();
    if (!f) return fail(err,n,"Cannot allocate AVFrame");
    int rc=api.avcodec_receive_frame_ptr((AVCodecContext*)decoder,f);
    if(rc<0) {
        api.av_frame_free_ptr(&f);
        if(rc==AVERROR(EAGAIN) || rc==AVERROR_EOF) return 0;
        return fail(err,n,"Video output",rc);
    }
#ifndef FT_TEST_SOFTWARE
    if(f->format!=AV_PIX_FMT_D3D11 || !f->hw_frames_ctx || !f->data[0]) {
        api.av_frame_free_ptr(&f);
        return fail(err,n,"Decoder did not return a D3D11 texture");
    }
#endif
    out->frame=f;
    out->idx=f->pts;
    out->width=f->width;
    out->height=f->height;
    out->corrupt=!!((f->flags&AV_FRAME_FLAG_CORRUPT) || f->decode_error_flags);
    out->hardware=f->format==AV_PIX_FMT_D3D11;
    return 1;
}
API void ft_release(void *picture) {
    AVFrame *f=(AVFrame*)picture;
    if (ready && f) api.av_frame_free_ptr(&f);
}
#ifndef FT_TEST_SOFTWARE
// The decoder thread uses the FFmpeg device's own recursive lock. Use it
// around every immediate-context operation on the window thread as well.
struct Display {
    void *renderer;
    AVBufferRef *device_ref;
    AVD3D11VADeviceContext *dev;
};
struct Guard {
    AVD3D11VADeviceContext *d;
    explicit Guard(AVD3D11VADeviceContext *v): d(v) { d->lock(d->lock_ctx); }
    ~Guard() { d->unlock(d->lock_ctx); }
};
API void ft_drop(void *display) {
    Display *d=(Display*)display;
    if (!d) return;
    { Guard lock(d->dev); ft_render_free(&d->renderer); }
    api.av_buffer_unref_ptr(&d->device_ref);
    free(d);
}
API int ft_prepare(void **display, void *window,void *picture,
                   const void *badge,int w,int h,char *err,int n) {
    AVFrame *f=(AVFrame*)picture;
    if (!display || !window || !f || f->format!=AV_PIX_FMT_D3D11 || !f->hw_frames_ctx)
        return fail(err,n,"Cannot draw this frame");
    AVHWFramesContext *pool=(AVHWFramesContext*)f->hw_frames_ctx->data;
    if(!pool || !pool->device_ctx || pool->device_ctx->type!=AV_HWDEVICE_TYPE_D3D11VA)
        return fail(err,n,"Invalid frame pool");
    auto *dev=(AVD3D11VADeviceContext*)pool->device_ctx->hwctx;
    if(!dev || !dev->lock || !dev->unlock)
        return fail(err,n,"Missing D3D11 context lock");
    Display *d=(Display*)*display;
    if(d && d->dev!=dev) {
        ft_drop(d);
        *display=nullptr;
        d=nullptr;
    }
    if(!d) {
        d=(Display*)calloc(1,sizeof(Display));
        if (!d) return fail(err,n,"Cannot allocate renderer state");
        d->dev=dev;
        d->device_ref=api.av_buffer_ref_ptr(pool->device_ref);
        if(!d->device_ref) { free(d); return fail(err,n,"Cannot retain D3D11 device"); }
        *display=d;
    }
    Guard guard(dev);
    int rc=ft_draw(&d->renderer,window,f->data[0],(int)(intptr_t)f->data[1],
                   f->width,f->height,err,n);
    if (rc>0 && badge) rc=ft_badge(d->renderer,badge,w,h,err,n);
    return rc;
}
API int ft_show(void *display, char *err,int n) {
    Display *d=(Display*)display;
    if (!d || !d->renderer) return fail(err,n,"No image ready to present");
    Guard guard(d->dev);
    return ft_present(d->renderer,err,n);
}
API int ft_blank(void *display, char *err,int n) {
    Display *d=(Display*)display;
    if (!d || !d->renderer) return 0;
    Guard guard(d->dev);
    return ft_clear(d->renderer,err,n);
}
#endif
