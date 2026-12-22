// Diagnostics only. One inverse lookup per pixel in the current video image.
// The fitted picture excludes letterbox bars. HUD and warnings are drawn later.
Texture2D<float4> video : register(t0);
Texture3D<float4> colors : register(t1);
SamplerState linearClamp : register(s0);
cbuffer Adjustment : register(b0) {
    float4 crop;         // corrected source origin and span in normalized units
    float4 destination;  // canvas pixel origin and inverse span
    float4 optics;       // normalized squared x/y radii, lens k1, edge k2
};

float4 vertex(uint id : SV_VertexID) : SV_Position {
    float2 q = float2((id << 1) & 2, id & 2);
    return float4(q * float2(2,-2) + float2(-1,1), 0, 1);
}

// Entry points supply compile-time flags. Inactive corrections disappear
// from the compiled pixel program, including the entire 3D lookup.
float4 transform(float4 pos, bool lens, bool edge, bool color) {
    float2 q = (pos.xy - destination.xy) * destination.zw;
    if (any(q < 0) || any(q >= 1)) return float4(0,0,0,1);
    float2 uv = crop.xy + q * crop.zw;
    if (lens || edge) {
        float2 d = uv - 0.5;
        float r2 = dot(d * d, optics.xy);
        float k = (lens ? optics.z : 0) + (edge ? optics.w * r2 : 0);
        uv = 0.5 + d * (1 + k * r2);
        if (any(uv < 0) || any(uv > 1)) return float4(0,0,0,1);
    }
    float3 rgb = video.SampleLevel(linearClamp, uv, 0).rgb;
    if (color) {
        uint width, height, depth;
        colors.GetDimensions(width, height, depth);
        // Map input endpoints to the centers of the first and last texels.
        float3 p = (rgb * (width - 1) + 0.5) / width;
        rgb = colors.SampleLevel(linearClamp, p, 0).rgb;
    }
    return float4(rgb, 1);
}

float4 fitOnly(float4 p : SV_Position) : SV_Target { return transform(p, false, false, false); }
float4 lensOnly(float4 p : SV_Position) : SV_Target { return transform(p, true, false, false); }
float4 edgeOnly(float4 p : SV_Position) : SV_Target { return transform(p, false, true, false); }
float4 reframe(float4 p : SV_Position) : SV_Target { return transform(p, true, true, false); }
float4 fitLut(float4 p : SV_Position) : SV_Target { return transform(p, false, false, true); }
float4 lensLut(float4 p : SV_Position) : SV_Target { return transform(p, true, false, true); }
float4 edgeLut(float4 p : SV_Position) : SV_Target { return transform(p, false, true, true); }
float4 reframeLut(float4 p : SV_Position) : SV_Target { return transform(p, true, true, true); }
