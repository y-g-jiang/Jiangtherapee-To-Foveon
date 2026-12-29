"""Use the local GRL-S demosaic checkpoint with ADC CFA codes and phase."""
import os,sys,hashlib
from pathlib import Path
from types import SimpleNamespace as NS
from functools import lru_cache
import numpy as np
MODELROOT=Path(os.environ.get('JTF_GRL','E:/Workspaces/S5-four-1227'))
HASH='795b9656e5ed3024b65f77cf2342a606d1dbcd882d1d8eadbc86f53b1a1d0a9d'
@lru_cache(1)
def load():
    base=MODELROOT/'GRL-Image-Restoration-main'
    ckpt=MODELROOT/'dm_grl_small.ckpt'
    if hashlib.sha256(ckpt.read_bytes()).hexdigest()!=HASH:raise ValueError('GRL-S 权重校验失败')
    os.environ.update(TORCH_HOME='E:/Caches/torch',HF_HOME='E:/Caches/huggingface',CUDA_CACHE_PATH='E:/Caches/NVIDIA/ComputeCache',TORCHINDUCTOR_CACHE_DIR='E:/Caches/torch_inductor')
    import torch as t,yaml
    if not t.cuda.is_available():raise RuntimeError('GRL-S 模式需要本机 PyTorch CUDA')
    t.set_num_threads(4)
    t.backends.cudnn.allow_tf32=True
    sys.path.insert(0,str(base))
    from importlib.util import find_spec
    if not find_spec('fairscale'):sys.modules.setdefault('fairscale.nn',NS(checkpoint_wrapper=None))
    if not find_spec('omegaconf'):sys.modules.setdefault('omegaconf',NS(OmegaConf=NS(create=lambda d:NS(**d))))
    from models.networks.grl import GRL
    from utils.utils_mosaic import dm_matlab
    cfg=yaml.safe_load((base/'config/model/grl/grl_small.yaml').read_text())['model'];cfg.pop('_target_')
    cfg.update(upscale=1,img_size=64,upsampler='',stripe_size=[32,32],stripe_groups=[None,None])
    model=GRL(**cfg)
    status=model.load_state_dict({k[6:]:v for k,v in t.load(ckpt,map_location='cpu',weights_only=True).items()},strict=False)
    if status.unexpected_keys or set(status.missing_keys).intersection(dict(model.named_parameters())):raise ValueError('GRL-S 模型与权重不兼容')
    return t,model.cuda().eval(),dm_matlab

def run(a,m,quiet=False,progress=None):
    if not m['cfa'] or a.ndim!=2:raise ValueError('GRL-S 需要拜尔马赛克 RAW')
    t,net,dm=load()
    phase=m['cfa'];ry,rx=divmod(phase.index(0),2)
    neutral=np.array(m['neutral'],np.float32);wb=1/neutral;wb/=wb.max()
    x=np.empty(a.shape,'f4')
    for k,col in enumerate(phase):
        sl=np.s_[k//2::2,k%2::2];bl=m['black'][k];wl=m['white'][k]
        x[sl]=((a[sl].astype('f4')-bl)/(wl-bl)*wb[col]).clip(0,1)**(1/2.2)
    h,w=a.shape;step=512;pad=64
    x=np.pad(x,((pad+ry,pad+(-h-ry)%step),(pad+rx,pad+(-w-rx)%step)),mode='reflect')
    linear=np.empty((h,w,3),'f4')
    with t.inference_mode():
        for y in range(0,h+ry,step):
            for j in range(0,w+rx,step):
                if progress:progress('GRL-S 解拜尔',.15+.75*(y/step*((w+rx+step-1)//step)+j/step)/(((h+ry+step-1)//step)*((w+rx+step-1)//step)))
                b=t.from_numpy(np.ascontiguousarray(x[y:y+640,j:j+640])).cuda()[None,None]
                v=net(dm(t.nn.functional.pixel_unshuffle(b,2)))[0,:,pad:-pad,pad:-pad].permute(1,2,0)
                v=v.clamp(0,1).pow(2.2).cpu().numpy()/wb
                y0=max(0,y-ry);x0=max(0,j-rx)
                y1=min(h,y+step-ry);x1=min(w,j+step-rx)
                linear[y0:y1,x0:x1]=v[y0-y+ry:y1-y+ry,x0-j+rx:x1-j+rx]
            if not quiet:print(f'  GRL-S {min(y+step-ry,h)}/{h}',flush=True)
    if not np.isfinite(linear).all():raise ValueError('GRL-S 非有限数')
    m.update(grl_sha256=HASH,grl_origin=[ry,rx])
    return linear
