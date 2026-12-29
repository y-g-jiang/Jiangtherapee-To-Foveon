"""Separate chromatic shifts from luminance using the two original 24-patch photographs."""
import sys,os,json,tempfile
from pathlib import Path
import numpy as np
import tifffile as tf
from skimage.color import deltaE_ciede2000
from PIL import ImageCms
import io
import raw_io,pipeline as pp,jtf
ROOT=Path(__file__).resolve().parent
SPP=Path('E:/Workspaces/Sony-PixelShift-20261229/spp/export/SPP610_Zero.tif')
XYZ=np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.1191920,.9503041]])
D65=np.array([.95047,1.,1.08883])
def colorlab(c,y):
    t=c@XYZ.T
    # Scale each compared patch to its own original 5D II average luminance.
    t=t*y[...,None]/t[...,1:2]/D65
    f=np.where(t>(6./29)**3,np.cbrt(t),t/(3*(6./29)**2)+4./29)
    return np.stack([116*f[...,1]-16,500*(f[...,0]-f[...,1]),200*(f[...,1]-f[...,2])],-1)
def centers(m,dp=False):
    x,y,w,h=m['crop_xywh']
    xx,yy=(429.5,100.5) if dp else (432,102)
    return [(round(x+w*(xx+32*i)/1024),round(y+h*(yy+31.65*j)/683)) for j in range(4) for i in range(6)]
def patches(image,m,sigma=False,offset=(0,0)):
    side=28 if sigma else 32
    return np.stack([image[y-offset[1]-side:y-offset[1]+side,x-offset[0]-side:x-offset[0]+side] for x,y in centers(m,sigma)])
def values(v,m):
    v=(v.astype(float)-m['output_black'])/(np.array(m['output_white'])-m['output_black'])
    return v@np.array(m['matrix']).T
def summarize(v):
    return dict(mean=float(np.mean(v)),median=float(np.median(v)),max=float(np.max(v)),max_patch=int(np.argmax(v)+1),
                per_patch=np.round(v,6).tolist())
def read(stem):
    file=ROOT/'examples'/stem
    with tf.TiffFile(file.with_suffix('.dng')) as z:v=raw_io.sh.rawpage(z).asarray(maxworkers=4)
    m=json.loads(file.with_suffix('.jtf.json').read_text(encoding='utf8'))
    return v,m
def run():
    sigma,sm=read('DP1M_CAMF');ms=sm['source']
    sref=values(patches(sigma,ms,True),ms);del sigma
    with tf.TiffFile(SPP) as t:
        page=t.pages[0]
        assert 'sRGB' in ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(page.tags[34675].value)))
        assert 'SIGMA Photo Pro' in page.tags[305].value
        srgb=patches(page.asarray(),ms,True).astype(float)/65535.
    official=np.where(srgb<=.04045,srgb/12.92,((srgb+.055)/1.055)**2.4)
    final,meta=read('5DII_Merrill');mc=meta['source']
    reference=patches(final,mc)
    x,y=int(mc['crop_xywh'][0])+1308,int(mc['crop_xywh'][1])+1414
    roi=(slice(y,y+137),slice(x,x+143))
    after=np.clip(values(final[roi],mc),0,1);del final
    out={'source':meta['input'],'sigma':sm['input'],'official':str(SPP),'preset':'standard / ADC',
        'coordinates_5DII':centers(mc),'coordinates_DP1M':centers(ms,True),
        'method':'24 flat patches, center crop 64x64 (5DII), 56x56 (DP1M). Mean of pixelwise linear RGB then CIE Lab D65. Common luminance for each patch is pre-processing 5DII Y. DE00. DP1M camera photographs are descriptive comparisons, not color standards. No ICC or LUT fitted.',
        'linear':{},'display':{}}
    with raw_io.session(True) as adc:
        a,m,r=raw_io.open_adc(adc,Path(meta['input']),'adc')
        orig=patches(a,m)
        before=np.clip(values(a[roi],m),0,1)
        ty=(before@XYZ.T)[...,1]
        ok=(ty>1.e-5)&((after@XYZ.T)[...,1]>1.e-5)
        de=deltaE_ciede2000(colorlab(before[ok],ty[ok]),colorlab(after[ok],ty[ok]))
        out['engraving']=dict(xywh=[1308,1414,143,137],valid=int(ok.sum()),mean=float(de.mean()),p50=float(np.median(de)),p95=float(np.percentile(de,95)),maximum=float(de.max()))
        print('engraving',out['engraving'])
        x0,y0=2144,448
        block=a[y0:1184,x0:3424].copy()
        del a
    engine=pp.Engine()
    result={'original':values(orig,m)}
    for k in pp.STAGES:
        arr,rec=engine.process(block,m,meta['config']['settings'],k,640)
        crop=patches(arr,m,offset=(x0,y0))
        result[k]=values(crop,m)
        if k=='decoded':out['roundtrip_max_code']=int(abs(crop.astype(int)-orig).max())
        if k=='final':
            assert np.array_equal(crop,reference)
            out['verified_final_samples']=crop.size
    result.update(dp1_camera=sref,spp=official)
    for group in ['linear','display']:
        v={k:(np.clip(img,0,1) if group=='display' else img).mean(axis=(1,2)) for k,img in result.items()}
        y=(v['original']@XYZ.T)[:,1]
        lab={k:colorlab(x,y) for k,x in v.items()}
        o=out[group]
        o['vs_raw_24']={k:summarize(deltaE_ciede2000(lab['original'],lab[k])) for k in pp.STAGES}
        o['stepwise']={k:summarize(deltaE_ciede2000(lab[j],lab[k])) for j,k in zip(['original']+pp.STAGES,pp.STAGES)}
        for ref in ['dp1_camera','spp']:
            o[ref]={k:summarize(deltaE_ciede2000(lab[ref],lab[k])[:18]) for k in ['original','final']}
        o['vs_raw_18']=summarize(deltaE_ciede2000(lab['original'],lab['final'])[:18])
        o['mean_rgb']={k:np.round(x,7).tolist() for k,x in v.items() if k in ['original','final','dp1_camera','spp']}
        print(group,{k:round(s['mean'],5) for k,s in o['vs_raw_24'].items()})
        print('DE00 18',o['vs_raw_18'])
        print('Distance to Sigma CAMF or SPP, colored patches',[(ref,k,round(o[ref][k]['mean'],5)) for ref in ['dp1_camera','spp'] for k in ['original','final']])
    print('max decoded code delta',out['roundtrip_max_code'])
    jtf.local(ROOT/'verification/color-transfer.json').write_text(json.dumps(out,indent=2),encoding='utf8')
if __name__=='__main__':
    os.environ['TEMP']=os.environ['TMP']=str(jtf.TMPROOT)
    try:run()
    finally:
        if 'frida' in sys.modules:sys.modules['frida'].shutdown()
