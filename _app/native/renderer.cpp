// TCP Video Streamer: single-window D3D11 video processor on FFmpeg's decoder device.
// Calls are made on the HWND thread, serialized with that device's decoder.
// ft_draw borrows one retained AVFrame's texture and array slice until the
// GPU commands have been submitted. No mapping, readback or RGB video upload.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <stdio.h>
#include <stdlib.h>

namespace {
constexpr DXGI_FORMAT RGB = DXGI_FORMAT_B8G8R8A8_UNORM;

template<class T> static void release(T *&p) {
    if (p) p->Release();
    p = nullptr;
}
template<class T> struct Temp {
    T *p = nullptr;
    ~Temp() { release(p); }
    T *operator->() const { return p; }
};
struct Error {
    char *message;
    int size;
    int set(const char *what, HRESULT hr = E_INVALIDARG) const {
        if (message && size > 0) {
            snprintf(message, static_cast<size_t>(size), "%s (0x%08X)", what,
                     static_cast<unsigned>(hr));
            message[size-1] = 0;
        }
        return -1;
    }
};
#define CHECK(call, what) do { HRESULT result = (call); \
    if (FAILED(result)) return error.set(what, result); } while (0)

struct Viewer {
    HWND window;
    ID3D11Device *device;
    ID3D11DeviceContext *context;
    ID3D11VideoDevice *video;
    ID3D11VideoContext *vc;
    IDXGISwapChain1 *chain;
    ID3D11Texture2D *back;
    ID3D11RenderTargetView *rtv;
    ID3D11VideoProcessorEnumerator *enumerator;
    ID3D11VideoProcessor *processor;
    ID3D11VideoProcessorOutputView *out;
    ID3D11Texture2D *intermediate;
    ID3D11Texture2D *badge;
    UINT winW, winH, texW, texH, visibleW, visibleH, sequence;
    DXGI_FORMAT input;
    bool drawn;
};

static void reset_processor(Viewer *r) {
    release(r->out);
    release(r->intermediate);
    release(r->processor);
    release(r->enumerator);
    r->drawn = false;
}

static void reset_surface(Viewer *r) {
    reset_processor(r);
    release(r->rtv);
    release(r->back);
}

static void dispose(Viewer *r) {
    if (!r) return;
    reset_surface(r);
    release(r->badge);
    release(r->chain);
    release(r->vc);
    release(r->video);
    // Retiring a flip-model chain must precede creating another on this HWND.
    if (r->context) r->context->Flush();
    release(r->context);
    release(r->device);
    free(r);
}

static int create(Viewer *r, HWND window, ID3D11Device *dev, UINT w, UINT h,
                  Error error) {
    r->window = window;
    dev->AddRef();
    r->device = dev;
    dev->GetImmediateContext(&r->context);
    CHECK(dev->QueryInterface(IID_PPV_ARGS(&r->video)), "D3D11 video device");
    CHECK(r->context->QueryInterface(IID_PPV_ARGS(&r->vc)), "D3D11 video context");
    Temp<IDXGIDevice1> dxgi;
    Temp<IDXGIAdapter> adapter;
    Temp<IDXGIFactory2> factory;
    CHECK(dev->QueryInterface(IID_PPV_ARGS(&dxgi.p)), "DXGI device");
    CHECK(dxgi->GetAdapter(&adapter.p), "Decoder adapter");
    CHECK(adapter->GetParent(IID_PPV_ARGS(&factory.p)), "DXGI factory");
    CHECK(dxgi->SetMaximumFrameLatency(1), "One-frame queue limit");

    DXGI_SWAP_CHAIN_DESC1 desc = {};
    desc.Width = w;
    desc.Height = h;
    desc.Format = RGB;
    desc.SampleDesc.Count = 1;
    desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    desc.BufferCount = 2;
    desc.Scaling = DXGI_SCALING_STRETCH;
    desc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
    desc.AlphaMode = DXGI_ALPHA_MODE_IGNORE;
    CHECK(factory->CreateSwapChainForHwnd(dev, window, &desc, nullptr, nullptr,
                                          &r->chain), "Create flip swap chain");
    factory->MakeWindowAssociation(window, DXGI_MWA_NO_ALT_ENTER);
    r->winW = w;
    r->winH = h;
    return 1;
}

static int resize(Viewer *r, UINT w, UINT h, Error error) {
    if (r->winW != w || r->winH != h) {
        reset_surface(r);
        r->context->Flush();
        CHECK(r->chain->ResizeBuffers(0, w, h, DXGI_FORMAT_UNKNOWN, 0),
              "Resize swap chain");
        r->winW = w;
        r->winH = h;
    }
    if (!r->back)
        CHECK(r->chain->GetBuffer(0, IID_PPV_ARGS(&r->back)), "DXGI back buffer");
    if (!r->rtv)
        CHECK(r->device->CreateRenderTargetView(r->back, nullptr, &r->rtv),
              "Create render target");
    return 1;
}

static RECT fit(UINT w, UINT h, UINT sw, UINT sh) {
    UINT dw = w, dh = h;
    if (static_cast<UINT64>(w) * sh > static_cast<UINT64>(h) * sw)
        dw = static_cast<UINT>((static_cast<UINT64>(h) * sw + sh / 2) / sh);
    else
        dh = static_cast<UINT>((static_cast<UINT64>(w) * sh + sw / 2) / sw);
    if (!dw) dw = 1;
    if (!dh) dh = 1;
    LONG x = (w - dw) / 2, y = (h - dh) / 2;
    return {x, y, x + static_cast<LONG>(dw), y + static_cast<LONG>(dh)};
}

static int configure(Viewer *r, const D3D11_TEXTURE2D_DESC &tex,
                     UINT w, UINT h, Error error) {
    if (r->out && r->texW == tex.Width && r->texH == tex.Height &&
        r->input == tex.Format && r->visibleW == w && r->visibleH == h)
        return 1;
    reset_processor(r);

    D3D11_VIDEO_PROCESSOR_CONTENT_DESC desc = {};
    desc.InputFrameFormat = D3D11_VIDEO_FRAME_FORMAT_PROGRESSIVE;
    // Equal nominal rates request one output per submitted frame. The stream
    // remains unclocked and can change between 30, 60 and 100 fps.
    desc.InputFrameRate = desc.OutputFrameRate = {60, 1};
    desc.InputWidth = tex.Width;
    desc.InputHeight = tex.Height;
    desc.OutputWidth = r->winW;
    desc.OutputHeight = r->winH;
    desc.Usage = D3D11_VIDEO_USAGE_OPTIMAL_SPEED;
    CHECK(r->video->CreateVideoProcessorEnumerator(&desc, &r->enumerator),
          "Enumerate D3D11 video processing");
    UINT inputCaps = 0, outputCaps = 0;
    CHECK(r->enumerator->CheckVideoProcessorFormat(tex.Format, &inputCaps),
          "Check YUV input support");
    CHECK(r->enumerator->CheckVideoProcessorFormat(RGB, &outputCaps),
          "Check BGRA output support");
    // D3D11_VIDEO_PROCESSOR_FORMAT_SUPPORT flags (absent in older MinGW headers).
    constexpr UINT inputSupport = 0x1, outputSupport = 0x2;
    if (!(inputCaps & inputSupport) || !(outputCaps & outputSupport))
        return error.set("GPU cannot convert decoder texture to BGRA", E_NOTIMPL);
    CHECK(r->video->CreateVideoProcessor(r->enumerator, 0, &r->processor),
          "Create D3D11 video processor");

    D3D11_VIDEO_PROCESSOR_OUTPUT_VIEW_DESC dst = {};
    dst.ViewDimension = D3D11_VPOV_DIMENSION_TEXTURE2D;
    if (FAILED(r->video->CreateVideoProcessorOutputView(r->back, r->enumerator,
                                                        &dst, &r->out))) {
        // Some drivers require a separate video output surface. This fallback
        // only adds a GPU copy, never a readback.
        D3D11_TEXTURE2D_DESC tmp = {};
        tmp.Width = r->winW;
        tmp.Height = r->winH;
        tmp.MipLevels = tmp.ArraySize = tmp.SampleDesc.Count = 1;
        tmp.Format = RGB;
        tmp.BindFlags = D3D11_BIND_RENDER_TARGET;
        CHECK(r->device->CreateTexture2D(&tmp, nullptr, &r->intermediate),
              "Create GPU output texture");
        CHECK(r->video->CreateVideoProcessorOutputView(r->intermediate, r->enumerator,
                                                        &dst, &r->out),
              "Video processor output view");
    }

    // Crop decoder alignment padding, preserve the camera's aspect ratio, and
    // use video-range BT.709 consistent with this SDR goggles feed.
    RECT source = {0, 0, static_cast<LONG>(w), static_cast<LONG>(h)};
    RECT dest = fit(r->winW, r->winH, w, h);
    RECT target = {0, 0, static_cast<LONG>(r->winW), static_cast<LONG>(r->winH)};
    D3D11_VIDEO_PROCESSOR_COLOR_SPACE in = {}, out = {};
    in.YCbCr_Matrix = 1;
    in.Nominal_Range = D3D11_VIDEO_PROCESSOR_NOMINAL_RANGE_16_235;
    out.Nominal_Range = D3D11_VIDEO_PROCESSOR_NOMINAL_RANGE_0_255;
    D3D11_VIDEO_COLOR black = {};
    black.RGBA.A = 1;
    auto vp = r->processor;
    r->vc->VideoProcessorSetStreamAutoProcessingMode(vp, 0, FALSE);
    r->vc->VideoProcessorSetStreamFrameFormat(vp, 0, desc.InputFrameFormat);
    r->vc->VideoProcessorSetStreamColorSpace(vp, 0, &in);
    r->vc->VideoProcessorSetOutputColorSpace(vp, &out);
    r->vc->VideoProcessorSetOutputBackgroundColor(vp, FALSE, &black);
    r->vc->VideoProcessorSetOutputTargetRect(vp, TRUE, &target);
    r->vc->VideoProcessorSetStreamSourceRect(vp, 0, TRUE, &source);
    r->vc->VideoProcessorSetStreamDestRect(vp, 0, TRUE, &dest);
    r->texW = tex.Width;
    r->texH = tex.Height;
    r->visibleW = w;
    r->visibleH = h;
    r->input = tex.Format;
    r->sequence = 0;
    return 1;
}
} // namespace

extern "C" void ft_render_free(void **renderer) {
    if (!renderer) return;
    dispose(static_cast<Viewer *>(*renderer));
    *renderer = nullptr;
}

extern "C" int ft_draw(void **renderer, void *hwnd, void *texture, int slice,
                       int width, int height, char *message, int size) {
    Error error{message, size};
    if (!renderer || !hwnd || !texture || width < 1 || height < 1 || slice < 0)
        return error.set("Bad video frame");
    auto window = static_cast<HWND>(hwnd);
    auto tex = static_cast<ID3D11Texture2D *>(texture);
    auto r = static_cast<Viewer *>(*renderer);
    if (r) r->drawn = false;
    RECT client;
    if (!GetClientRect(window, &client))
        return error.set("Window handle unavailable", HRESULT_FROM_WIN32(GetLastError()));
    if (IsIconic(window) || client.right < 16 || client.bottom < 16) return 0;
    UINT w = client.right, h = client.bottom;
    D3D11_TEXTURE2D_DESC desc;
    tex->GetDesc(&desc);
    if (static_cast<UINT>(width) > desc.Width || static_cast<UINT>(height) > desc.Height ||
        static_cast<UINT>(slice) >= desc.ArraySize ||
        (desc.Format != DXGI_FORMAT_NV12 && desc.Format != DXGI_FORMAT_P010))
        return error.set("Expected a valid NV12/P010 decoder slice");
    Temp<ID3D11Device> device;
    tex->GetDevice(&device.p);
    if (!r || r->window != window || r->device != device.p) {
        ft_render_free(renderer);
        r = static_cast<Viewer *>(calloc(1, sizeof(Viewer)));
        if (!r) return error.set("Allocate renderer", E_OUTOFMEMORY);
        if (create(r, window, device.p, w, h, error) < 0) {
            dispose(r);
            return -1;
        }
        *renderer = r;
    }
    if (resize(r, w, h, error) < 0 ||
        configure(r, desc, width, height, error) < 0) return -1;
    D3D11_VIDEO_PROCESSOR_INPUT_VIEW_DESC src = {};
    src.ViewDimension = D3D11_VPIV_DIMENSION_TEXTURE2D;
    src.Texture2D.ArraySlice = static_cast<UINT>(slice);
    Temp<ID3D11VideoProcessorInputView> view;
    CHECK(r->video->CreateVideoProcessorInputView(tex, r->enumerator, &src, &view.p),
          "Open decoder slice on GPU");
    D3D11_VIDEO_PROCESSOR_STREAM stream = {};
    stream.Enable = TRUE;
    stream.InputFrameOrField = r->sequence;
    stream.pInputSurface = view.p;
    CHECK(r->vc->VideoProcessorBlt(r->processor, r->out, r->sequence, 1, &stream),
          "GPU video conversion and scaling");
    ++r->sequence;
    if (r->intermediate) r->context->CopyResource(r->back, r->intermediate);
    r->drawn = true;
    return 1;
}

extern "C" int ft_badge(void *renderer, const void *bgra, int width, int height,
                        char *message, int size) {
    Error error{message, size};
    auto r = static_cast<Viewer *>(renderer);
    if (!r || !r->drawn) return 0;
    if (!bgra || width < 1 || height < 1 || width > 640 || height > 52)
        return error.set("Invalid status badge");
    if (!r->badge) {
        D3D11_TEXTURE2D_DESC desc = {};
        desc.Width = 640;
        desc.Height = 52;
        desc.MipLevels = desc.ArraySize = desc.SampleDesc.Count = 1;
        desc.Format = RGB;
        CHECK(r->device->CreateTexture2D(&desc, nullptr, &r->badge),
              "Create status texture");
    }
    // The only CPU upload is this optional status label. Clip to tiny windows.
    D3D11_BOX box = {0, 0, 0, static_cast<UINT>(width), static_cast<UINT>(height), 1};
    if (box.right > r->winW) box.right = r->winW;
    if (box.bottom > r->winH) box.bottom = r->winH;
    r->context->UpdateSubresource(r->badge, 0, &box, bgra, 4u * width, 0);
    r->context->CopySubresourceRegion(r->back, 0, 0, 0, 0, r->badge, 0, &box);
    return 1;
}

extern "C" int ft_present(void *renderer, char *message, int size) {
    Error error{message, size};
    auto r = static_cast<Viewer *>(renderer);
    if (!r || !r->drawn) return 0;
    r->drawn = false;
    HRESULT hr = r->chain->Present(0, DXGI_PRESENT_DO_NOT_WAIT);
    if (hr == DXGI_ERROR_WAS_STILL_DRAWING || hr == DXGI_STATUS_OCCLUDED) return 0;
    if (FAILED(hr)) return error.set("DXGI Present", hr);
    return 1;
}

extern "C" int ft_clear(void *renderer, char *message, int size) {
    auto r = static_cast<Viewer *>(renderer);
    if (!r || !r->rtv) return 0;
    const float black[] = {0, 0, 0, 1};
    r->context->ClearRenderTargetView(r->rtv, black);
    r->drawn = true;
    return ft_present(r, message, size);
}
