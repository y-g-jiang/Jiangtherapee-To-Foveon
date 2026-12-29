"""Local, fixed-fixture feasibility check only. No changes to JSR or input photos."""
import json, shutil
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from fractions import Fraction

import numpy as np
import rawpy
import tifffile as t
from adc_backend import ADC, TEMP, convert

REFERENCE = Path("D:/RAW_rack69/record_2614_P2630831.RW2")
SR = Path("E:/Workspaces/JSR_V19_2_1/verification/rack69/JSR_Classic2x_record_2614_P2630831_未去伪影.dng")
# Profile tags present in the ADC 18.7 rendering of this RW2, not a general camera DB.
PROFILE = (50708,50721,50722,50727,50728,50778,50779,50932,50936,50937,
           50938,50939,50941,50942,50964,50965,50981,50982)
JSR_FIELDS = (271,272,274,315,700,33432,33434,33437,34855,50706,50707,50730)
RAW_FIELDS = (33421,33422,50710,50711,50714,50717)

def digest(path):
    h = sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1<<20),b''):
            h.update(block)
    return h.hexdigest()

def tagcopy(tag):
    value = tag.value
    typ = int(tag.dtype)
    if typ == 2 and isinstance(value, str):
        value = value.encode('utf-8')
    if isinstance(value, np.ndarray):
        value = tuple(value.flatten().tolist())
    return (tag.code,typ,0 if typ==2 else tag.count,value,True)

def fields(path):
    with t.TiffFile(path) as tf:
        top = tf.pages[0]
        pages = [top, *(top.pages or [])]
        cfa, = [p for p in pages if int(p.photometric)==32803]
        tags = top.tags
        return dict(bytes=path.stat().st_size, camera=tags[50708].value,
            profile=tags[50936].value if 50936 in tags else None,
            baseline=str(Fraction(*tags[50730].value)),
            orientation=int(tags[274].value),cfa_hw=list(cfa.shape),
            compression=int(cfa.compression),preview_hw=[list(p.shape[:2]) for p in pages if p is not cfa],
            missing_profile_codes=[k for k in PROFILE if k not in tags],
            private_bytes=tags[50740].count if 50740 in tags else 0,
            opcode3_bytes=cfa.tags[51022].count if 51022 in cfa.tags else 0,
            noise_profile=51041 in tags or 51041 in cfa.tags,
            new_digest=51111 in tags,software=str(tags[305].value))

def levels(raw):
    return dict(white=raw.white_level,black=raw.black_level_per_channel,
                cfa=raw.raw_pattern.tolist(),visible_hw=list(raw.raw_image_visible.shape))

def compare_pixels(a,b):
    with a.open('rb') as f,b.open('rb') as g,rawpy.imread(f) as x,rawpy.imread(g) as y:
        u,v=x.raw_image,y.raw_image
        assert u.shape==v.shape and u.dtype==v.dtype==np.uint16
        return dict(before=levels(x),after=levels(y),samples=u.size,
            different=int(np.count_nonzero(u!=v)),max_delta=int(np.max(np.abs(u.astype('i4')-v))))

def make_stage(ref,dst):
    # Use JSR's JPEG and CFA in separate IFDs, with no stale RAW digest.
    with t.TiffFile(ref) as d,t.TiffFile(SR) as s:
        r=d.pages[0].tags
        j=s.pages[0].tags
        raw=s.pages[0].pages[0]
        assert r[50941].value==0 and all(r[n].value==j[n].value for n in (271,272,274,50728))
        assert d.pages[0].pages[0].tags[33422].value==raw.tags[33422].value
        assert tuple(2*x for x in d.pages[0].pages[0].shape)==raw.shape
        tags = [tagcopy(r[k]) for k in PROFILE]+[tagcopy(j[k]) for k in JSR_FIELDS]
        tags.append(tagcopy(j[50970]))
        rawtags = [tagcopy(raw.tags[k]) for k in RAW_FIELDS]
        thumb = s.pages[0]
        with SR.open('rb') as f:
            f.seek(thumb.dataoffsets[0])
            jpeg=f.read(thumb.databytecounts[0])
    with SR.open('rb') as stream,rawpy.imread(stream) as data:
        assert data.raw_image.shape==raw.shape
        with t.TiffWriter(dst,byteorder='<') as f:
            f.write(data=iter([jpeg]),shape=thumb.shape,dtype='uint8',photometric='ycbcr',
                    compression=7,rowsperstrip=thumb.shape[0],subsampling=(1,1),
                    subfiletype=1,subifds=1,metadata=None,
                    software='JSR V19.2.1 - ADC roundtrip test',extratags=tags)
            f.write(data.raw_image,photometric=32803,metadata=None,rowsperstrip=128,
                    subfiletype=0,software=False,extratags=rawtags)

def check_profile(a,b):
    result={}
    with t.TiffFile(a) as orig,t.TiffFile(b) as out:
        for k in PROFILE:
            x=orig.pages[0].tags[k]
            y=out.pages[0].tags.get(k)
            result[x.name]=bool(y is not None and x.dtype==y.dtype and
                                x.count==y.count and np.array_equal(x.value,y.value))
    return result

def identity_only(original, reference_dng, stage):
    """Only operate on a new temporary copy of a JSR Classic Bayer DNG."""
    if stage.resolve().parent.parent != TEMP.resolve() or stage.exists():
        raise ValueError('Expected a new file in an isolated scratch folder')
    with t.TiffFile(reference_dng) as ref, t.TiffFile(original) as base:
        camera=ref.pages[0].tags[50708].value
        tags=base.pages[0].tags
        if not tags[305].value.startswith('JSR ') or 50781 in tags or 51111 in tags:
            raise ValueError('Expected a JSR test file without cached camera identity or digest')
    with original.open('rb') as src,stage.open('xb') as out:
        shutil.copyfileobj(src,out)
    with t.TiffFile(stage,mode='r+b') as tmp:
        tmp.pages[0].tags[50708].overwrite(camera)
    with t.TiffFile(original) as base, t.TiffFile(stage) as test:
        for pa,pb in zip([base.pages[0],*base.pages[0].pages],[test.pages[0],*test.pages[0].pages],strict=True):
            assert set(pa.tags.keys())==set(pb.tags.keys())
            for key in pa.tags.keys():
                if key!=50708:
                    assert np.array_equal(pa.tags[key].value,pb.tags[key].value),key
        assert test.pages[0].tags[50708].value==camera

def noise_equal(a,b):
    with t.TiffFile(a) as src, t.TiffFile(b) as dst:
        x,y=src.pages[0].tags.get(51041),dst.pages[0].tags.get(51041)
        return bool(x and y and np.array_equal(x.value,y.value))

def verify_tiff(jsr,adc):
    with t.TiffFile(jsr) as a,t.TiffFile(adc) as b:
        original=a.pages[0].pages[0].asarray(maxworkers=4)
        result=b.pages[0].pages[0].asarray(maxworkers=4)
        assert original.shape==result.shape
        with adc.open('rb') as data,rawpy.imread(data) as r:
            return dict(different=int(np.count_nonzero(original!=result)),
                        rawpy_vs_tiff=int(np.count_nonzero(result!=r.raw_image)),
                        samples=int(result.size))

def run():
    report=dict(adc_sha256=digest(ADC),libraw=list(rawpy.libraw_version),
                source=str(REFERENCE),source_sha256=digest(REFERENCE),
                jsr=str(SR),jsr_sha256=digest(SR),jsr_input=fields(SR))
    start=perf_counter()
    with convert(REFERENCE) as ref:
        report['ref_seconds']=round(perf_counter()-start,3)
        report['ref_adc']=fields(ref)
        report['rw2_vs_adc']=compare_pixels(REFERENCE,ref)
        print('RW2',report['rw2_vs_adc'],flush=True)
        with TemporaryDirectory(dir=TEMP,prefix="jsr-adc-stage-") as temp:
            for key,source in [('direct',SR),('id_only',Path(temp)/SR.name),('with_profile',Path(temp)/'stage.dng')]:
                if key=='id_only':
                    identity_only(SR,ref,source)
                if key=='with_profile':
                    make_stage(ref,source)
                before=fields(source)
                start=perf_counter()
                with convert(source,full_preview=True) as final:
                    row=report[key]=dict(adc_seconds=round(perf_counter()-start,3),input=before,
                        same_noise_as_ref=noise_equal(ref,final),
                        dng=fields(final),vs_jsr=compare_pixels(SR,final),
                        same_as_ref=check_profile(ref,final))
                    if key=='id_only':
                        row['tiff']=verify_tiff(SR,final)
                        assert row['tiff']['different']==row['tiff']['rawpy_vs_tiff']==0
                    print(key,row,flush=True)
                if source!=SR:
                    source.unlink()
    for key in ('direct','id_only','with_profile'):
        row=report[key]
        check=row['vs_jsr']
        assert check['different']==0 and check['before']==check['after']
        assert all(row['dng'][f]==report['jsr_input'][f] for f in ('baseline','orientation','cfa_hw'))
        assert row['dng']['cfa_hw'] in row['dng']['preview_hw']
    assert all(report['with_profile']['same_as_ref'].values())
    assert all(report['id_only']['same_as_ref'].values())
    assert digest(SR)==report['jsr_sha256'] and digest(REFERENCE)==report['source_sha256']
    Path(__file__).with_name("result.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')

if __name__=='__main__':
    run()
