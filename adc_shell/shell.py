"""Build a compact DNG using the ADC reference directories and JSR's lossless image streams."""
from fractions import Fraction
import hashlib,struct
import numpy as np
import tifffile as tf
import rawpy

# Preserve TIFF field types and byte strings, including MakerNote envelopes.
SIZES={1:1,2:1,3:2,4:4,5:8,6:1,7:1,8:2,9:4,10:8,11:4,12:8,13:4}
STRUCT={254,256,257,258,259,262,266,273,277,278,279,282,283,284,296,317,322,323,324,325,330,338,339,347,529,530,531,532}
PROFILE={50708,50721,50722,50723,50724,50725,50726,50727,50778,50779,50931,50932,50936,50937,50938,50939,50940,50941,50942,50964,50965,50981,50982,51107,51108,51109,51110,52529,52530,52531,52532,52533,52534,52535,52536,52537,52538}
def require(condition,msg):
    if not condition: raise ValueError(msg)
def uint(*values):return (4,len(values),struct.pack('<%dI'%len(values),*values))
def rawpage(f):
    pages=[x for x in [f.pages[0],*(f.pages[0].pages or [])] if not x.is_reduced and int(x.photometric) in (32803,34892)]
    require(len(pages)==1,'需要唯一的 RAW 主图')
    return pages[0]
def take(f,off,n):
    f.seek(off);b=f.read(n)
    require(len(b)==n,'不完整 TIFF')
    return b
def directory(file,offset):
    n=struct.unpack('<H',take(file,offset,2))[0]
    require(0<n<4096,'IFD 长度异常')
    result={}
    for k,typ,num,pay in struct.iter_unpack('<HHI4s',take(file,offset+2,12*n)):
        size=SIZES[typ]*num
        require(size<48<<20 and k not in result,'不支持此元数据结构')
        result[k]=(typ,num,pay[:size] if size<=4 else take(file,struct.unpack('<I',pay)[0],size))
    return result
def aligned(f):
    if f.tell()%2:f.write(b'\0')
    require(f.tell()<=0xffffffff,'需要 BigTIFF')
    return f.tell()
def writeifd(out,entries):
    rows=[]
    for k,(typ,num,buf) in sorted(entries.items()):
        require(len(buf)==SIZES[typ]*num,'TIFF 字段长度不符')
        if len(buf)>4:
            ptr=aligned(out)
            out.write(buf)
            buf=struct.pack('<I',ptr)
        rows.append(struct.pack('<HHI4s',k,typ,num,buf))
    start=aligned(out)
    out.write(struct.pack('<H',len(rows))+b''.join(rows)+bytes(4))
    return start
def embedded(f,out,item,hw,depth=0):
    require(depth<3 and item[1]==1,'嵌套目录异常')
    tags=directory(f,struct.unpack('<I',item[2])[0])
    if 40965 in tags:tags[40965]=embedded(f,out,tags[40965],None,depth+1)
    if hw:
        tags[40962],tags[40963]=uint(hw[1]),uint(hw[0])
        # Original focal-plane sample density does not describe a scaled mosaic.
        for k in (41486,41487,41488):tags.pop(k,None)
    return uint(writeifd(out,tags))
def stream(f,out,page,tags):
    offsets=[]
    for offset,n in zip(page.dataoffsets,page.databytecounts,strict=True):
        offsets.append(aligned(out));f.seek(offset)
        while n:
            data=f.read(min(n,1<<20))
            require(data,'图像段被截断')
            out.write(data);n-=len(data)
    tags[324 if page.is_tiled else 273]=uint(*offsets)

def normalized_warp(buf,corrected):
    # OpcodeList3: only normalized WarpRectilinear 1.3 with a single common coordinate domain.
    n=struct.unpack_from('>I',buf)[0]
    at=4;original=bytearray(buf);changed=False
    require(n<=32,'校正列表过长')
    for _ in range(n):
        op,ver,flags,size=struct.unpack_from('>4I',buf,at)
        at+=16
        if op!=1 or size not in (68,164) or at+size>len(buf):return None,'unsupported_geometry'
        planes=struct.unpack_from('>I',buf,at)[0]
        if planes not in (1,3) or 20+48*planes!=size:return None,'unsupported_planes'
        if corrected and planes==3:
            p=at+4
            green=buf[p+48:p+96]
            original[p:p+48]=green
            original[p+96:p+144]=green
            changed=True
        at+=size
    require(at==len(buf),'镜头校正数据截断')
    return bytes(original),'common_green_warp' if changed else 'unchanged_normalized_warp'

def assemble(shell,jsr,stage,context):
    with tf.TiffFile(shell) as d,tf.TiffFile(jsr) as j,shell.open('rb') as donor,jsr.open('rb') as data,stage.open('xb') as out:
        require(all(f.byteorder=='<' and not f.is_bigtiff for f in (d,j)),'只支持小端标准 DNG')
        ref,actual=rawpage(d),rawpage(j)
        top=d.pages[0];thumb=j.pages[0]
        require(top.is_reduced and thumb.is_reduced and actual.dtype==np.uint16,'不支持的主图或预览结构')
        require(int(actual.compression) in (1,7),'不支持的 RAW 压缩方式')
        root=directory(donor,top.offset); donor_raw=directory(donor,ref.offset)
        initial=directory(data,thumb.offset); pix=directory(data,actual.offset)
        h,w=actual.shape[:2];rh,rw=ref.shape[:2]
        require(len(actual.shape)==2 or actual.shape[2]==3,'不支持的通道数')
        if int(actual.photometric)==32803:
            require(int(ref.photometric)==32803 and tuple(actual.tags[33421].value)==(2,2),'CFA 参考图不匹配')
            require(bytes(actual.tags[33422].value)==bytes(ref.tags[33422].value),'CFA 相位不一致')
        # No original RAW tiles, stale signatures, frame digests or stale previews are carried over.
        root={k:v for k,v in root.items() if k not in STRUCT and k not in {
           700,34377,34675,33723,50781,50828,50933,50934,50935,50966,50967,50968,50969,50970,50971,
           50972,50973,51041,51111,51112,52540,52541,52543,52544,52545,52546,52547,52548,52549,52550,
           50731,50732,50734,50739,50730,50728,50729,274,305,315,33432}}
        # Explicit JSR color overrides must keep their own color basis.
        keep_custom=context.get('color') not in (None,'','auto')
        if keep_custom:
            root={k:v for k,v in root.items() if k not in PROFILE-{50708}}
        for k,v in initial.items():
            if k in STRUCT-{330} or k in {274,305,315,700,33432,50728,50729,50730,50731,50732,50734,50739,50970} or (keep_custom and k in PROFILE-{50708}):
                root[k]=v
        for k in (50706,50707):
            if k in initial and initial[k][2]>root[k][2]:root[k]=initial[k]
        for k in (50972,50973,51111,51112,50781,51041,51008,51009,51022):pix.pop(k,None)
        # The output DNG owns the actual crop, levels, gain, bit depth and phase.
        # Preserve normalized optical geometry only for matching full sensor coordinates.
        warp='none'
        if 51022 in donor_raw:
            if h*rw==w*rh and tuple(ref.tags[50829].value if 50829 in ref.tags else (0,0,rh,rw))==(0,0,rh,rw) and (h%rh==0 and w%rw==0):
                b,warp=normalized_warp(donor_raw[51022][2],bool(context.get('corrected')))
                if b:pix[51022]=(7,len(b),b)
            else:warp='coordinate_change'
        out.write(b'II*\x00'+bytes(4))
        for k in (34665,34853):
            if k in root:root[k]=embedded(donor,out,root[k],(h,w) if k==34665 else None)
        stream(data,out,thumb,root)
        stream(data,out,actual,pix)
        root[330]=uint(writeifd(out,pix))
        start=writeifd(out,root)
        out.seek(4);out.write(struct.pack('<I',start))
        return dict(model=top.tags[50708].value,hw=[h,w],kind=int(actual.photometric),geometry=warp,
                    custom_color=keep_custom,reference_hw=[rh,rw],private_bytes=len(root[50740][2]) if 50740 in root else 0)

def rational(tag):
    if tag is None:return ()
    v=np.asarray(tag.value).reshape(-1).tolist()
    return tuple(Fraction(a,b) for a,b in zip(v[::2],v[1::2])) if int(tag.dtype) in (5,10) else tuple(v)
def crop(page):
    region=rational(page.tags.get(50829)) or (0,0,*page.shape[:2])
    a,b,c,d=region
    origin=rational(page.tags.get(50719)) or (0,0)
    size=rational(page.tags.get(50720)) or (d-b,c-a)
    if size==(0,0):size=(d-b,c-a)
    return region,origin,size

def sample_hash(page):
    # Decode by segments, with a bounded working set even on a large RGB image.
    digest=hashlib.sha256()
    image=page.asarray(maxworkers=3,out='memmap') if np.prod(page.shape)*2>350_000_000 else page.asarray(maxworkers=3)
    try:
        for y in range(0,len(image),128):digest.update(np.ascontiguousarray(image[y:y+128]))
        return digest.hexdigest()
    finally:
        if isinstance(image,np.memmap):image._mmap.close()
def identity(path):
    stat=path.stat()
    return stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns

def file_sample_hash(path):
    before=identity(path)
    with tf.TiffFile(path) as doc:
        digest=sample_hash(rawpage(doc))
    require(before==identity(path),'校验期间成品发生变化')
    return before,digest

def verify(shell,jsr,stage,final,info,cached=None):
    with tf.TiffFile(shell) as df,tf.TiffFile(jsr) as jf,tf.TiffFile(stage) as sf,tf.TiffFile(final) as ff:
        a,b=rawpage(jf),rawpage(ff)
        require(a.shape==b.shape and a.dtype==b.dtype and a.photometric==b.photometric,'成品数阵结构改变')
        require(crop(a)==crop(b),'有效区或默认裁切变化')
        info['crop_verified']=True
        x,y=jf.pages[0].tags,ff.pages[0].tags
        require(y[50708].value==info['model'],'机型不一致')
        for k in (50730,50728):
            u,v=rational(x.get(k)),rational(y.get(k))
            if k==50730:u=u or (0,);v=v or (0,)
            require(len(u)==len(v) and all(abs(float(i-j))<=1e-6 for i,j in zip(u,v)),f'白平衡或基准曝光变化 {k}')
        require(int(x[274].value if 274 in x else 1)==int(y[274].value if 274 in y else 1),'方向变化')
        for k in (50714,50717):
            u=rational(a.tags.get(k)) or (0,);v=rational(b.tags.get(k)) or (0,)
            require(u==v or (set(u)==set(v) and len(set(u))==1),'黑白位变化')
        if 33422 in a.tags:
            require(a.tags[33422].value==b.tags[33422].value and a.tags[33421].value==b.tags[33421].value,'CFA 相位变化')
        for k in (50715,50716):
            require(rational(a.tags.get(k))==rational(b.tags.get(k)),'黑位增量变化')
        if len(set(rational(a.tags.get(50714))))>1:
            require(rational(a.tags.get(50713))==rational(b.tags.get(50713)),'分相黑位排列变化')
        info['levels_verified']=True
        for k in (50740,):
            tag=df.pages[0].tags.get(k)
            if tag:require(k in y and y[k].value==tag.value,'相机私有数据未完整保留')
        r=rawpage(sf).tags.get(51022)
        if r: require(51022 in b.tags and r.value==b.tags[51022].value,'镜头校正指令不一致')
        if 34665 in df.pages[0].tags:
            old=df.pages[0].tags[34665].value
            new=y[34665].value
            for key in ('DateTimeOriginal','LensModel','ExposureTime','FNumber','ISOSpeedRatings','PhotographicSensitivity','FocalLength'):
                if key in old:require(new.get(key)==old[key],f'拍摄信息变化 {key}')
            info['exif_verified']=True
        profile=sf.pages[0].tags
        for k in PROFILE & set(profile.keys()):
            require(k in y and np.array_equal(profile[k].value,y[k].value),f'相机配置变化 {k}')
        info['profile']=str(y[50936].value) if 50936 in y else 'embedded'
        info['profile_count']=len(PROFILE & set(profile.keys()))
        info['raw_digest']=51111 in y or 50972 in y
        require(info['raw_digest'],'缺少新数阵摘要')
        info['adc_noise']=51041 in y or 51041 in b.tags
        info['samples']=int(np.prod(a.shape))
        if cached is not None:
            require(cached[0]==identity(jsr),'编码期间成品发生变化')
            info['sha256']=cached[1]
        else:
            info['sha256']=sample_hash(a)
        require(info['sha256']==sample_hash(b),'TIFF 逐样本校验失败')
        info['preview_hw']=[list(q.shape[:2]) for q in [ff.pages[0],*(ff.pages[0].pages or [])] if q.is_reduced]
        require(len(info['preview_hw'])>=2,'缺少 ADC 预览')
    if info['kind']==32803:
        with rawpy.imread(str(final)) as lib:
            require(lib.raw_image.shape==tuple(info['hw']) and hashlib.sha256(lib.raw_image).hexdigest()==info['sha256'],'LibRaw 回读不一致')
        info['libraw_verified']=True
    return info

