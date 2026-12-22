// Hybrid USB OSD. All registration and extraction stays on the GPU.
// The swap chain always carries the NEWEST native frame. The ring is read
// solely to find an older reference image for extracting the DJI glyphs.
Texture2DArray<float4> history : register(t0);
Texture2D<float4> sharedView : register(t1);
Texture2D<float4> errors : register(t2);
Texture2D<float4> matchInfo : register(t3);
Texture2D<float4> mask : register(t4);
SamplerState bilinear : register(s0);
struct Vertex { float4 pos:SV_Position; float2 uv:TEXCOORD0; };
Vertex vertex(uint n:SV_VertexID) {
    Vertex v;
    v.uv = float2((n<<1)&2,n&2);
    v.pos = float4(v.uv*float2(2,-2)+float2(-1,1),0,1);
    return v;
}
float lum(float3 x) { return dot(x,float3(.213,.715,.072)); }
float2 mapped(float2 uv, float2 size) { return .5 + (uv-.5)*size; }
float3 source(float2 uv) { return sharedView.SampleLevel(bilinear,uv,0).rgb; }
float3 original(float2 uv,float slot) { return history.SampleLevel(bilinear,float3(uv,slot),0).rgb; }
// Separate source framing (letterbox, pillarbox or full) from time alignment.
float2 layoutSize(int k) {
    uint nw,nh,slots,sw,sh;
    history.GetDimensions(nw,nh,slots);
    sharedView.GetDimensions(sw,sh);
    float ratio=float(nw)*sh/(float(nh)*sw);
    float2 fit=min(float2(ratio,1/ratio),1);
    if(k==0) return fit;
    if(k==1) return 1;
    if(k==2) return fit*.95;
    if(k==3) return fit*.90;
    if(k==4) return fit*.85;
    return fit*.8;
}
// Truncated error is robust to white lettering on a dark scene.
float4 compareFrames(Vertex v):SV_Target {
    int slot=int(v.pos.x), k=int(v.pos.y);
    float2 s=layoutSize(k);
    float total=0;
    [loop] for(int i=0;i<160;i++){
        float2 uv=(float2(i%16,i/16)+.5)/float2(16,10);
        float a=lum(source(mapped(uv,s))),b=lum(original(uv,slot));
        total+=min(.25,abs(a-b));
    }
    return float4(s,slot,total/160+.0006*k);
}
float4 selectFrame(Vertex v):SV_Target {
    uint width,height;
    errors.GetDimensions(width,height);
    float4 best=float4(1,1,0,1);
    [loop] for(uint y=0;y<height;y++) [loop] for(uint x=0;x<width;x++){
        float4 f=errors.Load(int3(x,y,0));
        if(f.w<best.w) best=f;
    }
    return best;
}
// Compare both brightness polarities and chroma. A colored icon can have
// exactly the same luma as the scene behind it.
float peak(float3 x) { return max(max(x.r,x.g),x.b); }
float difference(float3 s, float3 n) {
    float3 delta=s-n;
    return max(abs(lum(delta)),.80*peak(abs(delta)));
}
// A selection bar spans many glyph widths. Require a matching run and
// camera disagreement along it so a displaced camera edge cannot cut it.
float runSupport(float2 q, float2 d, float3 s, float4 ref) {
    float3 shortRun=source(q+d);
    float3 longRun=source(q+2*d);
    float3 n=original(.5+(q+2*d-.5)/ref.xy,ref.z);
    float flat=max(peak(abs(s-shortRun)),peak(abs(s-longRun)));
    return (1-smoothstep(.035,.095,flat))*smoothstep(.12,.25,difference(longRun,n));
}
// Keep actual shared colors in the mask, including pixels between strokes.
// Reject local scene edges displaced by the different arrival times.
float4 extract(Vertex v):SV_Target {
    float4 ref=matchInfo.Load(0);
    if(ref.w>.105) return 0;
    float2 q=v.uv;
    float2 uv=.5+(q-.5)/ref.xy;
    float3 s=source(q);
    if(any(abs(uv-.5)>.5))
        return float4(s,smoothstep(.055,.19,peak(s)));
    float center=difference(s,original(uv,ref.z));
    [branch] if(center<.065) return float4(s,0);
    uint w,h;
    sharedView.GetDimensions(w,h);
    float2 stepUV=1/(float2(w,h)*ref.xy);
    float closest=center;
    // Search only where the two feeds differ. Keep the fast path for
    // matching camera pixels. The offsets are in shared-image pixels.
    [unroll] for(int i=0;i<4;i++){
        float2 p=stepUV*(i==0 ? 2.5 : (i==1 ? 8 : (i==2 ? 14 : 21)));
        closest=min(closest,difference(s,original(uv+float2(p.x,0),ref.z)));
        closest=min(closest,difference(s,original(uv-float2(p.x,0),ref.z)));
        closest=min(closest,difference(s,original(uv+float2(0,p.y),ref.z)));
        closest=min(closest,difference(s,original(uv-float2(0,p.y),ref.z)));
    }
    float hi=peak(s),lo=min(min(s.r,s.g),s.b);
    float ink=max(smoothstep(.17,.39,hi-lo),
                  max(smoothstep(.60,.83,lo),1-smoothstep(.18,.36,hi)));
    float a=smoothstep(lerp(.15,.07,ink),lerp(.27,.16,ink),center)
           *smoothstep(.038,.115,closest);
    [branch] if(a<.98 && lo>.62 && center>.13){
        float2 dx=float2(24.0/w,0);
        a=max(a,max(runSupport(q,dx,s,ref),runSupport(q,-dx,s,ref)));
    }
    // A thin dark glyph enclosed by the light selection can also match a
    // nearby dark camera pixel. Compare across the glyph in the shared view.
    [branch] if(a<.98 && hi<.38 && center>.14){
        float2 dy=float2(0,11.0/h);
        float3 top=source(q-dy), bottom=source(q+dy);
        float bright=min(lum(top),lum(bottom));
        float2 dx=float2(21.0/w,0);
        float3 left=source(q-dx),right=source(q+dx);
        a=max(a,smoothstep(.64,.78,bright)*(1-smoothstep(.07,.17,peak(abs(top-bottom)))));
        a=max(a,smoothstep(.64,.78,min(lum(left),lum(right)))*(1-smoothstep(.07,.17,peak(abs(left-right)))));
    }
    // With weak registration, natural scene colors and displaced edges
    // are ambiguous. Restrict the mask to distinct instrument colors.
    if(ref.w>.03){
        float light=smoothstep(.82,.91,lo);
        float vivid=smoothstep(.44,.58,hi-lo)*smoothstep(.64,.80,hi);
        // Keep dark UI panels and their lettering when the surroundings
        // indicate a broad neutral or colored menu, even at high error.
        float2 p=float2(38.0/w,0);
        float3 left=source(q-p),right=source(q+p);
        float3 backdrop=(left+right)*.5;
        float panel=1-smoothstep(.08,.17,peak(abs(left-right)));
        float dark=1-smoothstep(.17,.23,peak(backdrop));
        float band=smoothstep(.65,.84,peak(backdrop));
        float neutral=1-smoothstep(.08,.14,hi-lo);
        float2 shortStep=float2(12.0/w,0);
        float3 l=source(q-shortStep), r=source(q+shortStep);
        float flat=1-smoothstep(.04,.10,max(peak(abs(l-s)),peak(abs(r-s))));
        float brightRow=flat*neutral*smoothstep(.72,.80,lo);
        a*=max(max(light,vivid),max(brightRow,panel*neutral*max(dark,band)));
    }
    return float4(s,a);
}
// Verify opposing support at several stroke widths. A dark center may
// match the nearby camera background even when it belongs to a menu icon.
float enclosed(float2 q,float2 d,float3 c) {
    float4 a=mask.SampleLevel(bilinear,q-d,0);
    float4 b=mask.SampleLevel(bilinear,q+d,0);
    float same=1-smoothstep(.045,.14,peak(abs(a.rgb-b.rgb)));
    float fill=1-smoothstep(.055,.13,peak(abs(c-a.rgb)));
    float stroke=smoothstep(.26,.52,difference(a.rgb,c));
    float both=min(a.a,b.a);
    // Accept a thin high-contrast mark enclosed by the same bright
    // selection on either side, even if the camera has the same color.
    float bright=smoothstep(.65,.80,min(lum(a.rgb),lum(b.rgb)));
    float dark=smoothstep(.65,.82,lum(c))*(1-smoothstep(.24,.46,max(lum(a.rgb),lum(b.rgb))));
    float supported=max(a.a,b.a);
    return same*max(both*max(fill,stroke),supported*max(stroke*max(bright,dark),fill*bright));
}
// Use the real shared pixel between opposing strokes. This preserves dark
// text within a bright selection and antialiasing without adding a halo.
float4 composite(Vertex v):SV_Target {
    float2 q=v.uv;
    float4 m=mask.SampleLevel(bilinear,q,0);
    uint w,h;
    mask.GetDimensions(w,h);
    float2 d=1.45/float2(w,h);
    float horizontal=min(mask.SampleLevel(bilinear,q+float2(d.x,0),0).a,
                         mask.SampleLevel(bilinear,q-float2(d.x,0),0).a);
    float vertical=min(mask.SampleLevel(bilinear,q+float2(0,d.y),0).a,
                       mask.SampleLevel(bilinear,q-float2(0,d.y),0).a);
    float coverage=max(m.a,max(horizontal,vertical));
    [branch] if(coverage<.98){
        float2 t=1/float2(w,h);
        [unroll] for(int i=0;i<2;i++){
            float r=i==0 ? 4 : 13;
            coverage=max(coverage,enclosed(q,float2(t.x*r,0),m.rgb));
            coverage=max(coverage,enclosed(q,float2(0,t.y*r),m.rgb));
        }
        coverage=max(coverage,enclosed(q,float2(t.x*48,0),m.rgb));
    }
    clip(coverage-.08);
    return float4(m.rgb*coverage,coverage);
}
