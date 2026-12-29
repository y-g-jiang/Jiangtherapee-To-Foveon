"""Metadata tests using 512x512 crops via the Classic DNG writer, no SR or preview quality test."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys, json
import tifffile as t
import numpy as np
import cv2,rawpy
from adc_backend import TEMP, convert
from check_s5ii import identity_only, compare_pixels, PROFILE

sys.path.insert(0,'E:/Workspaces/JSR_V19_2_1/classic-src')
import classic_io, classic_dng

REF = Path('E:/adc/ref/adc')
RAW = Path('E:/JOT-DPReview-Exposure-Ladder/raw')
LIST = Path('E:/adc/notes/first_frames.txt')

def survey():
    counts = {}
    for path in REF.glob('*.dng'):
        with t.TiffFile(path) as tf:
            tags = tf.pages[0].tags
            row = counts.setdefault(tags[271].value.strip(),dict(total=0,different=0))
            row['total']+=1
            row['different']+=int(tags[272].value.strip()!=tags[50708].value.strip())
    return counts

def extract(raw_path,out,hw):
    name=str(raw_path)
    shot=classic_io.exif(name)
    shot['path']=name
    with rawpy.imread(name) as r:
        idx,cfa=classic_io.phase_info(r)
        black,whites,spans=classic_io.sensor_levels(r,idx,name)
        wb=r.camera_whitebalance
        matrix=np.asarray(r.rgb_xyz_matrix[:3],float)
        vis=r.raw_image_visible
        h,w=hw
        y,x=((z-d)//4*2 for z,d in zip(vis.shape,hw))
        mosaic=vis[y:y+h,x:x+w].copy()
        meta=dict(black=black.tolist(),dng_white=int(np.max(whites)),
                  cfa=cfa,matrix=matrix.tolist(),neutral=[wb[1]/v for v in wb[:3]],
                  output_whitepoint={'encoding_gain':1.})
    # Bypass LCNN only in this process, keeping the real DNG metadata and CFA writer.
    ok,buf=cv2.imencode('.jpg',np.full((*mosaic.shape,3),128,np.uint8))
    assert ok
    with patch.object(classic_dng,'render',return_value=(buf.tobytes(),{})):
        classic_dng.write_dng(out,mosaic,meta,shot)

def inspect(stage,ref):
    with convert(stage,full_preview=True) as out,t.TiffFile(ref) as a,t.TiffFile(out) as b:
        left,right=a.pages[0].tags,b.pages[0].tags
        wanted=[k for k in PROFILE if k in left]
        mismatch=[left[k].name for k in wanted if k not in right or
                  left[k].dtype!=right[k].dtype or not np.array_equal(left[k].value,right[k].value)]
        readout=compare_pixels(stage,out)
        raw_b=b.pages[0].pages[0]
        with t.TiffFile(stage) as st:
            decoded_a=st.pages[0].pages[0].asarray()
        decoded_b=raw_b.asarray()
        with rawpy.imread(str(out)) as r:
            reader_differences=int(np.count_nonzero(r.raw_image!=decoded_b))
        return dict(profile=right[50936].value if 50936 in right else None,
                    n_reference_fields=len(wanted),different_or_missing=mismatch,
                    tile_hw=[raw_b.tilelength,raw_b.tilewidth],
                    tiff_changed=int(np.count_nonzero(decoded_a!=decoded_b)),
                    rawpy_vs_tiff_on_output=reader_differences,
                    rawpy_changed=readout['different'],same_levels_cfa_hw=readout['before']==readout['after'])

def check(name,hw):
    path=RAW/name
    ref=REF/path.with_suffix('.dng').name
    with TemporaryDirectory(dir=TEMP,prefix='jsr-adc-test-') as tmp:
        plain,identified=Path(tmp)/'plain.dng',Path(tmp)/'identified.dng'
        extract(path,plain,hw)
        identity_only(plain,ref,identified)
        with t.TiffFile(plain) as a,t.TiffFile(identified) as b:
            ids=[x.pages[0].tags[50708].value for x in [a,b]]
        row={'source':name,'names':ids,'hw':hw,'original':inspect(plain,ref)}
        row['id_only']=inspect(identified,ref) if ids[0]!=ids[1] else row['original']
        return row

if __name__=='__main__':
    names={int(a):b for a,b,*_ in [line.split('\t') for line in LIST.read_text(encoding='utf-8-sig').splitlines() if line]}
    out={'survey':survey(),'tests':[], 'libraw':list(rawpy.libraw_version),'rawpy':rawpy.__version__,'tifffile':t.__version__,
         'description':'Center crops of real RAWs. Classic 19.2.1 writer with neutral dummy JPEG. No SR. Match against archived ADC outputs.'}
    for index,hw in [(i,d) for d in ((512,512),(768,1152)) for i in (179,89,1,120,107,42,102)]:
        try:
            row=check(names[index],hw)
        except Exception as e:
            row={'source':names[index],'error':repr(e)}
        print(index,hw,row.get('id_only',row),flush=True)
        out['tests'].append(row)
    Path(__file__).with_name('crops.json').write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf8')
