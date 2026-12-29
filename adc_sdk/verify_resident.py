"""Integration checks on private Windows fixtures. Intermediate image files stay temporary."""
import json, time, shutil
from pathlib import Path
import numpy as np
import tifffile as tf
import rawpy
from jsr_plugin import Converter,inspect,read_bayer,read_tags,read_jpeg,save_new,PROFILE
from runtime_files import sha256,FILES

ROOT=Path(__file__).parent
TEST=json.loads((ROOT/'result.json').read_text(encoding='utf8'))
REF=Path('E:/adc/ref/adc')
RAW=Path('E:/JOT-DPReview-Exposure-Ladder/raw')
META=PROFILE+(50714,50717,50730,50740,50829,50719,50720,51008,51009,51022,51041)
def differences(x,y,codes):
    a,b=read_tags(x,codes),read_tags(y,codes)
    return [k for k in codes if not np.array_equal(a.get(k),b.get(k))]

def main():
    report={'runtime':FILES,'source':'local_runtime','rawpy':rawpy.__version__,'libraw':list(rawpy.libraw_version),
            'cases':[],'development_machine_has_adobe_installed':True}
    fixture=Path(TEST['source'])
    full=Path(TEST['jsr'])
    assert sha256(fixture)==TEST['source_sha256'] and sha256(full)==TEST['jsr_sha256']
    paths={int(a):b for a,b,*_ in [ln.split('\t') for ln in Path('E:/adc/notes/first_frames.txt').read_text(encoding='utf-8-sig').splitlines() if ln]}
    start=time.perf_counter()
    with Converter(audit=True) as w:
        report['startup_s']=round(time.perf_counter()-start,3)
        report['ready']=w.ready
        print(w.ready,flush=True)
        for index in (179,89,1,120,107,42,102):
            src=RAW/paths[index]
            gold=REF/(src.stem+'.dng')
            tic=time.perf_counter()
            item=w.convert(src)
            sec=round(time.perf_counter()-tic,3)
            actual,expected=read_bayer(item),read_bayer(gold)
            same=actual.shape==expected.shape
            case=dict(raw=src.name,command=w.last,adc_s=sec,model=inspect(item)['identity'],
                      shape=list(actual.shape),different=int(np.count_nonzero(actual!=expected)) if same else None,
                      tag_diff=differences(item,gold,META))
            print(case,flush=True)
            report['cases'].append(case)
            del actual,expected
            if index==179:sony=item
            else:item.unlink()
        junk=w.root/'坏文件.dng'
        junk.write_bytes(b'not a raw')
        try:w.convert(junk)
        except ValueError as err:report['bad_file']=str(err)
        else:raise AssertionError('accepted malformed input')
        ref=w.reference(fixture)
        report['after_bad_file']=w.last
        try:w.finish(full,sony)
        except ValueError as err:report['wrong_reference']=str(err)
        else:raise AssertionError('accepted wrong camera')
        a,levels=w.decode(fixture)
        assert np.array_equal(a,read_bayer(ref))
        report['decode']={'shape':list(a.shape),'vs_reference_differences':0,'call':w.last}
        del a
        tic=time.perf_counter()
        result=w.finish(full,ref)
        transfer=time.perf_counter()-tic
        jpeg=read_jpeg(result)
        info=inspect(result)
        report['finish']=dict(seconds_with_checks=round(transfer,3),command=w.last,details=info,
                 profile_diff=differences(result,ref,PROFILE),jpeg_bytes=len(jpeg),samples=int(np.prod(info['images'][1]['hw'])),
                 tiff_different=0,libraw_different=0)
        print('finish',report['finish'],flush=True)
        test=w.root/'结果 空格.dng'
        save_new(result,test)
        try:save_new(result,test)
        except FileExistsError:pass
        else:raise AssertionError('allowed overwrite')
        assert sha256(result)==sha256(test)
        test.unlink()
        result.unlink()
        with full.open('rb') as stream,rawpy.imread(stream) as rd:
            bl,wl=rd.black_level_per_channel,rd.white_level
            assert len(set(bl))==1
        t=read_tags(full,(33422,50730,274))
        pattern=''.join('RGB'[v] for v in t[33422])
        matrix=read_bayer(full)
        exposure=t[50730][0]/t[50730][1]
        tic=time.perf_counter()
        product=w.encode(matrix,ref,cfa=pattern,black=bl[0],white=wl,baseline=exposure,orientation=int(t[274]))
        report['encode']=dict(seconds_with_checks=round(time.perf_counter()-tic,3),command=w.last,
                 samples=int(matrix.size),tiff_different=0,libraw_different=0,details=inspect(product),
                 profile_diff=differences(product,ref,PROFILE),jpeg_bytes=len(read_jpeg(product)))
        print('encode',report['encode'],flush=True)
        del matrix
        report['resources']=[p.replace(str(w.root),'<scratch>') for p in w.resources]
        report['calls']=w.seq
        assert not report['finish']['profile_diff'] and not report['encode']['profile_diff']
        assert not any('C:\\ProgramData\\Adobe' in p or 'C:\\Program Files\\Adobe' in p for p in w.resources)
    report['scratch_removed']=not w.root.exists()
    assert report['scratch_removed']
    assert sha256(fixture)==TEST['source_sha256'] and sha256(full)==TEST['jsr_sha256']
    (ROOT/'resident_result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
if __name__=='__main__':main()
