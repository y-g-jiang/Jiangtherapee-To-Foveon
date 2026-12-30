"""One serialized RAW session. Only finished native renderings are sent to Qt."""
import sys,os,time,json,tempfile,shutil
from pathlib import Path
from threading import Event, Condition
from types import SimpleNamespace
from collections import OrderedDict
import numpy as np
from PySide6.QtCore import QThread,Signal
from PySide6.QtGui import QImage
import pipeline as pp
import jtf

ROOT=Path(__file__).resolve().parent
STAGES=pp.STAGES
STAGE_LABELS=['线性解码','去斑','平滑底色','补回明暗','局部反差','限幅锐化','最终输出']
PRESETS={'dp1m':'适马 DP1 Merrill','standard':'保留原色','restore':'恢复明暗','quiet':'柔和','detail':'细节增强','clean':'纯净降噪','neutral':'原始解码'}
DECODERS={'adc':'ADC  完整线性解码','wgpu':'wgpu  解拜尔','grl-s':'GRL-S  神经网络'}
TYPES=set('.3fr .arq .arw .bay .cap .cr2 .cr3 .crw .dcr .dcs .dng .drf .eip .erf .fff .gpr .iiq .k25 .kdc .mdc .mef .mos .mrw .nef .nrw .orf .ori .pef .ptx .pxn .r3d .raf .raw .rw2 .rwl .rwz .sr2 .srf .srw .x3f'.split())
def cfg(preset='dp1m',stage='final',decoder='grl-s',params=None,skip=False):
    if preset not in PRESETS or stage not in STAGES or decoder not in DECODERS:raise ValueError('未知的预设、处理节点或解码方式')
    if type(skip)!=bool or (params is not None and not isinstance(params,dict)):raise ValueError('参数格式错误')
    return dict(preset=preset,stage=stage,decode=decoder,settings=pp.settings(preset,params),no_camf_profile=skip)
def load_cfg(path):
    if path.stat().st_size>1024**2:raise ValueError('参数文件过大')
    d=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(d,dict):raise ValueError('参数文件应是 JSON 对象')
    d=d.get('config',d)
    if isinstance(d,dict) and set(d)<=set(pp.SPEC):d={'settings':d}
    if not isinstance(d,dict) or set(d)-{'preset','stage','settings','decode','no_camf_profile'}:raise ValueError('参数文件中含有未知选项')
    return cfg(d.get('preset','dp1m'),d.get('stage','final'),d.get('decode','grl-s'),d.get('settings'),d.get('no_camf_profile',False))
def args(c,**kw):
    return SimpleNamespace(params=c['settings'],preset=c['preset'],stage=c['stage'],decode=c['decode'],
        no_camf_profile=c['no_camf_profile'],rows=640,quiet=True,**kw)
def fingerprint(c):
    return json.dumps(c['settings'],sort_keys=True,separators=(',',':'))
def orient(a,o):
    if o==2:return a[:,::-1]
    if o==3:return a[::-1,::-1]
    if o==4:return a[::-1]
    if o==5:return a.transpose(1,0,2)
    if o==6:return np.rot90(a,-1)
    if o==7:return a.transpose(1,0,2)[::-1,::-1]
    if o==8:return np.rot90(a)
    return a
def raw_center(x,y,m):
    ox,oy,w,h=map(round,m['crop_xywh'])
    o=m['orientation']
    if o in (5,6,7,8):x,y=y,x
    if o in (2,3,7,8):x=w-x
    if o in (3,4,6,7):y=h-y
    return round(ox+x),round(oy+y)
def as_image(a):
    a=np.ascontiguousarray(a,dtype=np.uint8)
    h,w=a.shape[:2]
    return QImage(a.data,w,h,a.strides[0],QImage.Format_RGB888).copy()
def rgb(raw,m):
    """The CLI's sRGB view, native samples throughout; no display curve is baked into DNG."""
    h,w,_=raw.shape
    black=np.array(m['output_black'],'f4')
    ran=np.array(m['output_white'],'f4')-black
    matrix=np.array(m['matrix'],'f4').T
    view=np.empty((h,w,3),'u1')
    # Round at exact 8-bit sRGB thresholds without holding a floating-point full frame.
    for y in range(0,h,144):
        v=(raw[y:y+144].astype('f4')-black)/ran
        a=np.clip(v@matrix,0,1)
        v=np.where(a<=.0031308,12.92*a,1.055*a**(1/2.4)-.055)
        view[y:y+144]=np.rint(255*v).astype('u1')
    return orient(view,m['orientation'])
def histogram(arr):
    step=max(1,round((arr.shape[0]*arr.shape[1]/550000)**.5))
    return np.stack([np.bincount(arr[::step,::step,k].ravel(),minlength=256) for k in range(3)])
class Stale(Exception):pass

class Worker(QThread):
    event=Signal(object)
    def __init__(self):
        super().__init__()
        self.lock=Condition()
        self.stopping=Event(); self.stopjob=Event()
        self.pending={};self.pack=None;self.context=None;self.engine=None
        self.cache=OrderedDict();self.source=None;self.idx=0
    def push(self,kind,**data):
        with self.lock:
            if kind in ('open','export'):
                self.stopjob.clear()
                self.pending.clear()
            if kind=='preview':self.pending.pop('strip',None)
            self.pending[kind]=data
            self.lock.notify_all()
    def abort(self):
        self.stopjob.set()
    def finish(self):
        self.stopping.set()
        with self.lock:
            self.pending.clear(); self.lock.notify_all()
    def send(self,event,**msg):
        self.event.emit(dict(kind=event,**msg))
    def progress(self,text,fraction=-1):
        if self.stopjob.is_set() or self.stopping.is_set():raise Stale()
        self.send('progress',text=text,value=fraction)
    def release(self):
        self.cache.clear()
        self.pack=None;self.source=None
        if self.context:
            current=self.context;self.context=None;current.__exit__(None,None,None)
    def run(self):
        try:
            while not self.stopping.is_set():
                with self.lock:
                    self.lock.wait_for(lambda:self.stopping.is_set() or self.pending)
                    if self.stopping.is_set():break
                    which=next(iter(self.pending)); job=self.pending.pop(which)
                try:
                    if which=='open':self.open(**job)
                    elif which=='export':self.export(**job)
                    elif which=='preview':self.preview(**job)
                    elif which=='strip':self.strip(**job)
                except Stale:
                    if which in ('open','export'):self.send('aborted',op=which)
                except Exception as e:
                    self.send('error',op=which,error=str(e) or type(e).__name__,rev=job.get('rev',0))
        finally:
            self.release()
            if self.engine:self.engine.release()
            self.engine=None
    def open(self,source,config,rev,center=None):
        import raw_io as io
        jtf.io=io
        src=jtf.validate_source(source)
        if shutil.disk_usage(jtf.TMPROOT).free<max(src.stat().st_size*2,384*1024**2):raise RuntimeError('E 盘临时空间不足')
        self.progress('初始化 wgpu')
        if self.engine is None:self.engine=pp.Engine(0,(ROOT/'desktop.wgsl').read_text(encoding='utf8'))
        self.progress('启动 ADC SDK')
        ctx=io.session(config['decode']=='adc')
        adc=ctx.__enter__()
        try:
            self.progress('ADC 正在解码原片' if config['decode']=='adc' else '读取相机马赛克',.08)
            pack=jtf.prepare(args(config),src,adc,self.progress)
            a,m,ref,dt=pack
            self.progress('生成原始对照',.91)
            original,_=self.full(pack,config,'decoded',True)
            self.progress('准备显影',.97)
        except BaseException:
            ctx.__exit__(*sys.exc_info()); raise
        # Do not drop the previous successfully loaded image until the new one is usable.
        self.release()
        self.context=ctx;self.adc=adc;self.pack=pack;self.source=src
        self.idx+=1
        self.send('loaded',idx=self.idx,source=src,config=config,meta=m,decode_s=dt,rev=rev,
                  original=original,device=self.engine.name,center=center)
    def outdated(self):
        return self.stopping.is_set() or any(k in self.pending for k in ('preview','export','open'))
    def full(self,pack,c,stage,original=False):
        a,m,_,_=pack
        opt=pp.settings('neutral') if original else c['settings']
        def check(*_):
            if self.stopping.is_set() or (not original and self.outdated()):raise Stale()
        out,detail=self.engine.process(a,m,opt,stage,640,check,display=True)
        x,y,w,h=map(round,m['crop_xywh'])
        if min(x,y)<0 or x+w>out.shape[1] or y+h>out.shape[0] or min(w,h)<1:raise ValueError('默认裁切异常')
        view=orient(out[y:y+h,x:x+w],m['orientation'])
        return (as_image(view),histogram(view)),detail['seconds']
    def preview(self,idx,rev,config,center):
        if not self.pack or idx!=self.idx:return
        key=(config['stage'],fingerprint(config))
        start=time.perf_counter()
        if key in self.cache:
            result,sec=self.cache[key]; self.cache.move_to_end(key);cached=True
        else:
            result,sec=self.full(self.pack,config,config['stage']);cached=False
            if self.outdated():return
            self.cache[key]=(result,sec)
            while len(self.cache)>1 and sum(x[0][0].sizeInBytes() for x in self.cache.values())>185*1024**2:self.cache.popitem(last=False)
        self.send('preview',img=result[0],hist=result[1],idx=idx,rev=rev,sec=sec,cached=cached,wall=time.perf_counter()-start)
        if not self.outdated() and 'strip' not in self.pending:self.strip(idx,rev,config,center)
    def strip(self,idx,rev,config,center):
        if not self.pack or idx!=self.idx:return
        a,m,_,_=self.pack
        tx,ty=raw_center(*center,m)
        ox,oy,cw,ch=map(round,m['crop_xywh'])
        w,h=(192,114) if m['orientation']<5 else (114,192)
        w=min(cw,w);h=min(ch,h)
        x=max(ox,min(tx-w//2,ox+cw-w));y=max(oy,min(ty-h//2,oy+ch-h))
        left=max(0,(x-32)//8*8);top=max(0,(y-32)//8*8)
        block=a[top:y+h+32,left:x+w+32]
        key=(idx,x,y,fingerprint(config))
        if key!=getattr(self,'strip_key',None):
            films=[]
            for stage in STAGES:
                if self.outdated() or 'strip' in self.pending:return
                out,_=self.engine.process(block,m,config['settings'],stage,640,display=True)
                films.append(as_image(orient(out[y-top:y-top+h,x-left:x-left+w],m['orientation'])))
            self.films=films; self.strip_key=key
        self.send('strip',idx=idx,rev=rev,films=self.films)
    def export(self,idx,config,dest,**options):
        if idx!=self.idx or not self.pack:raise RuntimeError('当前没有已解码的原片')
        p=jtf.local(dest)
        if p.suffix.lower()!='.dng':raise ValueError('输出扩展名应为 .dng')
        arg=args(config,**options)
        self.progress('准备整图输出',0.)
        with tempfile.TemporaryDirectory(dir=jtf.TMPROOT,prefix='jtf-ui-export-') as work:
            receipt=jtf.render(arg,self.source,p,self.adc,self.engine,self.pack,Path(work),self.progress)
        self.send('saved',path=p,receipt=receipt)
