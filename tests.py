"""Checks do not require original photos or SPP. Optional measured-stage replay uses local records."""
from pathlib import Path
from pipeline import *
import json
def rgbmeta():
    return dict(decode='adc',matrix=[[5.165329,-1.319726,.349176],[-.09506,1.36545,-.45369],[.08878,-.37866,1.8612]],
      black=[4298.]*3,white=[65535.]*3,output_white=[65535.]*3,output_black=[4298.]*3,cfa=None)
def diff(a,b):
    d=abs(a.astype(float)-b)
    return dict(count=int(d.size),max=float(d.max()),mean=float(d.mean()),over_1=int(np.sum(d>1)))
def test_gpu(gpu=0):
    rng=np.random.default_rng(71);e=Engine(gpu);m=rgbmeta()
    res={'adapter':e.name}
    def run(a,ret='final',o=None,rows=64):
        return e.process(a,m,o or settings(),ret,rows)[0]
    a=rng.integers(0,65536,(251,355,3),'u2')
    identity=diff(run(a,o=settings('neutral')),a)
    assert identity['max']==0,identity
    res['bypass']=identity
    res['tiling']={}
    for grid in (.5,.75,.875,1.):
        opt=settings('standard',dict(grid=grid,radius=8 if grid==.5 else 4))
        delta=diff(run(a,o=opt),run(a,o=opt,rows=512))
        assert delta['max']==0,delta
        res['tiling'][grid]=delta
    v=run(a,'contrast');q=run(a,'sharp',settings('standard',dict(sharpness=-2.)))
    assert np.array_equal(q,v)
    res['sharp_minus2_equal']=True
    for s in ['decoded','despeckle','smooth','restore','contrast','sharp','final']:
        assert run(a,s).shape==a.shape
    flat=np.broadcast_to(np.array([9000,15800,12700],np.uint16),a.shape).copy()
    z=run(flat)
    dr=diff(z,flat)
    assert dr['max']<=1,dr
    res['flat']=dr
    m.update(black=[0.]*4,white=[65535.]*4,output_black=[0.]*3,matrix=np.eye(3),decode='wgpu')
    for cfa in [[0,1,1,2],[1,0,2,1],[1,2,0,1],[2,1,1,0]]:
        m['cfa']=cfa
        c=np.empty(a.shape[:2],np.uint16)
        for k,ch in enumerate(cfa):c[k//2::2,k%2::2]=flat[k//2::2,k%2::2,ch]
        dr=diff(run(c,'decoded'),flat)
        assert dr['max']==0,dr
    res['bayer_phases']=4
    return res
def replay(p,gpu=0):
    e=Engine(gpu);report={}
    for key,source in [('5DII',['5D2_native_stages']),('DP1M',['portrait','portrait_filter'])]:
        d={}
        for f in source:d.update(dict(np.load(p/(f+'.npz'))))
        h,w=d['tile_in'].shape[:2]
        params=parameters(rgbmeta(),settings(),'final')
        params[0]=[w,h,w,h]
        e.allocate(w*h)
        def put(slot,image,a):
            x=np.empty((h,w,4),'f4');x[:,:,:3]=image;x[:,:,3]=a
            e.device.queue.write_buffer(e.buffers[slot],0,x)
        def read(name):
            e.run([name],params)
            return np.frombuffer(e.device.queue.read_buffer(e.buffers[6]),'f4').reshape(h,w,4).copy()
        put(2,d['tile_in'],d['lum_filtered']);put(3,d['smoothed'],0);put(4,d['tile_rgb'],0)
        ratio=read('test_ratio')
        put(2,d['base'],d['encoded']);sharp=read('test_sharp')
        report[key]={'gain':diff(ratio[:,:,3],d['mask']),'tile_base':diff(ratio[:,:,:3],d['tile_base']),'sharp':diff(sharp[:,:,:3],d['sharp'])}
        e.release()
        print(key,report[key])
        assert report[key]['gain']['max']<1e-5
        assert report[key]['tile_base']['max']<.02
        assert report[key]['sharp']['max']<.005
    return report
if __name__=='__main__':
    import sys
    out={'synthetic':test_gpu()}
    if len(sys.argv)>1:out['recorded_inputs']=replay(Path(sys.argv[1]))
    Path('verification/gpu.json').write_text(json.dumps(out,indent=2),encoding='utf8')
    print(out['synthetic'])

