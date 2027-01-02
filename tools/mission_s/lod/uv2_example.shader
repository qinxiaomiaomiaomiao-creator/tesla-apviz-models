shader_type spatial;
render_mode unshaded, cull_disabled;
// Linear RGBA8 data. Clamp, bilinear, no mipmaps. UV2 must use 32-bit floats.
// UV.x remains the exact material category for paint, carbon or trim.
uniform sampler2D ao_metal_rough;
// To test independently ray-traced AO use 1.01 instead of the transfer threshold.
uniform float max_ao_delta = 0.02;
uniform bool show_fields = false;
uniform bool probe_clip_space = false;
void vertex() {
    if (probe_clip_space) {
        POSITION = vec4(VERTEX,1.0);
    } else {
        POSITION = PROJECTION_MATRIX * MODELVIEW_MATRIX * vec4(VERTEX,1.0);
    }
}
void fragment() {
    vec4 field = texture(ao_metal_rough, UV2);
    vec3 original = vec3(UV, COLOR.a);
    vec3 delta = abs(field.rga - original);
    bool valid = field.b > 0.92 && delta.r < 0.004 && delta.g < 0.004 && delta.b < max_ao_delta;
    vec3 material_fields = valid ? field.rga : original;
    if (show_fields) {
        ALBEDO = material_fields;
    } else {
        ALBEDO = COLOR.rgb * COLOR.rgb * material_fields.b;
        METALLIC = material_fields.r;
        ROUGHNESS = material_fields.g;
    }
}
