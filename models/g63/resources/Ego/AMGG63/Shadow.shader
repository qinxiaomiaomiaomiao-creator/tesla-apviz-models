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
uniform sampler2D contact;
varying vec2 footprint;
void vertex(){footprint=VERTEX.xz/vec2(6.2,3.6)+vec2(0.5);}
void fragment(){
    ALBEDO=vec3(0.0);
    ALPHA=texture(contact,footprint).a*mix(0.94,0.76,night_mix);
}
