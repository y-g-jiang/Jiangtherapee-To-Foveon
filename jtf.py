"""Jiangtherapee-To-Foveon 1.3 · Local RAW to Linear DNG console."""
import os,sys,time,json,argparse,contextlib,tempfile,shutil,re,hashlib
from pathlib import Path
APP=Path(__file__).resolve().parent
TMPROOT=Path('E:/Temp/bcm18')
def local(path):
    p=Path(path).resolve()
    if p.drive.upper() not in ('E:','F:') or ':' in str(p)[2:]:raise ValueError('请将输出设在 E 或 F 盘')
    return p
def print_now(*s):print(*s,flush=True)
def parse_value(key,v):
    d=SPEC[key][0]
    if isinstance(d,list):return [float(x) for x in v.split(',')]
    return type(d)(v)
def parse():
    p=argparse.ArgumentParser(prog='Jiangtherapee-To-Foveon',description='默认 GRL-S 神经网络解拜尔 → DP1 Merrill 色彩与影调 → 16 位三通道 DNG。保留原生像素间距。',formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument('inputs',nargs='*',help='单张或多张 RAW。省略输出时在原片旁生成 .JTF.dng')
    p.add_argument('-o','--output',help='单张指定 .dng 或批量指定输出目录')
    p.add_argument('--preset',choices=PRESETS,default=None,help='dp1m 适马色彩和影调（默认） / standard 保留原色 / restore 补回 / quiet 柔和 / detail 细节 / clean 降噪 / neutral 原解码')
    p.add_argument('--stage',choices=STAGES,help='选定最终输出的处理节点')
    p.add_argument('--decode',choices=['adc','wgpu','grl-s'],help='默认 GRL-S 神经网络解拜尔。adc 使用 ADC 完整线性解码。wgpu 使用 ADC 原始 CFA 和 GPU 5×5 解拜尔。DP1 Merrill 自动用 CAMF')
    p.add_argument('--no-camf-profile',action='store_true',help='停用匹配本机样片参数的 DP1M 附加平场')
    p.add_argument('--gpu',type=int,default=0,help='设备序号，默认优先独立显卡')
    p.add_argument('--devices',action='store_true',help='列出 wgpu 设备')
    p.add_argument('--rows',type=int,default=640,help='每次计算的行数，8 的倍数')
    p.add_argument('--preview',choices=['standard','full','none'],default='standard',help='DNG 内嵌预览，默认标准')
    p.add_argument('--report',action='store_true',help='另存 .jtf.json 参数与核验记录。默认只输出三通道 DNG')
    p.add_argument('--jpeg',action='store_true',help='另存 ADC 生成的预览 JPEG')
    p.add_argument('--tiff',action='store_true',help='附加 16 位 sRGB TIFF，按当前预览显色')
    p.add_argument('--uncompressed',action='store_true',help='使用未压缩输出，默认无损 JPEG')
    p.add_argument('--config',help='读取 JSON，可直接使用之前生成的 .jtf.json')
    p.add_argument('--write-config',help='存储当前有效设置为 JSON')
    p.add_argument('--tune',action='store_true',help='常驻交互调参。保留解码输入和 GPU，按需导出多个版本')
    p.add_argument('--check',action='store_true',help='运行 wgpu 数值与分带自检')
    p.add_argument('--quiet',action='store_true',help='精简进度打印')
    p.add_argument('--version',action='version',version='Jiangtherapee-To-Foveon 1.3.0')
    for key,(d,mn,mx,help) in SPEC.items():
        p.add_argument('--'+key.replace('_','-'),metavar='值',help=f'{help} [{mn}, {mx}]  默认 {PRESETS["dp1m"].get(key,d)}')
    arg=p.parse_args()
    if arg.rows<8 or arg.rows%8 or arg.rows>8192:p.error('--rows 需要 8 至 8192 的 8 的倍数')
    if arg.jpeg and arg.preview=='none':p.error('--jpeg 与 --preview none 冲突')
    if arg.tune and len(arg.inputs)!=1:p.error('--tune 每次调节一张原片')
    cfg={}
    if arg.config:
        cfg=json.loads(Path(arg.config).read_text(encoding='utf-8-sig'))
        if not isinstance(cfg,dict):p.error('配置需要是对象')
        cfg=cfg.get('config',cfg)
        if not isinstance(cfg,dict):p.error('配置需要是对象')
        if set(cfg)-{'preset','stage','decode','settings','no_camf_profile'}:
            if set(cfg)<=set(SPEC):cfg={'settings':cfg}
            else:p.error('JSON 有未知选项')
    arg.no_camf_profile=arg.no_camf_profile or cfg.get('no_camf_profile',False)
    arg.stage=arg.stage or cfg.get('stage','final');arg.decode=arg.decode or cfg.get('decode','grl-s')
    if arg.stage not in STAGES or arg.decode not in ['adc','wgpu','grl-s']:p.error('配置内的解码或输出节点无效')
    apply_preset=arg.preset is not None
    arg.preset=arg.preset or cfg.get('preset','dp1m')
    if arg.preset not in PRESETS:p.error('配置内的预设不存在')
    kw=cfg.get('settings',{}).copy()
    if apply_preset:
        # Explicit preset selects a fresh starting point. Flags override it.
        kw={}
    for key in SPEC:
        v=getattr(arg,key)
        if v is not None:kw[key]=parse_value(key,v)
    arg.params=settings(arg.preset,kw)
    if not (arg.inputs or arg.write_config or arg.devices or arg.check):p.print_help()
    return arg
def config(arg):
    return dict(preset=arg.preset,stage=arg.stage,decode=arg.decode,no_camf_profile=arg.no_camf_profile,settings=arg.params)
def js(obj):
    return json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)
def new_file(path,body):
    target=local(path)
    if target.suffix.lower()!='.json':raise ValueError('设置文件须为 JSON')
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('x',encoding='utf8') as f:f.write(js(body)+'\n')
def output(arg,source):
    dest=Path(arg.output) if arg.output else source.parent
    if dest.suffix.lower()=='.dng' and not dest.is_dir():
        if len(arg.inputs)>1:raise ValueError('批量输出需要目录')
    else:dest=dest/(source.stem+'.JTF.dng')
    return local(dest)
def targets(path,arg):
    out=[path]
    if getattr(arg,'report',False):out.append(path.with_suffix('.jtf.json'))
    if arg.jpeg:out.append(path.with_suffix('.jpg'))
    if getattr(arg,'tiff',False):out.append(path.with_suffix('.tif'))
    for x in out:
        path1=local(x)
        if path1.exists() or x.is_symlink():raise FileExistsError('已存在，不会覆盖 '+str(x))
    return out
def validate_source(path):
    s=Path(path).resolve(strict=True)
    if not s.is_file():raise ValueError('需要原片文件 '+str(s))
    return s
def prepare(arg,src,adc,progress=None):
    t=time.perf_counter()
    try:
        a,m,ref=io.open_adc(adc,src,arg.decode)
    except (ValueError,RuntimeError,OSError) as err:
        if src.suffix.lower()!='.x3f':raise
        try:a,m,ref=io.open_x3f(src,not arg.no_camf_profile)
        except Exception as camf_error:
            raise ValueError(f'ADC 未能解码此 X3F ({err})。CAMF 路径也未能读取 ({camf_error})') from camf_error
        m['adc_fallback']='DP1 Merrill CAMF'
    if m['decode']=='grl-s':
        import grl_decode
        a=grl_decode.run(a,m,arg.quiet,progress)
    t1=time.perf_counter()
    if not arg.quiet:print_now(f"{m['model']}  {a.shape[1]}×{a.shape[0]}   {m['decode']}   解码 {t1-t:.3f} s")
    return (a,m,ref,t1-t)
def render(arg,src,dst,adc,engine,inputs,work,progress=None):
    from jsr_plugin import read_jpeg
    a,m,ref,tread=inputs
    start=time.perf_counter()
    dests=targets(dst,arg)
    dst.parent.mkdir(parents=True,exist_ok=True)
    for directory in [dst.parent,work]:
        if shutil.disk_usage(directory).free < a.shape[0]*a.shape[1]*20+128*1024**2:raise RuntimeError('临时空间不足 '+str(directory))
    def tell(i,h):
        if progress:progress('整图计算',.46*i/h)
        if not arg.quiet:print_now(f'  GPU  {i}/{h}')
    out,detail=engine.process(a,m,arg.params,arg.stage,arg.rows,tell)
    if not arg.quiet:print_now('  GPU %.3f s   %.1f MP/s   ADC 正在封装及回读…'%(detail['seconds'],detail['mp_s']))
    t1=time.perf_counter()
    final=None;tmp=work/'processed.dng'
    try:
        if progress:progress('封装线性 DNG',.5)
        tmp=io.stage(out,m,ref,work)
        final=adc.convert(tmp,preview=arg.preview,compressed=not arg.uncompressed)
        t2=time.perf_counter()
        if progress:progress('逐像素回读核验',.78)
        checks=io.check(final,out,m,tmp)
        if arg.jpeg and len(checks['preview_hw'])<2:raise ValueError('ADC 未生成完整预览')
        if arg.jpeg:jpeg=read_jpeg(final)
        meta={'program':'Jiangtherapee-To-Foveon 1.3.0','input':str(src),'output':str(dst),'adc_sdk':str(io.SDK),'adc_shell':str(io.JSR),
              'input_bytes':src.stat().st_size,'source':m,'config':config(arg),'compute':detail,'result':checks,
              'seconds':{'decode':tread,'process':t1-start,'encode':t2-t1,'verify':time.perf_counter()-t2},
              'shader_sha256':hashlib.sha256((APP/'merrill.wgsl').read_bytes()).hexdigest()}
        if getattr(arg,'tiff',False):meta['tiff']=str(dst.with_suffix('.tif'))
        if progress:progress('填写输出与显色',.91)
        with tempfile.TemporaryDirectory(dir=dst.parent,prefix='jtf-save-') as td:
            files=[Path(td)/f.name for f in dests]
            if final.drive==dst.drive:os.rename(final,files[0])
            else:shutil.copyfile(final,files[0])
            if getattr(arg,'report',False):files[0].with_suffix('.jtf.json').write_text(js(meta),encoding='utf8')
            if arg.jpeg:files[0].with_suffix('.jpg').write_bytes(jpeg)
            if getattr(arg,'tiff',False):
                import render_tiff
                render_tiff.write(files[-1],out,m)
            if progress:progress('写入成品',.98)
            # On Windows os.rename does not replace an existing destination.
            for i in list(range(1,len(files)))+[0]:os.rename(files[i],dests[i])
        print_now(f"完成  {dst}   {checks['verified_samples']:,} 通道回读一致   GPU {detail['seconds']:.3f} s")
        return meta
    finally:
        tmp.unlink(missing_ok=True)
        if final:final.unlink(missing_ok=True)

def region_compare(arg,engine,inputs,dst,text,steps=False):
    import numpy as np
    from PIL import Image,ImageDraw,ImageFont
    a,m,_,_=inputs
    parts=text.split()
    if len(parts) not in (4,5):raise ValueError('view 或 steps 后输入 x y 宽 高 [放大倍数]')
    x,y,w,h=map(int,parts[:4]);scale=int(parts[4]) if len(parts)==5 else 3
    ox,oy,cw,ch=map(round,m['crop_xywh'])
    if min(x,y)<0 or min(w,h,scale)<1 or x+w>cw or y+h>ch or w*h*scale*scale>10000000 or max(w,h)*scale>15000:
        raise ValueError('裁切超出默认图像或显示像素过多')
    if steps and ((max(w*scale,288)+24)*4+24)*((h*scale+72)*2+124)>32000000:
        raise ValueError('分步预览过大，请缩小区域或降低显示倍数')
    x+=ox;y+=oy
    sx=max(0,(x-32)//8*8);sy=max(0,(y-32)//8*8)
    block=a[sy:y+h+32,sx:x+w+32]
    bl=np.array(m['output_black'],'f4');wh=np.array(m['output_white'],'f4');mat=np.array(m['matrix'],'f4')
    start=time.perf_counter()
    def view(stage):
        out,_=engine.process(block,m,arg.params,stage,arg.rows)
        sig=(out[y-sy:y-sy+h,x-sx:x-sx+w].astype('f4')-bl)/(wh-bl)
        c=np.clip(sig@mat.T,0.,1.)
        pic=np.rint(255*np.where(c<=.0031308,12.92*c,1.055*c**(1/2.4)-.055)).astype('u1')
        return Image.fromarray(pic).resize((w*scale,h*scale),Image.Resampling.NEAREST)
    if steps:
        names=['解码','去斑','平滑底色','补回明暗','局部反差','限幅锐化','高光与输出','首尾绝对差 × 4']
        frames=[view(st) for st in STAGES]
        amp=np.abs(np.asarray(frames[-1],np.int16)-np.asarray(frames[0],np.int16))*4
        frames.append(Image.fromarray(amp.clip(0,255).astype('u1')))
        width=max(frames[0].width,288);height=frames[0].height
        layout=Image.new('RGB',(4*(width+24)+24,2*(height+72)+124),'white')
        d=ImageDraw.Draw(layout)
        bold=lambda size:ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc',size)
        light=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',20)
        dark=(26,43,57);sub=(66,81,99)
        model=m['model'];dec=m['decode'].upper()
        opt=arg.params
        header=f"{model}   /   {dec}     ·     从解码到线性输出"
        d.text((24,16),header,font=bold(30),fill=dark)
        d.text((24,64),f"原片坐标 ({x-ox}, {y-oy})     {w} × {h} 像素     放大 {scale} 倍       反差 k = {opt['contrast']:.4g}     锐度 {opt['sharpness']:+.2g}     联合降噪 {opt['denoise']:.3g}     混合 {opt['blend']:.0%}",font=light,fill=sub)
        for idx,(label,frame) in enumerate(zip(names,frames)):
            xx=24+(idx%4)*(width+24); yy=105+(idx//4)*(height+72)
            prefix=f"{idx+1:02d}    " if idx<7 else ""
            d.text((xx,yy),prefix+label,fill=dark,font=bold(23))
            layout.paste(frame,(xx+(width-frame.width)//2,yy+43))
        dst.parent.mkdir(parents=True,exist_ok=True)
        with local(dst).open('xb') as f:layout.save(f,format='PNG')
        print_now('七步对照',dst,'%.3f s'%(time.perf_counter()-start))
        return
    a0=view('decoded');b0=view(arg.stage)
    col=max(240,a0.width)
    pic=Image.new('RGB',(col*2+60,a0.height+76),'white')
    draw=ImageDraw.Draw(pic);font=ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc',21)
    for i,(caption,part) in enumerate([('线性解码',a0),('JTF  /  '+arg.stage,b0)]):
        left=20+(20+col)*i+(col-a0.width)//2
        pic.paste(part,(left,56));draw.text((20+(20+col)*i,14),caption,fill=(30,41,59),font=font)
    dst.parent.mkdir(parents=True,exist_ok=True)
    with local(dst).open('xb') as f:pic.save(f,format='PNG')
    print_now('局部预览',dst,'%.3f s'%(time.perf_counter()-start))
def interactive(arg,src,dst,adc,engine,inputs,work):
    print_now('输入 参数=值，多个空格分隔。例：contrast=1.5 sharpness=-0.5 chroma=0.9')
    print_now('preset 名称 | stage 节点 | show | save [DNG 路径] | export 文件.json | quit')
    print_now('view 或 steps 后输入 X Y 宽 高 [放大倍数]。坐标相对默认裁切，从 0 开始。')
    print_now('view 左右对照 | steps 七步对照 | help 参数清单 | reset 重置')
    initial=(arg.params.copy(),arg.stage,arg.preset);i=0
    while True:
        try:line=input('JTF> ').strip()
        except EOFError:break
        try:
            op,_,text=line.partition(' ');text=text.strip().strip('"')
            if op in ('q','quit','exit'):break
            if op=='show':print_now(js(config(arg)))
            elif op=='help':
                print_now('preset',*PRESETS)
                print_now('stage',*STAGES)
                for k,(d,lo,hi,desc) in SPEC.items():print_now(f'{k}   {desc}  [{lo}, {hi}]  当前 {arg.params[k]}')
            elif op=='preset':
                arg.params=settings(text);arg.preset=text
            elif op=='stage':
                if text not in STAGES:raise ValueError(str(STAGES))
                arg.stage=text
            elif op in ('view','steps'):
                number=1
                while True:
                    path=dst.with_name(dst.stem+f'-{op}-{number:02}.png')
                    if not path.exists():break
                    number+=1
                region_compare(arg,engine,inputs,path,text,steps=(op=='steps'))
            elif op=='save':
                while True:
                    i+=1
                    path=local(text) if text else dst.with_name(dst.stem+f'-{i:02}.dng')
                    if text or not any(p.exists() for p in [path,path.with_suffix('.jtf.json'),path.with_suffix('.jpg'),path.with_suffix('.tif')]):break
                if path.suffix.lower()!='.dng':raise ValueError('请用 .dng')
                render(arg,src,path,adc,engine,inputs,work)
            elif op=='export':new_file(text,config(arg))
            elif op=='reset':arg.params,arg.stage,arg.preset=initial
            elif line:
                changes={}
                for word in line.split():
                    k,v=word.split('=',1);k=k.replace('-','_')
                    changes[k]=parse_value(k,v)
                arg.params=settings(arg.preset,arg.params|changes)
                print_now(js(changes))
        except Exception as e:print_now('未应用',e)
def main():
    global SPEC,STAGES,PRESETS,settings,io
    import pipeline
    SPEC,STAGES,PRESETS,settings=pipeline.SPEC,pipeline.STAGES,pipeline.PRESETS,pipeline.settings
    arg=parse()
    if arg.devices:
        for i,a in enumerate(pipeline.adapters()):print_now(i,pipeline.identity(a))
    if arg.write_config:new_file(arg.write_config,config(arg))
    if arg.check:
        from tests import test_gpu
        print_now(js(test_gpu(arg.gpu)))
    if not arg.inputs:return
    import raw_io as io
    tasks=[]
    for path in arg.inputs:
        src=validate_source(path);dst=output(arg,src)
        if not arg.tune:targets(dst,arg)
        if any(dst==q for _,q in tasks):raise ValueError('重复目标文件 '+str(dst))
        tasks.append((src,dst))
    engine=pipeline.Engine(arg.gpu)
    print_now('Jiangtherapee-To-Foveon 1.3 | '+engine.name)
    with io.session(arg.decode=='adc') as adc:
        for src,dst in tasks:
            with tempfile.TemporaryDirectory(dir=os.environ['TEMP'],prefix='jtf-') as t:
                pack=prepare(arg,src,adc)
                try:
                    fn=interactive if arg.tune else render
                    fn(arg,src,dst,adc,engine,pack,Path(t))
                finally:
                    if pack[2]:pack[2].unlink(missing_ok=True)
                    del pack
if __name__=='__main__':
    try:
        local(TMPROOT).mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TMPROOT,prefix='adc-jtf-') as td:
            os.environ.update(TEMP=td,TMP=td,NUMBA_CACHE_DIR=str(local(APP/'cache/numba')),OPENBLAS_NUM_THREADS='1')
            tempfile.tempdir=td
            try:main()
            finally:
                if 'frida' in sys.modules:sys.modules['frida'].shutdown()
    except KeyboardInterrupt:sys.exit(130)
    except Exception as err:
        print('JTF 错误  '+str(err),file=sys.stderr)
        if os.environ.get('JTF_DEBUG')=='1':raise
        sys.exit(2)

