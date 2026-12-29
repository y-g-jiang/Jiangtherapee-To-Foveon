"""JSR Classic Bayer adapter. All products are temporary until save_new()."""
import os, shutil, tempfile
from pathlib import Path
from fractions import Fraction
import numpy as np
import rawpy
import tifffile as tf
from resident import ADCSession

PROFILE=(50708,50721,50722,50727,50728,50778,50779,50932,50936,50937,50938,50939,50941,50942,50964,50965,50981,50982)
def _raw(tif):
    top=tif.pages[0]
    pages=[p for p in [top,*(top.pages or [])] if int(p.photometric)==32803 and not p.is_reduced]
    if len(pages)!=1: raise ValueError('Expected one CFA image')
    return pages[0]

def inspect(dng):
    with tf.TiffFile(dng) as f:
        tags=f.pages[0].tags
        return dict(make=tags[271].value,model=tags[272].value,identity=tags[50708].value,
                    profile=tags[50936].value if 50936 in tags else None,
                    profile_codes=[code for code in PROFILE if code in tags],
                    noise_profile=51041 in tags,private_data=50740 in tags,
                    images=[dict(hw=list(q.shape[:2]),kind=int(q.photometric),compression=int(q.compression),
                                  opcode3=51022 in q.tags) for q in [f.pages[0],*(f.pages[0].pages or [])]])

def read_tags(dng,codes=PROFILE):
    with tf.TiffFile(dng) as f:
        primary=f.pages[0].tags
        raw=_raw(f).tags
        return {n:(primary.get(n) or raw.get(n)).value for n in codes if n in primary or n in raw}

def read_bayer(dng):
    """Stored CFA codes, before linearization, cropping or black subtraction."""
    with tf.TiffFile(dng) as f:
        q=_raw(f)
        if tuple(q.tags[33421].value)!=(2,2) or sorted(q.tags[33422].value)!=[0,1,1,2]:
            raise ValueError('Expected a 2x2 RGB Bayer CFA')
        return q.asarray(maxworkers=4)

def read_jpeg(dng):
    with tf.TiffFile(dng) as f:
        candidates=[p for p in [f.pages[0],*(f.pages[0].pages or [])] if p.is_reduced and
                    int(p.compression)==7 and len(p.dataoffsets)==1 and int(p.photometric) in (2,6)]
        if not candidates:raise ValueError('No single-strip embedded JPEG')
        q=max(candidates,key=lambda p:p.imagewidth*p.imagelength)
        with Path(dng).open('rb') as stream:
            stream.seek(q.dataoffsets[0])
            data=stream.read(q.databytecounts[0])
            if not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):
                raise ValueError('Invalid preview')
            return data

def save_new(result,destination):
    """Publish one file on Windows only after it is complete, never overwrite."""
    dest=Path(destination)
    parent=dest.parent.resolve(strict=True)
    if parent.drive.upper() not in ('E:','F:') or dest.suffix.lower()!='.dng' or ':' in dest.name:
        raise ValueError('Use a new DNG in an existing E: or F: folder')
    final=parent/dest.name
    if os.name!='nt' or final.exists():raise FileExistsError(final)
    with tempfile.TemporaryDirectory(dir=parent,prefix='jsr-adc-save-') as tmp:
        stage=Path(tmp)/'new.dng'
        shutil.copyfile(result,stage)
        os.rename(stage,final)
    return final

def _verify(result,expected,cfa,black,white,exposure,identity,orientation):
    with tf.TiffFile(result) as f:
        tags=f.pages[0].tags
        mosaic=_raw(f)
        if tags[50708].value!=identity or bytes(mosaic.tags[33422].value)!=cfa:
            raise ValueError('CFA or model mismatch')
        actual=Fraction(*tags[50730].value) if 50730 in tags else 0
        if int(tags[274].value)!=orientation or abs(float(actual-exposure))>1e-6:
            raise ValueError('Orientation or baseline exposure changed')
        if not np.array_equal(mosaic.asarray(maxworkers=4),expected):
            raise ValueError('Stored samples changed')
    with result.open('rb') as stream,rawpy.imread(stream) as reader:
        if not np.array_equal(reader.raw_image,expected):
            raise ValueError('LibRaw readback failed')
        if reader.white_level!=white or list(reader.black_level_per_channel)!=list(black):
            raise ValueError('Unexpected level change')
    return result

class Converter(ADCSession):
    def reference(self,raw):
        return self.convert(raw,preview='none')

    def decode(self,raw):
        """ADC-domain samples and DNG tags, not JSR's per-original LibRaw levels."""
        dng=self.convert(raw,preview='none',compressed=False)
        try:
            return read_bayer(dng),read_tags(dng,(33421,33422,50713,50714,50717,50719,50720,50829,50712,50715,50716))
        finally:
            dng.unlink(missing_ok=True)

    def finish(self,jsr,reference,*,preview='full',compressed=True):
        """Only for a JSR Classic result paired with its own ADC reference."""
        if self.linear: raise ValueError('Bayer session required')
        src=Path(jsr).resolve(strict=True)
        ref=inspect(reference)
        with tf.TiffFile(src) as f:
            tags=f.pages[0].tags
            if not str(tags[305].value).startswith('JSR ') or any(k in tags for k in (50781,50972,51111)):
                raise ValueError('Use original JSR Classic output')
            if (tags[271].value,tags[272].value)!=(ref['make'],ref['model']):
                raise ValueError('Camera mismatch')
            cfa=bytes(_raw(f).tags[33422].value)
            exposure=Fraction(*tags[50730].value)
            orientation=int(tags[274].value)
        with src.open('rb') as stream,rawpy.imread(stream) as rd:
            black,white=rd.black_level_per_channel,rd.white_level
        with tempfile.TemporaryDirectory(dir=self.root) as t:
            stage=Path(t)/src.name
            shutil.copyfile(src,stage)
            with tf.TiffFile(stage,mode='r+b') as f:
                f.pages[0].tags[50708].overwrite(ref['identity'])
            final=self.convert(stage,preview=preview,compressed=compressed)
        return _verify(final,read_bayer(src),cfa,black,white,exposure,ref['identity'],orientation)

    def encode(self,bayer,reference,*,cfa,black,white,baseline,orientation,preview='full',compressed=True):
        """Build an ADC input from final JSR uint16 codes. Scalar BL/WL only."""
        if self.linear: raise ValueError('Bayer session required')
        a=np.asarray(bayer)
        if a.ndim!=2 or a.dtype!=np.uint16 or min(a.shape)<128 or any(n%2 for n in a.shape):
            raise ValueError('Use even uint16 Bayer dimensions >=128')
        if cfa not in ('RGGB','GRBG','GBRG','BGGR') or orientation not in range(1,9):
            raise ValueError('Unsupported CFA or orientation')
        if not (int(black)==black and int(white)==white and 0<=black<white<=65535):
            raise ValueError('Invalid scalar levels')
        pattern=bytes('RGB'.index(c) for c in cfa)
        ev=Fraction(str(baseline)).limit_denominator(1000000)
        with tf.TiffFile(reference) as f:
            rt=f.pages[0].tags
            identity=rt[50708].value
            if tuple(_raw(f).tags[33421].value)!=(2,2):
                raise ValueError('Expected a Bayer reference')
            meta=[]
            for n in (271,272,50706,50707,50708,50721,50722,50723,50724,50727,50728,50778,50779,50964,50965):
                if n not in rt:continue
                tag=rt[n]
                meta.append((n,int(tag.dtype),0 if int(tag.dtype)==2 else tag.count,tag.value,True))
        meta.extend([(274,3,1,int(orientation),True),(50730,10,1,(ev.numerator,ev.denominator),True)])
        rawtags=[(33421,3,2,(2,2),True),(33422,1,4,pattern,True),(50710,1,3,(0,1,2),True),
                 (50711,3,1,1,True),(50714,3,1,int(black),True),(50717,4,1,int(white),True)]
        # Small real luminance thumbnail only for the temporary IFD0. ADC renders the final previews.
        step=max(1,max(a.shape)//320)
        v=a[::2*step,::2*step].astype('f')
        thumb=np.repeat((255*np.clip((v-black)/(white-black),0,1)**(1/2.2)).astype('u1')[:,:,None],3,axis=2)
        with tempfile.TemporaryDirectory(dir=self.root) as td:
            stage=Path(td)/'jsr.dng'
            with tf.TiffWriter(stage,byteorder='<') as w:
                w.write(thumb,photometric='rgb',subfiletype=1,subifds=1,metadata=None,software='JSR Bayer lab',extratags=meta)
                w.write(a,photometric=32803,subfiletype=0,rowsperstrip=128,metadata=None,software=False,extratags=rawtags)
            final=self.convert(stage,preview=preview,compressed=compressed)
        return _verify(final,a,pattern,[black]*4,white,ev,identity,int(orientation))
