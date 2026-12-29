"""Jiangtherapee ADC 18.7 adapter and native Merrill input."""
import os,sys,tempfile,contextlib,importlib.util,struct,hashlib,time
from pathlib import Path
import numpy as np
import tifffile as tf
import rawpy

_HERE=Path(__file__).resolve().parent
SDK=Path(os.environ.get('JTF_ADC_SDK',str(_HERE/'adc_sdk')))
JSR=Path(os.environ.get('JTF_ADC_SHELL',str(_HERE/'adc_shell'/'shell.py')))
def shell_module():
    sp=importlib.util.spec_from_file_location('jtf_shell',JSR)
    shell=importlib.util.module_from_spec(sp);sp.loader.exec_module(shell)
    return shell
sh=shell_module()
@contextlib.contextmanager
def session(linear):
    if not (SDK/'jsr_plugin.py').is_file(): raise FileNotFoundError('未找到 ADC SDK '+str(SDK))
    if str(SDK) not in sys.path:sys.path.insert(0,str(SDK))
    from jsr_plugin import Converter
    with Converter(linear=linear) as adc:
        yield adc

def values(tags,key,default):
    t=tags.get(key)
    return np.atleast_1d(np.array(sh.rational(t) if t else default,dtype=float))
def vector(x,n=3):
    if len(x)==1:return np.repeat(x,n)
    if len(x)!=n: raise ValueError('通道数量不符合预期')
    return np.array(x,float)
# Preference matches the existing Merrill fit. Each slot is evaluated independently.
SLOTS=((2,50722,50965,50724),(1,50721,50964,50723),(3,52531,52532,52530))
D50_TO_RGB=np.array([[3.1338561,-1.6168667,-.4906146],[-.9787684,1.9161415,.033454],[.0719453,-.2289914,1.4052427]])
D65_TO_RGB=np.array([[3.2404542,-1.5371385,-.4985314],[-.969266,1.8760108,.041556],[.0556434,-.2040259,1.0572252]])
BRADFORD=np.array([[.8951,.2664,-.1614],[-.7502,1.7135,.0367],[.0389,-.0685,1.0296]])

def cam_transform(tags,n=3):
    """Map normalized linear camera samples to working RGB. Keep the native basis on write for three planes."""
    if n<3:raise ValueError('颜色匹配需要至少三个有效相机通道')
    def read(key,shape,default=None):
        v=values(tags,key,default).reshape(shape)
        if not np.isfinite(v).all():raise ValueError('非有限矩阵')
        return v
    def point(c):
        if 50728 in tags:
            u=read(50728,n)
        elif 50729 in tags and c is not None:
            x,y=read(50729,2)
            if min(x,y,1-x-y)<=0:raise ValueError('白点坐标无效')
            u=c@np.array([x,y,1-x-y])/y
        else:u=np.ones(n)
        if min(u)<=0:raise ValueError('白平衡增益无效')
        return u/u[1]
    failures=[]
    for forward in (True,False):
        for slot,cm,fm,cal in SLOTS:
            key=fm if forward else cm
            if key not in tags:continue
            name=('ForwardMatrix' if forward else 'ColorMatrix')+str(slot)
            try:
                with np.errstate(divide='raise',invalid='raise',over='raise'):
                    individual=np.diag(read(50727,n,np.ones(n)))@read(cal,(n,n),np.eye(n))
                    # AsShotWhiteXY needs a valid XYZ-to-camera transform.
                    need_cm=not forward or (50728 not in tags and 50729 in tags)
                    c=individual@read(cm,(n,3)) if need_cm else None
                    neutral=point(c)
                    if forward:
                        ref=np.linalg.inv(individual)
                        F=D50_TO_RGB@read(fm,(3,n))@np.diag(1./(ref@neutral))@ref
                    else:
                        xyz=np.linalg.inv(c) if n==3 else np.linalg.pinv(c)
                        white=xyz@neutral
                        if np.min(white)<=0:raise ValueError('光源白点无效')
                        d65=np.linalg.solve(D65_TO_RGB,np.ones(3))
                        balance=(BRADFORD@d65)/(BRADFORD@white)
                        adapt=np.linalg.solve(BRADFORD,np.diag(balance)@BRADFORD)
                        F=D65_TO_RGB@adapt@xyz
                    F/=(F@neutral)[:,None]
                    if not np.isfinite(F).all() or np.linalg.cond(F)>400:raise ValueError('相机矩阵病态')
                return F,name,neutral
            except (ValueError,ArithmeticError,np.linalg.LinAlgError) as ex:
                failures.append(name+' '+str(ex))
    raise ValueError('ADC 未给出可用的相机到 RGB 变换'+(' · '+' / '.join(failures) if failures else ''))

def _convert_input(adc,source):
    # The resident SDK restricts extensions. For all others try its isolated CLI backend.
    import resident
    if source.suffix.lower() in resident.FORMATS:
        return adc.convert(source,preview='none',compressed=False)
    from adc_backend import convert
    import uuid
    with convert(source,preview='none',compressed=False,linear=adc.linear) as converted:
        dst=adc.root/('input-'+uuid.uuid4().hex+'.dng')
        converted.rename(dst)
        return dst

def _normalized(src,t,black,white,M):
    """Linearization and spatial black corrections left by ADC, bounded to small strips."""
    h,w,n=src.shape
    levels=vector(white,n).astype('f4')
    by,bx=map(int,values(t,50713,(1,1)))
    if not (1<=by<=h and 1<=bx<=w):raise ValueError('黑位重复单元无效')
    bt=vector(black,n*by*bx).reshape(by,bx,n).astype('f4')
    dx=vector(values(t,50715,[0]),w).astype('f4')
    dy=vector(values(t,50716,[0]),h).astype('f4')
    lut=values(t,50712,[]).astype('f4')
    if lut.size and src.dtype.kind!='u':raise ValueError('浮点 RAW 不可再次套用整数线性化表')
    result=np.empty((h,w,3),'f4')
    ix=np.arange(w)%bx
    for row in range(0,h,128):
        end=min(row+128,h)
        strip=src[row:end]
        pixels=np.take(lut,strip,mode='clip') if lut.size else strip.astype('f4')
        offset=bt[(np.arange(row,end)%by)[:,None],ix[None,:]]+dx[None,:,None]+dy[row:end,None,None]
        span=levels-offset
        if np.min(span)<=0:raise ValueError('ADC 的黑位超出白位')
        pixels-=offset
        pixels/=span
        if n!=3:pixels=pixels@M.T.astype('f4')
        if not np.isfinite(pixels).all():raise ValueError('ADC 主图含非有限数')
        result[row:end]=pixels
    return result

def open_adc(adc,source,method):
    ref=_convert_input(adc,source)
    try:return _read_adc(adc,ref,method)
    except Exception:
        ref.unlink(missing_ok=True)
        raise

def _read_adc(adc,ref,method):
    from collections import ChainMap
    with tf.TiffFile(ref) as doc:
        q=sh.rawpage(doc);t=q.tags;tags=ChainMap(doc.pages[0].tags,t)
        H,W=q.imagelength,q.imagewidth
        reg=sh.rational(t.get(50829)) or (0,0,H,W)
        top,left,bottom,right=map(int,reg)
        orig=sh.rational(t.get(50719)) or (0,0)
        size=sh.rational(t.get(50720)) or (0,0)
        if size==(0,0):size=(right-left,bottom-top)
        if not (0<=top<bottom<=H and 0<=left<right<=W): raise ValueError('DNG ActiveArea 异常')
        linear=int(q.photometric)==34892
        if not linear and (method=='adc' or 33421 not in t or tuple(t[33421].value)!=(2,2) or sorted(t[33422].value)!=[0,1,1,2]):
            raise ValueError('ADC 未提供线性主图' if method=='adc' else '自选解码只支持标准 2×2 拜尔，请使用 --decode adc')
        if linear and method!='adc':raise ValueError('源文件已是线性 RAW，不能重新解拜尔，请使用 --decode adc')
        for k in (51008,51009):
            if k in t and int.from_bytes(bytes(t[k].value)[:4],'big'):
                raise ValueError('ADC 仍保留待执行的原始校正指令 '+str(k)+'，为防止错误显色未导出')
        if 51022 in t and (top,left,bottom,right)!=(0,0,H,W):
            raise ValueError('光学校正依赖原始坐标，不能改变有效区域')
        if q.dtype.kind not in 'uf':raise ValueError('ADC 主图数值格式不支持')
        n=int(q.samplesperpixel) if linear else 3
        if linear and (len(q.shape)!=3 or n<3):raise ValueError('ADC 未提供彩色 LinearRaw')
        M,kind,neutral=cam_transform(tags,n)
        black=values(t,50714,[0]);white=values(t,50717,[1 if q.dtype.kind=='f' else 2**q.bitspersample-1])
        if not np.isfinite(np.r_[white,black]).all():raise ValueError('ADC 黑白位异常')
        spatial=any(k in t for k in (50712,50715,50716))
        floating=linear and (spatial or q.dtype!=np.uint16 or n!=3 or len(black)>3 or max(white)>65535)
        cfa=None
        if floating:
            obl=np.array([4096.]*3);owh=np.array([65535.]*3)
        elif linear:
            black=vector(black);white=vector(white)
            obl=black.copy();owh=white.copy()
        else:
            if q.dtype!=np.uint16 or spatial:raise ValueError('此 CFA 需 ADC 线性解码，请使用 --decode adc')
            cfa=list(t[33422].value)
            black=vector(black,4);white=vector(white,4)
            obl=np.array([4096.]*3);owh=np.array([65535.]*3)
        if not floating and np.any(white<=black):raise ValueError('ADC 黑白位异常')
        model=str(tags[50708].value if 50708 in tags else tags[272].value if 272 in tags else 'Linear DNG')
        orientation=int(tags[274].value) if 274 in tags else 1
        info=dict(model=model,decode='adc' if linear else method,adc_pid=adc.pid,
             active_tlbr=list(map(int,reg)),crop_xywh=list(map(float,(*orig,*size))),orientation=orientation,
             calibration=kind,neutral=neutral.tolist(),black=black.tolist(),white=white.tolist(),
             output_black=obl.tolist(),output_white=owh.tolist(),cfa=cfa,matrix=M.tolist(),input_planes=n if linear else 1)
        if q.is_memmappable:allpix=np.memmap(ref,mode='r',dtype=q.dtype.newbyteorder(doc.byteorder),offset=q.dataoffsets[0],shape=q.shape)
        else:allpix=q.asarray(maxworkers=4)
        if linear and int(q.planarconfig)==2:allpix=np.moveaxis(allpix,0,2)
        active=allpix[top:bottom,left:right]
        if floating:
            data=_normalized(active,t,black,white,M)
            info.update(float_camera=True,black=[0.]*3,white=[1.]*3)
            if n!=3:
                info.update(converted_rgb=True,input_matrix=M.tolist(),matrix=np.eye(3).tolist(),neutral=[1.]*3)
        elif isinstance(allpix,np.memmap):data=np.array(active,order='C',dtype=np.uint16,copy=True)
        else:data=np.ascontiguousarray(active,dtype=np.uint16)
        del active,allpix
    return data,info,ref

def open_x3f(src,profile=True):
    from sensor import calibration
    from merrill import read_x3f
    raw,m,p,_=read_x3f(src)
    if raw is None or 'DP1 MERRILL' not in p.get('CAMMODEL','').upper():
        raise ValueError('X3F 路径仅支持 DP1 Merrill 的 TRUE + CAMF 第四版')
    signal,d=calibration(raw,m,p)
    h,w=signal.shape[:2]
    # Only apply the previously measured residual field at its capture settings.
    aperture=float(m['CaptureAperture'][0]); distance=float(m['ObjectDistance'][0])
    d.update(aperture=aperture,object_distance=distance,residual_flat=False)
    if profile and abs(aperture-5.6)<1e-4 and abs(distance-133.7)<.01 and p.get('ISO')=='100' and p.get('WB_DESC')=='Custom' and np.allclose(d['wb_product'],[2.607442617,1.114579558,.61269456],rtol=1e-5):
        import cv2
        with np.load(Path(__file__).with_name('dp1m_flat.npz')) as db:
            signal*=cv2.resize(db['field'],(w,h),interpolation=cv2.INTER_CUBIC)
        d.update(residual_flat=True,final_gain=[1.0360624504,.9994159347,.929095097])
    signal*=2.0
    # Calibrated direct layers are used before any colour separation.
    meta=dict(model='SIGMA DP1 Merrill',decode='camf',active_tlbr=[0,0,h,w],crop_xywh=[0,0,w,h],
         cfa=None,orientation=int({0:1,90:6,180:3,270:8}.get(int(p.get('ROTATION','0')),1)),black=[0.]*3,white=[1.]*3,
         output_black=[2048.]*3,output_white=[65535.]*3,calibration='CAMF',neutral=[1.,1.,1.],
         matrix=np.eye(3).tolist(),camf=d,iso=p.get('ISO',''))
    return np.ascontiguousarray(signal,'f4'),meta,None

def stage(data,info,ref,tmp):
    # Rebuild the main IFD with the SDK's directory utilities. Never reuse old digests.
    path=tmp/'processed.dng'
    h,w,_=data.shape
    root={}
    pix={}
    def asc(v):
        b=v.encode('ascii')+b'\0';return (2,len(b),b)
    def rat(v,sign=False):
        from fractions import Fraction
        c=[Fraction(float(x)).limit_denominator(1000000 if abs(float(x))<1000 else 16384) for x in np.asarray(v).ravel()]
        return (10 if sign else 5,len(c),b''.join(struct.pack('<ii' if sign else '<II',x.numerator,x.denominator) for x in c))
    def ushort(*v):return (3,len(v),struct.pack('<%dH'%len(v),*v))
    def uint(*v):return sh.uint(*v)
    with path.open('xb') as out,contextlib.ExitStack() as stack:
        out.write(b'II*\x00'+bytes(4))
        if ref is not None:
            doc=stack.enter_context(tf.TiffFile(ref)); src=stack.enter_context(ref.open('rb'))
            if doc.is_bigtiff or doc.byteorder!='<':raise ValueError('需要小端标准 DNG')
            q=sh.rawpage(doc)
            source_root=sh.directory(src,doc.pages[0].offset)
            # Keep EXIF / maker data, profiles, scene calibration, no stale frame identifiers.
            drop={700,34377,34675,33723,50781,50828,50933,50934,50935,50966,50967,50968,50969,50970,50971,50972,50973,51041,51111,51112,52540,52541,52543,52544,52545,52546,52547,52548,52549,52550,513,514}
            root={k:v for k,v in source_root.items() if k not in sh.STRUCT|drop}
            for k in (34665,34853):
                if k in root:root[k]=sh.embedded(src,out,root[k],None)
            raw=sh.directory(src,q.offset)
            for k in (50718,50719,50720,50780,50974,50975,50976,51125,51022):
                if k in raw:pix[k]=raw[k]
            if 51022 in pix and (h,w)!=(q.imagelength,q.imagewidth): raise ValueError('镜头指令坐标可能改变')
            # Some writers place the camera profile on the raw IFD.
            for k in (50708,50721,50722,50723,50724,50727,50728,50729,50778,50779,50964,50965,52529,52530,52531,52532):
                if k not in root and k in raw:root[k]=raw[k]
            if info.get('float_camera'):
                for k in (50712,50713,50714,50715,50716,50717):root.pop(k,None)
            if info.get('converted_rgb'):
                # An N-plane profile cannot describe the new three-plane pixel basis.
                if 51022 in pix:raise ValueError('多平面光学指令不能直接应用到三个输出通道')
                root={k:v for k,v in root.items() if k in (271,272,274,306,315,33432,34665,34853,50706,50707,50735,50736)}
                root.update({50708:asc('Jiangtherapee Linear RGB'),50721:rat(D50_TO_RGB,True),
                             50778:ushort(23),50728:rat([1,1,1])})
        else:
            # Processed camera supports a linear sRGB basis; encode its D50 matrix, no OETF.
            root={271:asc('SIGMA'),272:asc(info['model']),50708:asc('Jiangtherapee DP1 Merrill Linear RGB'),
                50706:(1,4,bytes([1,4,0,0])),50707:(1,4,bytes([1,3,0,0])),
                50721:rat([3.1339,-1.6169,-.4906,-.9788,1.9161,.0335,.0719,-.229,1.4052],True),
                50778:ushort(23),50728:rat([1,1,1]),274:ushort(info['orientation'])}
            pix[50719]=rat([0,0]);pix[50720]=rat([w,h])
        root[305]=asc('Jiangtherapee-To-Foveon 1.3')
        # This minimal thumbnail is only an interchange directory; ADC regenerates the deliverable.
        thumb=sh.aligned(out);out.write(bytes(3))
        root.update({254:uint(1),256:uint(1),257:uint(1),258:ushort(8,8,8),259:ushort(1),262:ushort(2),273:uint(thumb),
                     277:ushort(3),278:uint(1),279:uint(3),284:ushort(1)})
        off=sh.aligned(out);out.write(memoryview(np.ascontiguousarray(data)).cast('B'))
        pix.update({254:uint(0),256:uint(w),257:uint(h),258:ushort(16,16,16),259:ushort(1),262:ushort(34892),273:uint(off),277:ushort(3),
                   278:uint(h),279:uint(data.nbytes),284:ushort(1),50714:rat(info['output_black']),50717:uint(*map(int,info['output_white']))})
        root[330]=uint(sh.writeifd(out,pix))
        start=sh.writeifd(out,root);out.seek(4);out.write(struct.pack('<I',start))
    return path

def check(path,pixels,info,staged):
    with tf.TiffFile(path) as final,tf.TiffFile(staged) as before:
        b=sh.rawpage(final);a=sh.rawpage(before)
        if b.shape!=pixels.shape or b.dtype!=np.uint16 or int(b.photometric)!=34892:raise ValueError('输出不是 16 位三通道 LinearRaw')
        if sh.crop(a)!=sh.crop(b):raise ValueError('ADC 改变了有效区域或默认裁切')
        for k,default in [(50714,0),(50717,65535)]:
            if not np.array_equal(vector(values(a.tags,k,default)),vector(values(b.tags,k,default))):raise ValueError('输出黑白位变化 '+str(k))
        head=final.pages[0].tags;prev=before.pages[0].tags
        colors=(50721,50722,50728,50729,50964,50965,52531,52532)
        for k in (274,50708,50740,*colors):
            if k not in prev:continue
            if k not in head:raise ValueError('缺失元数据 '+str(k))
            if k in colors:
                if not np.allclose(values(head,k,[]),values(prev,k,[]),rtol=0,atol=.000051):
                    raise ValueError('输出矩阵或白平衡不一致 '+str(k))
            elif not np.array_equal(head[k].value,prev[k].value): raise ValueError('输出元数据不一致 '+str(k))
        if 51022 in a.tags and (51022 not in b.tags or a.tags[51022].value!=b.tags[51022].value):raise ValueError('光学指令改变')
        v=b.asarray(maxworkers=4)
        if not np.array_equal(v,pixels):
            raise ValueError('ADC 的像素回读不同 '+str(int(np.count_nonzero(v!=pixels))))
        del v
        result=dict(verified_samples=int(pixels.size),pixel_sha256=hashlib.sha256(pixels).hexdigest(),
                    shape=list(b.shape),preview_hw=[list(p.shape[:2]) for p in [final.pages[0],*list(final.pages[0].pages or [])] if p.is_reduced],
                    lossless_compression=int(b.compression),linear_raw=int(b.photometric),bytes=path.stat().st_size)
    with rawpy.imread(str(path)) as f:
        read=f.raw_image
        if read is None or read.shape[:2]!=pixels.shape[:2] or read.ndim!=3 or not np.array_equal(read[:,:,:3],pixels):
            raise ValueError('LibRaw 复读线性通道失败')
        result['libraw_equal']=True
    return result

