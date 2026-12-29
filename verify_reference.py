"""Reproduce the local numerical comparisons against observed F20 stage arrays.
Run with the previous research directory available. No SPP process or SDK required.
"""
from tests import *
from raw_io import sh,tf
import sys
def joint(p):
    # Composite the actual radius 3 / radius 4 decisions from the four inspected tiles.
    data=np.load(p/'noise_1.npz')
    meta=json.loads((p/'noise_1.json').read_text())
    e=Engine();ref=[];calc=[]
    for t in ('17','18','25','26'):
        key='resized_'+t
        d=meta[key]
        v=data[key];h,w=v.shape[:2]
        fullw,fullh,_=d['grid'];l,top=d['keep'][:2]
        a,b,c,f=d['source']
        x1,x2=int(a*fullw/696)-l,int(c*fullw/696)-l
        y1,y2=int(b*fullh/488)-top,int(f*fullh/488)-top
        yy,xx=np.mgrid[y1:y2,x1:x2]
        rad=data['support_'+t][(yy+top+1)//32,(xx+l+1)//32]
        e.allocate(w*h)
        arr=np.zeros((h,w,4),'f4');arr[:,:,:3]=v
        e.device.queue.write_buffer(e.buffers[4],0,arr)
        for r in (3,4):
            sel=(rad==r)
            if not sel.any():continue
            opt=settings('standard',dict(radius=r,adaptive=0.))
            par=parameters(rgbmeta(),opt,'final');par[0]=[w,h,w,h]
            e.run(['smooth_jt'],par)
            res=np.frombuffer(e.device.queue.read_buffer(e.buffers[5]),np.float32).reshape(h,w,4)
            comp=(yy[sel],xx[sel]);ref.append(data['bilateral_'+t][comp])
            calc.append(res[comp][:,:3].copy())
        e.release()
    return diff(np.concatenate(calc),np.concatenate(ref))
def portrait(p):
    # Test final DNG from original X3F, without substituting any observed working values.
    # Map the two sets of linear data with the same measured tone curve only for comparison.
    from PIL import Image,ImageDraw,ImageFont
    proof=np.load(p/'portrait.npz')
    lut=np.load(p.parent/'run/curves.npz')
    post=json.loads((p/'output_math.json').read_text())
    capture=json.loads(Path('examples/DP1M_CAMF.jtf.json').read_text())
    with tf.TiffFile('examples/DP1M_CAMF.dng') as f:
        roi=sh.rawpage(f).asarray()[1178:1294,1074:1194].astype(float)
    bl=np.array(capture['source']['output_black'])
    white=np.array(capture['source']['output_white'])
    signal=(roi-bl)/(white-bl)*4095
    raw_ref=proof['high_neutral'].astype(float)*post['gain']
    direct=diff(signal,raw_ref)
    def render(v):
        indices=np.clip(np.floor(v),0,32767).astype(int)
        return lut['gamma'][lut['tone'][0,indices]].astype(float)/257.
    sample=render(signal)
    checkref=render(raw_ref)
    ref=proof['rgb16'].astype(float)/257.
    assert diff(checkref,ref)['max']<.01
    de=np.abs(ref-sample)
    z=Image.new('RGB',(1540,882),'white');ctx=ImageDraw.Draw(z)
    font=ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc',32)
    small=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',25)
    for x,name,img in [(32,'适马 SPP 6.10  ·  锐度 0',ref),(788,'Jiangtherapee-To-Foveon  ·  标准',sample)]:
        ctx.text((x,25),name,(26,43,57),font=font)
        z.paste(Image.fromarray(np.rint(img).clip(0,255).astype('u1')).resize((720,696),Image.Resampling.NEAREST),(x,90))
    ctx.text((32,815),'DP1 Merrill 同一原片，120 × 116 原像素放大 6 倍。两列用同一条实测色调曲线显示，该曲线未写入 DNG。',(57,72,93),font=small)
    z.save('verification/portrait.png')
    return dict(linear_units=direct,display_mean=float(de.mean()),display_p95=float(np.percentile(de,95)),display_max=float(de.max()),n=int(de.size),xywh=[1074,1178,120,116],method='DNG output; same measured SPP tone LUT applied for testing only, no fitted brightness adjustment')
if __name__=='__main__':
    p=Path(sys.argv[1])
    r={'smoothing_given_measured_grid_and_radius':joint(p),'raw_to_dng_print':portrait(p)}
    print(r)
    Path('verification/reference.json').write_text(json.dumps(r,indent=2))

