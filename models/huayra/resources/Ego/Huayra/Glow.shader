shader_type spatial;
render_mode unshaded, cull_disabled;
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
void fragment(){
    // Geometry visibility and halo falloff come from the stock-facing model.
    vec3 radiance=COLOR.rgb*COLOR.rgb*mix(2.15,1.45,night_mix);
    ALBEDO=display_rgb(OUTPUT_IS_SRGB,radiance);
    ALPHA=COLOR.a;
}
