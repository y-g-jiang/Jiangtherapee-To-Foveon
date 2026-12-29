"""Re-open the four deliverables. Check raw sample digests and the displayed 07 panels."""
from pathlib import Path
import json
import hashlib
import numpy as np
from PIL import Image
from raw_io import tf, sh, rawpy
ROOT=Path(__file__).resolve().parent
def verify():
    panels={
      '5DII_Merrill':('5DII-steps-01.png',1308,1414,143,137,4),
      'DP1M_CAMF':('DP1M-steps-01.png',1074,1178,120,116,5)}
    report={}
    for name in ('5DII_Merrill','5DII_GPU_restore','5DII_GRLS','DP1M_CAMF'):
        p=ROOT/'examples'/(name+'.dng')
        meta=json.loads(p.with_suffix('.jtf.json').read_text(encoding='utf8'))
        m=meta['source']; result=meta['result']
        assert Path(meta['output'])==p
        assert hashlib.sha256((ROOT/'merrill.wgsl').read_bytes()).hexdigest()==meta['shader_sha256']
        with tf.TiffFile(p) as f:
            page=sh.rawpage(f)
            arr=page.asarray(maxworkers=4)
            assert list(arr.shape)==result['shape'] and arr.dtype==np.uint16 and int(page.photometric)==34892
            assert hashlib.sha256(arr).hexdigest()==result['pixel_sha256']
            assert tuple(sh.crop(page)[1])+tuple(sh.crop(page)[2])==tuple(m['crop_xywh'])
        with rawpy.imread(str(p)) as f:
            assert np.array_equal(f.raw_image[:,:,:3],arr)
        out={'samples':arr.size,'raw_hash_matches':True,'libraw_equal':True}
        if name in panels:
            png,x,y,w,h,k=panels[name]
            x+=int(m['crop_xywh'][0]);y+=int(m['crop_xywh'][1])
            b=np.array(m['output_black'],'f4');a=np.array(m['output_white'],'f4')
            v=(arr[y:y+h,x:x+w].astype('f4')-b)/(a-b)
            v=np.clip(v@np.array(m['matrix'],'f4').T,0,1)
            ref=np.rint(255*np.where(v<=.0031308,12.92*v,1.055*v**(1/2.4)-.055)).astype('u1')
            with Image.open(ROOT/'verification'/png) as image:
                col=max(288,w*k)
                x0=24+2*(24+col)+(col-w*k)//2
                y0=105+h*k+72+43
                panel=np.asarray(image)[y0:y0+h*k:k,x0:x0+w*k:k]
                err=abs(ref.astype(int)-panel)
                out['panel_07']={'max_code_difference':int(err.max()),'different_channels':int((err>0).sum()),'samples':ref.size}
                assert err.max()==0,out['panel_07']
        report[name]=out
        del arr
    return report
if __name__=='__main__':
    result=verify()
    print(json.dumps(result,indent=2))
    if ROOT.drive.upper() in ('E:','F:'):
        (ROOT/'verification'/'examples.json').write_text(json.dumps(result,indent=2),encoding='utf8')

