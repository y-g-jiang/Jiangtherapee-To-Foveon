"""Compact measured profile and adjustable creative looks. All rendering occurs in color.wgsl."""
import numpy as np,hashlib
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).resolve().parent
FILTERS={0:'关闭',1:'鲜明',2:'柔和人像',3:'暖调',4:'冷调',5:'黑白 · 中性',6:'黑白 · 黄镜',7:'黑白 · 橙镜',8:'黑白 · 红镜',9:'黑白 · 绿镜',10:'黑白 · 蓝镜'}
SPEC={
 'spp_color':(0.,0,1,'匹配适马色彩，原生 DP1M 跳过此映射'),
 'spp_tone':(0.,0,1,'SPP 实测影调，可独立调整'),
 'filter_mode':(0,0,10,'创意滤镜。'+'、'.join(str(i)+' '+v for i,v in FILTERS.items())),
 'filter_mix':(1.,0,1,'滤镜强度'),
 'warmth':(0.,-1,1,'冷暖偏移，正值偏暖'),
 'tint':(0.,-1,1,'色调偏移，正值偏洋红，负值偏绿'),
}
STANDARD={'spp_color':1.,'spp_tone':1.}
def active(o,stage):
    return stage=='final' and o['blend']>0 and bool(o.get('spp_color') or o.get('spp_tone') or
        (o.get('filter_mode') and o.get('filter_mix')) or o.get('warmth') or o.get('tint'))
def identity(m):
    if m['decode']=='camf':return 'native DP1 Merrill'
    model=m.get('model','').upper()
    return '5DII measured pair' if '5D MARK II' in model and '5D MARK III' not in model else 'generic linear RGB approximation'
@lru_cache(maxsize=1)
def base():
    path=ROOT/'dp1m_color.npz'
    a=np.zeros(4160,'f4')
    with np.load(path) as f:
        a[:30]=f['coeff'].ravel();a[30]=f['gain'];a[64:]=f['curve'].astype('f4')/65535.
    if not np.isfinite(a).all() or np.min(np.diff(a[64:]))<0:raise ValueError('色彩标定异常')
    return a,hashlib.sha256(path.read_bytes()).hexdigest()
def encode(m,o):
    values,digest=base();a=values.copy()
    d=identity(m)
    a[31:37]=[o.get(k,SPEC[k][0]) for k in SPEC]
    a[37]=m['decode']=='camf';a[38]=d=='5DII measured pair'
    info={'profile':'DP1 Merrill / SPP 6.10 Zero','camera_mode':d,'profile_sha256':digest,
          'color_shader_sha256':hashlib.sha256((ROOT/'color.wgsl').read_bytes()).hexdigest(),
          'filter':FILTERS[o['filter_mode']],'tone_applied':o['spp_tone']>0}
    return a,info
