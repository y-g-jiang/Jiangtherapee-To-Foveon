"""Three different tests: fitted chart, another printed target on the same two photos, synthetic switches."""
import os,sys,hashlib,json
from pathlib import Path
import numpy as np
from skimage.color import deltaE_ciede2000
from check_color import read,values,XYZ,colorlab,patches,SPP,tf
from fit_merrill import quality
from tests import rgbmeta,Engine,settings
from color_profile import FILTERS
ROOT=Path(__file__).resolve().parent
def ring_points(dp):
    x,y,r,w=(3140,546,198,7) if dp else (3754,658,234,8)
    for frac in (.36,.63,.776):
        for k in range(12):
            angle=np.radians(15+30*k)
            yield x+round(r*frac*np.cos(angle)),y+round(r*frac*np.sin(angle)),w
def sample(im,m=None):
    colors=[];spreads=[]
    for x,y,t in ring_points(m is None):
        block=im[y-t:y+t+1,x-t:x+t+1]
        if m is not None:rgb=np.clip(values(block,m),0,1)
        else:
            v=block.astype(float)/65535
            rgb=np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)
        colors.append(rgb.mean((0,1)))
        spreads.append(float(rgb.std((0,1)).mean()/max(1e-7,rgb.mean())))
    return np.array(colors),spreads
def score(c,x,target):
    y=x@XYZ[1]
    de=deltaE_ciede2000(colorlab(c,y),colorlab(target,y))
    return dict(mean=float(de.mean()),median=float(np.median(de)),maximum=float(de.max()),per_patch=de.tolist())
def test_gpu():
    e=Engine();m=rgbmeta();m['model']='Canon EOS 5D Mark II'
    rng=np.random.default_rng(105)
    a=rng.integers(5000,22000,size=(177,281,3),dtype=np.uint16)
    def run(o,s='final',rows=64):return e.process(a,m,o,s,rows)[0]
    old=run(settings('standard'))
    restored=run(settings('dp1m',dict(spp_color=0.,spp_tone=0.)))
    assert np.array_equal(old,restored)
    assert np.array_equal(run(settings('dp1m'),'sharp'),run(settings(),'sharp'))
    assert np.array_equal(run(settings('dp1m')),run(settings('dp1m'),rows=256))
    applied={}
    for n,name in FILTERS.items():
        q=run(settings('standard',dict(filter_mode=n)))
        applied[n]=hashlib.sha256(q).hexdigest()
        assert np.array_equal(old,run(settings('standard',dict(filter_mode=n,filter_mix=0.))))
    assert len(set(applied.values()))==len(FILTERS)
    return dict(filters_tested=len(FILTERS)-1,zero_equal=True,prior_stage_equal=True,all_filter_hashes=applied,tiling_equal=True)
def run():
    assert ROOT.drive.upper() in ('E:','F:')
    rec=json.loads((ROOT/'verification/color-transfer.json').read_text(encoding='utf8'))
    o=rec['display']['mean_rgb']
    base=np.array(o['final']);spp=np.array(o['spp'])
    raw,st=read('5DII_Merrill');m=st['source'];ox,oy,cw,ch=map(int,m['crop_xywh'])
    x,sd=sample(raw[oy:oy+ch,ox:ox+cw],m);del raw
    changed,st=read('5DII_DP1M_Color')
    processed,sd1=sample(changed[oy:oy+ch,ox:ox+cw],st['source'])
    c=np.clip(values(patches(changed,st['source']),st['source']),0,1).mean(axis=(1,2));del changed
    target,sds=sample(tf.memmap(SPP,mode='r'))
    check=dict(method='Mean linear display RGB in each patch, matched to the pre-profile Canon luminance, CIEDE2000. Same photo pair for all comparisons. No wheel colors used in the calibration.',
         card_18=dict(before=score(base[:18],base[:18],spp[:18]),after=score(c[:18],base[:18],spp[:18]),full_luminance=quality(c,spp)),
         wheel_36=dict(before=score(x,x,target),after=score(processed,x,target),canon=list(ring_points(False)),sigma=list(ring_points(True)),max_relative_spread=max(sd+sd1+sds)),
         actual_linear_colors=dict(before=base.tolist(),after=c.tolist(),target=spp.tolist()),
         wheel_linear_colors=dict(before=x.tolist(),after=processed.tolist(),target=target.tolist()),gpu=test_gpu())
    for k in ['card_18','wheel_36']:
        print(k,[round(check[k][c]['mean'],4) for c in ['before','after']], 'median',[round(check[k][c]['median'],4) for c in ['before','after']])
    print('max relative spread',check['wheel_36']['max_relative_spread'])
    print(check['gpu']['filters_tested'],'filters tested')
    (ROOT/'verification/color-validation.json').write_text(json.dumps(check,indent=2),encoding='utf8')
if __name__=='__main__':run()
