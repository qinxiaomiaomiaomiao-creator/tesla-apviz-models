"""Generate studio radiance/irradiance, contact mask and lacquered twill. No network inputs."""
from pathlib import Path
import numpy as np
from PIL import Image
import argparse

def quantize(values):
    return np.rint(255 * np.clip(values, 0, 1)).astype('uint8')

def unit(v):
    return v/np.sqrt((v*v).sum(axis=-1,keepdims=True))
def oct_decode(n):
    a=np.linspace(-1,1,n,dtype='f')
    x,z=np.meshgrid(a,a)
    y=1-abs(x)-abs(z)
    t=np.maximum(-y,0)
    return unit(np.stack([x-np.sign(x)*t,y,z-np.sign(z)*t],-1))
# direction from vehicle, card half sizes in projected space, radiance
cards=[
 ((-3.50,4.67,-1.90),.59,.225,(5.9,5.65,5.4)),
 ((3.55,2.57,1.8),.78,.092,(6.4,7.1,7.9)),
 ((.20,4.82,.02),.53,.137,(6.6,7.0,7.5)),
 ((1.1,1.57,-4.6),.48,.127,(5.8,6.1,6.6)),
 ((-1.2,2.05,4.85),.40,.113,(6.2,5.8,5.6)),
 ((-4.4,.90,0),.62,.052,(4.6,5.5,6.7))]
def studio(d):
    y=d[...,1:2]
    dome=.032+.105*np.clip(y+.39,0,1)+.082*np.exp(-((y-.12)/.22)**2)
    light=dome*np.array([.86,.94,1.11],'f')
    for direction,w,h,tint in cards:
        forward=unit(np.asarray(direction,'f'))
        side=unit(np.cross(forward,[0.,1.,0.])).astype('f')
        vertical=np.cross(side,forward)
        z=d@forward
        edge=np.maximum(abs(d@side)-z*w,abs(d@vertical)-z*h)
        x=np.clip(.5-edge*28,0,1)
        light+=(x*x*(3-2*x))[...,None]*np.asarray(tint,'f')
    return light
def integrate(n,rough,count=128):
    # V=N. Importance sample GGX half-vectors, or cosine sample diffuse.
    a=np.where((abs(n[...,1])>.98)[...,None],[1,0,0],[0,1,0]).astype('f')
    t=unit(np.cross(a,n));b=np.cross(n,t)
    light=np.zeros_like(n); w=0.
    for i in range(count):
        u=(i+.5)/count
        phi=2*np.pi*(int(f'{i:09b}'[::-1],2)/512.)
        z=np.sqrt(1-u) if rough is None else 2*(1-u)/(1+(rough**4-1)*u)-1
        if z<=0:continue
        ray=n*z+(t*np.cos(phi)+b*np.sin(phi))*np.sqrt(1-z*z)
        weight=1. if rough is None else z
        light+=studio(ray.astype('f'))*weight;w+=weight
    return light/w
def surfaces(out):
    y,x=np.mgrid[-1.8:1.8:512j,-3.1:3.1:1024j]
    contact=.70*np.exp(-((x/2.28)**6+(y/.944)**6))+.27*np.exp(-((x/2.41)**6+(y/1.18)**4))
    for hub in [1.345,-1.405]:
        contact+=.91*np.exp(-((x-hub)/.29)**2-((abs(y)-.834)/.18)**2)
    # DXT5's alpha plane has more precision than its colour endpoints.
    rgba = np.zeros((*contact.shape, 4), dtype='uint8')
    rgba[...,3] = quantize(contact*np.clip((3.1-abs(x))*4,0,1)*np.clip((1.8-abs(y))*5,0,1))
    Image.fromarray(rgba).save(out/'Contact.png')
    u,v=np.mgrid[0:128,0:128]/16.
    top=(np.floor(u)-np.floor(v))%4<2
    strand=np.where(top,u,v)
    height=np.sin(np.pi*(strand%1))*(.96+.04*np.sin(strand*8*np.pi))
    du,dv=[(np.roll(height,1,a)-np.roll(height,-1,a))*.64 for a in (0,1)]
    Image.fromarray(quantize(np.stack([.5+du,.5+dv,top.astype(float)],-1))).save(out/'Twill.png')


def render_band(index):
    from PIL import ImageFilter
    rough = [.08, .23, .44, .72, None][index]
    print('Integrating', index, rough, flush=True)
    layer = integrate(oct_decode(512), rough, 256 if rough is None else 128)
    if rough is None:
        # Same angular filter width as the 192px reference.
        layer = np.asarray(Image.fromarray(np.uint8(np.clip(layer*80,0,255))).filter(
            ImageFilter.GaussianBlur(3.8 * 512 / 192))) / 80
    return quantize(np.sqrt(layer/8))


if __name__ == '__main__':
    from concurrent.futures import ProcessPoolExecutor
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    out = parser.parse_args().output
    out.mkdir(exist_ok=True, parents=True)
    surfaces(out)
    with ProcessPoolExecutor(3) as pool:
        for i, pixels in enumerate(pool.map(render_band, range(5))):
            Image.fromarray(pixels).save(out / ('Studio' + (str(i) if i else '') + '.png'))
