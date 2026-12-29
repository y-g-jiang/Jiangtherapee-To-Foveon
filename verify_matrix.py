"""Exercise fallback matrices and nonstandard linear DNGs without camera whitelists."""
import sys,struct,tempfile,json
from pathlib import Path
from types import SimpleNamespace
from fractions import Fraction
import numpy as np
import raw_io as io
import pipeline as pp
import jtf
from raw_io import sh

def tag(x):
    return SimpleNamespace(value=np.array(x).ravel(),dtype=3)

def check_modes():
    C=io.D50_TO_RGB
    C4=np.vstack([C,C[1]])
    tests=[
        ('ColorMatrix1',{50721:tag(C)}),
        ('ColorMatrix2',{50722:tag(C),50965:tag(np.zeros_like(C)),50728:tag([1.,1.,1.])}),
        ('ColorMatrix3',{52531:tag(C),50721:tag(C*0),50729:tag([.3457,.3585])}),
        ('ForwardMatrix1',{50965:tag(C*0),50964:tag(np.linalg.inv(C))}),
        ('ForwardMatrix3',{52532:tag(np.linalg.inv(C)),52531:tag(C)}),
        ('ColorMatrix2',{50722:tag(C4),50728:tag(np.ones(4))}),
        ('ColorMatrix1',{50721:tag(C),50727:tag([1.1,.5,.8]),50723:tag(np.diag([1.,.9,.96])),50728:tag([1.1,.45,.768])}),
    ]
    results=[]
    for expected,t in tests:
        n=4 if 50728 in t and t[50728].value.size==4 else 3
        f,k,u=io.cam_transform(t,n)
        assert k==expected and f.shape==(3,n) and np.allclose(f@u,1),k
        results.append([k,n,float(np.max(abs(f@u-1)))])
    for t in ({},{50721:tag(C*0)}):
        try:io.cam_transform(t)
        except ValueError:pass
        else:raise AssertionError('No valid matrix')
    src=np.full((5,7,3),50,dtype=np.uint16)
    v=io._normalized(src,{50712:tag(np.arange(101)*2),50713:tag([2,2]),50715:tag(range(7)),50716:tag(range(5))},np.repeat([2,4,6,8],3),np.array([200]),C)
    test=np.empty_like(v)
    for y in range(5):
        for x in range(7):
            black=[[2,4],[6,8]][y%2][x%2]+x+y
            test[y,x]=(100-black)/(200-black)
    assert np.allclose(v,test)
    return results

def fixture(dst,n,dtype):
    # Original small linear ramps, with only a color matrix and neutral.
    def U(*v):return (3,len(v),struct.pack('<%dH'%len(v),*v))
    def A(x):
        s=x.encode('ascii')+bytes(1)
        return (2,len(s),s)
    def R(xs,sign=False):
        v=np.asarray(xs).ravel()
        return (10 if sign else 5,len(v),b''.join(struct.pack('<ii',round(float(x)*10000),10000) for x in v))
    u=sh.uint
    w,h=192,128
    C=io.D50_TO_RGB
    if n==4:C=np.vstack([C,C[1]])
    img=np.linspace(0,1,h*w*n,dtype='f4').reshape(h,w,n)
    floating=dtype=='f4'
    img=(img*(1 if floating else 65535)).astype(dtype)
    with dst.open('xb') as fp:
        fp.write(b'II*\0'+bytes(4))
        offset=sh.aligned(fp);fp.write(img.tobytes())
        pix={254:u(0),256:u(w),257:u(h),258:U(*([img.itemsize*8]*n)),259:U(1),262:U(34892),273:u(offset),277:U(n),
             278:u(h),279:u(img.nbytes),284:U(1),339:U(*([3 if floating else 1]*n)),50714:R([0]*n),
             50717:u(*([1 if floating else 65535]*n)),50719:R([0,0]),50720:R([w,h])}
        thumb=sh.aligned(fp);fp.write(bytes(3))
        tags={254:u(1),256:u(1),257:u(1),258:U(8,8,8),259:U(1),262:U(2),273:u(thumb),277:U(3),278:u(1),279:u(3),284:U(1),
            271:A('JTF'),272:A('Matrix test'),50708:A('JTF Linear fixture '+str(n)),50706:(1,4,bytes([1,4,0,0])),
            50707:(1,4,bytes([1,4,0,0])),50721:R(C,True),50778:U(23),50728:R(np.ones(n)),274:U(1),330:u(sh.writeifd(fp,pix))}
        start=sh.writeifd(fp,tags);fp.seek(4);fp.write(struct.pack('<I',start))
    return img

def main():
    report={'matrix_white_errors':check_modes(),'cases':[]}
    jtf.io=io
    arg=SimpleNamespace(decode='adc',preset='dp1m',stage='final',params=pp.settings('dp1m'),quiet=True,rows=640,no_camf_profile=False,
                        jpeg=False,tiff=False,report=False,preview='standard',uncompressed=False)
    engine=pp.Engine(0)
    with io.session(True) as adc:
        for n,dtype in [(3,'u2'),(3,'f4'),(4,'u2')]:
            with tempfile.TemporaryDirectory(dir=jtf.TMPROOT,prefix='jtf-probe-') as root:
                t=Path(root)
                src=t/'source.dng'
                img=fixture(src,n,dtype)
                a,m,_=io._read_adc(adc,src,'adc')
                assert a.shape==(128,192,3)
                if n==4:assert m['converted_rgb'] and np.allclose(a,img.astype('f4')/65535@np.asarray(m['input_matrix']).T,atol=1e-6)
                else:assert np.array_equal(img,a)
                inputs=jtf.prepare(arg,src,adc)
                try:
                    a,m=inputs[:2]
                    base=engine.process(a,m,pp.settings('standard'),'final',640)[0]
                    color=engine.process(a,m,pp.settings('dp1m',dict(spp_tone=0.)),'final',640)[0]
                    both=engine.process(a,m,pp.settings('dp1m'),'final',640)[0]
                    color_count=int(np.count_nonzero(base!=color))
                    tone_count=int(np.count_nonzero(color!=both))
                    assert min(color_count,tone_count)>0
                    meta=jtf.render(arg,src,t/'out.dng',adc,engine,inputs,t)
                    res=meta['result']
                    assert res['shape']==[128,192,3] and res['libraw_equal']
                    case={'original_planes':n,'type':dtype,'planes_after_adc':inputs[1]['input_planes'],'matrix':inputs[1]['calibration'],'verified':res['verified_samples']}
                    case.update(changed_by_color=color_count,changed_by_tone=tone_count)
                    print(case,flush=True)
                    report['cases'].append(case)
                finally:
                    if inputs[2]:inputs[2].unlink(missing_ok=True)
    jtf.local('verification/adc-matrices.json').write_text(json.dumps(report,indent=2),encoding='utf8')
if __name__=='__main__':
    try:main()
    finally:
        if 'frida' in sys.modules:sys.modules['frida'].shutdown()