"""FP32 tiled WebGPU engine. Only one upload and one packed readback per band."""
from pathlib import Path
import time,math
import numpy as np
import wgpu
import color_profile as color

STAGES=['decoded','despeckle','smooth','restore','contrast','sharp','final']
MERRILL=[.6192345237723199,.49887952164387356,-.11811588188778355,
 .3105404533465956,.65144480876656,.038019939674494366,.16823830437578471,.5368006387758771,.2949666806632552]
# Default, allowed interval, command help. Numeric arrays are comma-separated on the CLI.
SPEC={
 'exposure':(0.,-6,6,'线性曝光补偿，EV'),
 'layer_scale':(5807.4043585,128,30000,'虚拟层白点标尺，影响噪声与高光'),
 'layer_matrix':(MERRILL,-10,10,'线性 RGB 到虚拟三层的 3×3 矩阵，按行排列'),
 'despeckle':(1.,0,1,'孤立异常值校正混合量'),
 'outlier':(4.,.1,30,'孤立值阈值，按噪声标准差计'),
 'noise_a':([186.74767516,50.1874272,2.79395938],0,20000,'三层噪声方差常数项'),
 'noise_b':([.27023077,.14127697,.16026116],0,20,'三层噪声方差一次项'),
 'noise_c':([3.647e-5,6.276e-5,5.662e-5],0,.2,'三层噪声方差二次项'),
 'denoise':(1.,0,8,'联合降噪尺度，0 跳过'),
 'radius':(4,0,8,'联合滤波半径，超过 3 隔点取样'),
 'adaptive':(130.,0,30000,'强边缘使用半径 3 的梯度阈值，0 关闭'),
 'spatial':(0.,0,3,'额外的邻域距离衰减系数'),
 'chroma':(1.,0,1,'平滑三层底色的混合量'),
 'grid':(.875,.5,1,'底色网格倍率，支持 0.5、0.75、0.875、1'),
 'luma':([.0664808303,.1495332271,.2627066076],0,2,'明暗分支三层权重'),
 'epsilon':(5.,.01,1000,'暗部明暗比保护常数'),
 'edge':(18.,.1,5000,'方向滤波边缘容差'),
 'luma_filter':(.65,0,1,'明暗方向滤波混合量'),
 'ratio_mix':(.19459824264,0,1,'明暗比中滤波分支所占比例'),
 'contrast':(8/3,0,6,'明暗增益 k，1 恢复，2.667 增强'),
 'sharpness':(0.,-2,2,'末级锐度，-2 关闭，0 标准，+2 强'),
 'detail_gain':(.992797658,0,2,'末级细节来源的滤波明暗增益'),
 'threshold':(0.,0,2000,'末级细节扣除阈值'),
 'relative_limit':(.35,0,1,'细节相对增减上限'),
 'absolute_limit':(1000.,0,30000,'细节绝对增减上限'),
 'highlight':(1.,0,1,'高光去色混合量'),
 'highlight_start':(2500.,0,60000,'高光去色起点'),
 'highlight_width':(950.,1,60000,'高光去色过渡宽度'),
 'saturation':(1.,0,2.5,'线性饱和度'),
 'rgb_gain':([1.,1.,1.],.1,4,'末级线性 RGB 增益'),
 'direction':(.7,0,1,'自带 5×5 解拜尔的绿色方向性'),
 'blend':(1.,0,1,'处理结果和原始线性解码的混合量'),
}
PRESETS={'standard':{},'restore':{'contrast':1.},'quiet':{'contrast':1.3,'sharpness':-1.2,'denoise':1.5,'threshold':5.,'edge':26.},
         'detail':{'contrast':2.,'sharpness':.4,'grid':1.,'relative_limit':.24,'denoise':.75,'highlight':.5},
         'clean':{'contrast':1.,'sharpness':-2.,'highlight':0.,'grid':1.},
         'neutral':{'blend':0.}}
SPEC.update(color.SPEC)
PRESETS['dp1m']=color.STANDARD.copy()
def settings(preset='standard',patch=None):
    vals={k:v[0] for k,v in SPEC.items()}
    vals.update(PRESETS[preset]);vals.update(patch or {})
    for key,v in vals.items():
        if key not in SPEC:raise ValueError('参数不存在 '+key)
        d,lo,hi,_=SPEC[key]
        nums=v if isinstance(v,list) else [v]
        if isinstance(v,list)!=isinstance(d,list) or len(nums)!=(len(d) if isinstance(d,list) else 1):
            raise ValueError('参数长度错误 '+key)
        if any(type(x) not in (float,int) or not (lo<=x<=hi) for x in nums):
            raise ValueError(f'{key} 超出范围 [{lo}, {hi}]')
        if type(d)==int and type(v)!=int:raise ValueError(key+' 需要整数')
    if vals['grid'] not in (.5,.75,.875,1.):raise ValueError('grid 可用值 0.5、0.75、0.875、1')
    if sum(vals['luma'])<1e-5:raise ValueError('明暗权重不能全为 0')
    if np.linalg.cond(np.reshape(vals['layer_matrix'],(3,3)))>100:raise ValueError('三层矩阵接近奇异')
    return vals

def parameters(m,o,stage):
    cam=np.array(m['matrix']);lx=np.array(o['layer_matrix']).reshape(3,3)
    xs=m['decode']=='camf'
    cc=np.array(m['camf']['color_matrix']) if xs else np.linalg.inv(lx)
    scale=4095. if xs else o['layer_scale']
    z=np.zeros((32,4),'f4')
    z[1]=[2 if xs else 3 if m['decode']=='grl-s' or m.get('float_camera') else 1 if m['cfa'] else 0,scale,2**o['exposure'],o['grid']]
    for i,a in [(2,m['black']),(3,m['white']),(4,m['cfa'] or [0]*4),
            (14,o['noise_a']),(15,o['noise_b']),(16,o['noise_c']),(17,o['luma']),
            (23,m['output_white']),(29,o['rgb_gain']),(30,m['output_black'])]:
        z[i,:len(a)]=a
    for i,v in [(5,lx@cam),(8,cc),(11,np.linalg.inv(cam)),(26,np.linalg.inv(cc))]:z[i:i+3,:3]=v
    if xs:z[29,:3]*=np.array(m['camf'].get('final_gain',[1.,1.,1.]))
    z[17,3]=o['epsilon']
    z[18]=[o[k] for k in ['despeckle','outlier','denoise','radius']]
    z[19]=[o[k] for k in ['edge','luma_filter','ratio_mix','contrast']]
    sharp=o['sharpness']
    z[20]=[STAGES.index(stage),1+sharp*(.5 if sharp<=0 else 1),o['blend'],o['detail_gain']]
    z[21,:3]=[o[k] for k in ['threshold','relative_limit','absolute_limit']]
    z[22]=[o[k] for k in ['highlight_start','highlight_width','highlight','saturation']]
    z[24,0]=o['direction']
    z[25,:3]=[o[k] for k in ['adaptive','spatial','chroma']]
    return z

def adapters():
    return sorted(wgpu.gpu.enumerate_adapters_sync(),key=lambda a:
       ({'DiscreteGPU':0,'IntegratedGPU':1,'VirtualGPU':2,'CPU':4}.get(a.info['adapter_type'],3),
        {'Vulkan':0,'D3D12':1,'Metal':1}.get(a.info['backend_type'],2)))
def identity(a):
    i=a.info
    return f"{i['device']} / {i['backend_type']} / {i['adapter_type']}"
class Engine:
    def __init__(self,index=0,display_code=''):
        start=time.perf_counter()
        items=adapters()
        if not 0<=index<len(items): raise ValueError('GPU 编号不存在')
        a=items[index]; self.name=identity(a)
        d=a.request_device_sync()
        self.device=d
        self.display_enabled=bool(display_code)
        self.module=d.create_shader_module(code=Path(__file__).with_name('merrill.wgsl').read_text(encoding='utf8')+'\n'+Path(__file__).with_name('color.wgsl').read_text(encoding='utf8')+'\n'+display_code)
        entries=[dict(binding=i,visibility=wgpu.ShaderStage.COMPUTE,buffer={'type':s})
                 for i,s in enumerate(['uniform','read-only-storage']+['storage']*6+['read-only-storage'])]
        self.bgl=d.create_bind_group_layout(entries=entries)
        self.layout=d.create_pipeline_layout(bind_group_layouts=[self.bgl])
        self.pipelines={}
        self.buffers=[]
        self.compile_seconds=time.perf_counter()-start
    def allocate(self,pixels):
        self.release()
        usage=wgpu.BufferUsage
        self.mem=512
        for i,stride in enumerate([0,12,16,16,16,16,16,8]):
            length=512 if i==0 else pixels*stride
            typ=usage.UNIFORM if not i else usage.STORAGE
            b=self.device.create_buffer(size=length,usage=typ|usage.COPY_DST|usage.COPY_SRC)
            self.buffers.append(b)
            if i:self.mem+=length
        profile_buf=self.device.create_buffer(size=4160*4,usage=usage.STORAGE|usage.COPY_DST)
        self.buffers.append(profile_buf);self.mem+=profile_buf.size
        self.group=self.device.create_bind_group(layout=self.bgl,entries=[
            {'binding':i,'resource':{'buffer':b}} for i,b in enumerate(self.buffers)])
    def release(self):
        self.group=None
        for b in self.buffers:b.destroy()
        self.buffers=[]
    def run(self,passes,params):
        d=self.device; d.queue.write_buffer(self.buffers[0],0,params)
        cmd=d.create_command_encoder()
        for k in passes:
            if k not in self.pipelines:
                self.pipelines[k]=d.create_compute_pipeline(layout=self.layout,compute={'module':self.module,'entry_point':k})
            w,h=map(int,params[0,2:] if k in ('reduce','smooth_jt') else params[0,:2])
            p=cmd.begin_compute_pass(label=k);p.set_pipeline(self.pipelines[k]);p.set_bind_group(0,self.group)
            p.dispatch_workgroups((w+15)//16,(h+15)//16);p.end()
        d.queue.submit([cmd.finish()])
    def process(self,src,m,o,stage,rows,progress=None,display=False):
        start=time.perf_counter();d=self.device;p=parameters(m,o,stage)
        h,w=src.shape[:2];s=o['grid']
        # Align the halo to an integer number of reduced-grid and Bayer cycles.
        pad=8*math.ceil((5+(o['radius']+2)/s)/8)
        if min(h,w)<8:raise ValueError('输入尺寸太小')
        maxrows=min(d.limits['max-storage-buffer-binding-size'],d.limits['max-buffer-size'])//(16*w)
        rows=min(rows,(maxrows-2*pad)//8*8)
        if rows<8 or rows%8:raise ValueError('分带行数须为 8 的正整数倍，且可装入显存')
        graded=color.active(o,stage)
        if display and not self.display_enabled:raise RuntimeError('缺少预览着色器')
        if display or graded:
            # Pack three camera-to-display rows into unused uniform components.
            a0,a1,a2=m['matrix']
            p[31,:3]=a0;p[14:17,3]=a1;p[[21,23,25],3]=a2
            if display and (stage in ('decoded','despeckle') or o['blend']==0):p[18,2]=0
        out=np.empty((h,w,3),np.uint8 if display else np.uint16)
        self.allocate(w*min(h,rows+2*pad))
        passes=['unpack','despck']
        if p[18,2]>0 and o['radius']>0:passes+=['reduce','smooth_jt']
        passes+=['restore','finish']
        extra={}
        if graded:
            profile,extra=color.encode(m,o)
            d.queue.write_buffer(self.buffers[8],0,profile)
            passes.append('grade_merrill')
        if display:passes.append('desktop_display')
        bands=0
        try:
            for y in range(0,h,rows):
                a=max(0,y-pad);b=min(y+rows+pad,h);n=b-a
                p[0]=[w,n,math.ceil(w*s),math.ceil(n*s)]
                buf=np.ascontiguousarray(src[a:b]).view('u1').reshape(-1)
                if buf.nbytes%4:buf=np.pad(buf,(0,4-buf.nbytes%4))
                d.queue.write_buffer(self.buffers[1],0,buf)
                self.run(passes,p)
                ny=min(h-y,rows)
                raw=d.queue.read_buffer(self.buffers[7],(y-a)*w*8,ny*w*8)
                if display:out[y:y+ny]=np.frombuffer(raw,'u1').reshape(ny,w,8)[:,:,:3]
                else:out[y:y+ny]=np.frombuffer(raw,'<u2').reshape(ny,w,4)[:,:,:3]
                bands+=1
                if progress:progress(y+ny,h)
        finally:self.release()
        sec=time.perf_counter()-start
        return out,dict(device=self.name,wgpu=wgpu.__version__,seconds=sec,mp_s=h*w/(1e6*sec),bands=bands,rows=rows,halo=pad,allocation_bytes=self.mem,
             dispatches=bands*len(passes),passes=passes,init_seconds=self.compile_seconds,color=extra,
             scale=float(p[1,1]),sharp_gain=float(p[20,1]))

