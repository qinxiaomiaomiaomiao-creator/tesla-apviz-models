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
uniform sampler2D studio;
uniform sampler2D studio1;
uniform sampler2D studio2;
uniform sampler2D studio3;
uniform sampler2D studio4;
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
// GGX distribution times Schlick-Smith visibility. The key has finite angular extent.
float ggx(float nh,float nl,float nv,float rough) {
    float a=rough*rough;
    float d=(1.0-nh*nh)+nh*nh*a*a;
    float k=(rough+1.0)*(rough+1.0)*0.125;
    float vis=0.25/((nv*(1.0-k)+k)*(nl*(1.0-k)+k));
    return nl*a*a*vis/max(0.00001,3.14159*d*d);
}
uniform sampler2D twill;
varying vec3 local_pos;
varying vec3 fiber;
void vertex() {
    local_pos=VERTEX;
    fiber=(WORLD_MATRIX*vec4(1.0,0.0,0.12,0.0)).xyz;
}
void fragment() {
    vec3 n=normalize((CAMERA_MATRIX*vec4(NORMAL,0.0)).xyz);
    vec3 v=normalize((CAMERA_MATRIX*vec4(VIEW,0.0)).xyz);
    if(dot(v,n)<0.0){n=-n;}
    vec3 base=COLOR.rgb*COLOR.rgb;
    float metal=clamp(UV.x,0.0,1.0);
    float rough=clamp(UV.y,0.08,0.72);
    float ao=COLOR.a;
    float paint=1.0-step(0.004,abs(metal-0.592));
    float pearl=(1.0-step(0.012,abs(metal-0.218)))*step(0.53,base.g);
    base*=mix(vec3(1.0),vec3(1.032,1.0,0.965),pearl);
    float coat=max(paint,pearl)*1.0;
    vec3 kdir=normalize(vec3(-0.64,0.83,-0.38));
    vec3 h=normalize(kdir+v);
    float weave=0.0;
    // The packed UV carries material properties. Derive coordinates from the moving object.
    if(abs(metal-0.36)<0.012 && base.b<0.05) {
        vec3 t=normalize(fiber-n*dot(n,fiber)+vec3(0.0001));
        vec3 b=cross(n,t);
        vec3 texel=texture(twill,vec2(local_pos.x+0.21*local_pos.y,local_pos.z+local_pos.y)*5.0).rgb;
        float detail=1.0-smoothstep(2.0,10.0,length(VERTEX));
        vec2 slope=(texel.rg-0.5)*mix(0.009,0.071,detail);
        n=normalize(n+t*slope.x+b*slope.y);
        float ht=dot(h,mix(t,b,texel.b));
        weave=(0.0008+0.006*detail)*pow(max(1.0-ht*ht,0.0),18.0)*max(0.0,dot(n,kdir));
    }
    float nv=clamp(dot(n,v),0.002,1.0);
    float nl=max(0.0,dot(n,kdir));
    vec2 uv=oct_uv(reflect(-v,n));
    vec3 f0=mix(vec3(0.039),base,metal);
    vec3 fr=fresnel(f0,nv);
    float fc=coat*(0.041+0.959*fifth(1.0-nv));
    vec3 diffuse_lux=vec3(0.23+0.74*smoothstep(-0.76,0.92,n.y));
    vec3 env;
    vec3 top;
    vec3 direct=vec3(0.0);
    float band=clamp((rough-0.08)/0.15,0.0,1.0)+clamp((rough-0.23)/0.21,0.0,1.0)+clamp((rough-0.44)/0.28,0.0,1.0);
    diffuse_lux=vec3(0.105)+1.04*radiance(texture(studio4,oct_uv(n),-2.0).rgb);
    vec3 polished=radiance(texture(studio,uv,-2.0).rgb);
    vec3 satin=radiance(texture(studio1,uv,-2.0).rgb);
    top=polished;
    float nh=clamp(dot(n,h),0.0,1.0);
    float vh=clamp(dot(v,h),0.0,1.0);
    direct=0.32*(fresnel(f0,vh)*ggx(nh,nl,nv,max(rough,0.29))*(1.0-fc)+coat*fresnel(vec3(0.041),vh)*ggx(nh,nl,nv,0.225));
    env=mix(polished,satin,min(band,1.0));
    env=mix(env,radiance(texture(studio2,uv,-2.0).rgb),clamp(band-1.0,0.0,1.0));
    env=mix(env,radiance(texture(studio3,uv,-2.0).rgb),max(band-2.0,0.0));
    vec3 diffuse=base*(1.0-metal)*(vec3(1.0)-fr)*(diffuse_lux+0.16*nl)*ao;
    vec3 spec=env*fr*(1.0-rough*0.69);
    float bright=smoothstep(0.025,0.46,base.g);
    float rim=step(0.71,metal)*bright*(1.0-paint);
    float occ=mix(0.055,1.0,ao);
    // Suppress the room floor in deep cavities, retain the reflected strip.
    float cavity=mix(0.32,1.0,smoothstep(0.14,0.86,ao));
    spec*=mix(0.22+0.4*smoothstep(0.35,2.4,env.g),1.0,bright);
    diffuse*=mix(0.52,1.0,bright);
    diffuse+=base*(0.53*rim+pearl*0.028)*ao;
    float skirt=1.0-0.40*(1.0-bright)*(1.0-smoothstep(0.05,0.45,(CAMERA_MATRIX*vec4(VERTEX,1.0)).y));
    vec3 c=(diffuse+occ*spec)*(1.0-fc)+occ*(fc*top+direct+vec3(weave));
    // Ice-blue aluminium. The broad blue reflection and the tighter
    // silver lobe travel together as the view direction changes.
    if(paint>.5) {
        vec3 ray=reflect(-v,n);
        float hgt=(CAMERA_MATRIX*vec4(VERTEX,1.)).y;
        float openSky=smoothstep(.135,.613,hgt);
        float y=ray.y+.041*ray.x-.04*ray.z;
        float light=smoothstep(.144,1.01,n.y);
        float flash=exp(-20.0*(y-.787)*(y-.787));
        float arc=exp(-13.5*(y-.65)*(y-.65));
        float ice=smoothstep(.02,.96,nv);
        vec3 tint=mix(vec3(.00045,.007,.011),vec3(.001,.024,.034),ice);
        vec3 surf=tint+vec3(.007,.085,.168)*light;
        float deep=smoothstep(-.14,.63,n.y);
        float reach=mix(.24,1.,openSky);
        vec3 pastel=vec3(.105,.245,.42)*arc*deep*light+vec3(.033,.073,.110)*light*light;
        float shoulder=light*light;
        float aperture=shoulder*shoulder;
        vec3 silver=vec3(.991,.998,1.);
        vec3 pearlBase=vec3(.045,.115,.185)*arc*light;
        float stripe=smoothstep(.095,.96,y)*smoothstep(.40,.98,n.y);
        vec3 sparkle=silver*(1.95*flash*aperture+.0105*top.g*stripe+.015*env.g*light);
        vec3 film=direct*.12+vec3(.018,.072,.106)*fifth(1.-nv);
        float bounce=exp(-54.*(y+.22)*(y+.22));
        float sand=exp(-26.*(y+.62)*(y+.62));
        vec3 reflected=vec3(.012,.017,.021)*(bounce+.81*sand)*(1.-light);
        // The side recess sees less of the sky and more bounced light.
        // Attenuate the reflection in panel space, including with doors open.
        float recess=(1.-smoothstep(.35,.67,local_pos.y))*smoothstep(.42,.78,abs(local_pos.z));
        vec3 returnLight=vec3(.003,.033,.064)*min(top.g*.29,1.)*(1.-light);
        reach*=mix(1.,.39,recess);
        c=(surf+(pearlBase+pastel)*reach)*ao+occ*(sparkle*reach*mix(1.,.042,recess)+returnLight+film+reflected);
    }
    ALBEDO=display_rgb(OUTPUT_IS_SRGB,c*balance()*cavity*skirt);
}
