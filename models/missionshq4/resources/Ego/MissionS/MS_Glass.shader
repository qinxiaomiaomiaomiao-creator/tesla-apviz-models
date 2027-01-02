shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never;
uniform float night_mix : hint_range(0.0, 1.0) = 0.0;
vec3 balance() {
    return mix(vec3(1.0,1.0,1.0), vec3(0.38,0.45,0.56), smoothstep(0.0,1.0,night_mix));
}
vec3 display_rgb(bool srgb, vec3 c) {
    // Luminance-preserving shoulder, included here because GLES2 has no HDR post pass.
    float p = max(max(c.r,c.g),c.b);
    float knee = max(p-0.56,0.0);
    c *= (min(0.56,p)+0.44*knee/(0.44+knee))/max(0.0001,p);
    return srgb ? sqrt(max(c,vec3(0.0))) : c;
}
uniform sampler2D studio;
uniform sampler2D studio1;
vec2 oct_uv(vec3 v) {
    vec2 p = v.xz / (abs(v.x)+abs(v.y)+abs(v.z));
    if (v.y<0.0) {
        p=(vec2(1.0)-abs(p.yx))*(step(vec2(0.0),p)*2.0-1.0);
    }
    return p*(255.5/512.0)+vec2(0.5);
}
// Independent mip chains prevent filtering across roughness bands.
vec3 radiance(vec3 value) { return 8.0 * value * value; }
float fifth(float x) {float x2=x*x;return x2*x2*x;}
vec3 fresnel(vec3 f0,float c) {return f0+(vec3(1.0)-f0)*fifth(1.0-clamp(c,0.0,1.0));}
void fragment(){
    vec3 n=normalize(NORMAL);
    float nv=clamp(abs(dot(n,VIEW)),0.0,1.0);
    vec3 r=(CAMERA_MATRIX*vec4(reflect(-VIEW,n),0.0)).xyz;
    vec2 uv=oct_uv(r);
    vec3 env=radiance(texture(studio,uv,-2.0).rgb);
    env=mix(env,radiance(texture(studio1,uv,-2.0).rgb),clamp((UV.y-0.08)/0.15,0.0,1.0));
    float f=0.043+0.957*fifth(1.0-nv);
    // Beer-like absorption through a finite sheet. Straight alpha, no screen copy.
    float trans=pow(max(1.0-UV.x,0.01),1.46+0.73*(1.0-nv))*(1.0-f);
    float opacity=(1.0-trans)*mix(.51,.64,smoothstep(.62,.86,UV.x));
    vec3 film=vec3(0.005,0.015,0.033)*opacity;
    vec3 reflection=env*f*(0.44+0.56*COLOR.a)*mix(0.24,0.51,smoothstep(0.34,1.46,env.g));
    ALBEDO=display_rgb(OUTPUT_IS_SRGB,(film+reflection)*balance()/max(opacity,0.08));
    ALPHA=opacity;
}
