"""End-to-end checks. Only the compact audit stays on disk."""
from pathlib import Path
import os,sys,json,tempfile,time,traceback,hashlib
import jtf,raw_io as io,pipeline as pp
from types import SimpleNamespace

BASE=Path(__file__).resolve().parent
D=Path('E:/UserData/bcm18/Downloads')
samples=['50c3*.cr2','DP1M_CAMF.dng','f271*.raf','d408*.arw','P2654496.RW2','894*.cr3','_9230059.ORF','_DSC7899.NEF','JCam_20261226*.dng','IMG_202609*.dng','5384*XD3.dng','e3c*.cr2','IMG202612*.dng','JCam_N7V5_20261226*.dng','d17*.x3f']

def run(patterns,output):
    jtf.io=io
    jtf.SPEC,jtf.STAGES,jtf.PRESETS,jtf.settings=pp.SPEC,pp.STAGES,pp.PRESETS,pp.settings
    old=sys.argv
    try:
        sys.argv=['jtf','example.raw','--quiet']
        arg=jtf.parse()
    finally:sys.argv=old
    assert arg.preset=='dp1m' and arg.params['spp_color']==arg.params['spp_tone']==1 and arg.decode=='adc'
    assert not arg.tiff and not arg.jpeg and not arg.report
    engine=pp.Engine(0)
    audit={'device':engine.name,'config':jtf.config(arg),'cases':[]}
    with io.session(True) as adc:
        for pat in patterns:
            path=next((BASE/'examples' if pat=='DP1M_CAMF.dng' else D).glob(pat))
            case={'file':path.name,'ok':False}
            print('start',path.name,flush=True)
            inputs=None
            try:
                with tempfile.TemporaryDirectory(dir=jtf.TMPROOT,prefix='jtf-check-') as d:
                    out=Path(d)/'demo.dng'
                    inputs=jtf.prepare(arg,path,adc)
                    m=inputs[1]
                    case.update(model=m['model'],matrix=m['calibration'],decoder=m['decode'])
                    meta=jtf.render(arg,path,out,adc,engine,inputs,Path(d))
                    res=meta['result']
                    assert list(Path(d).iterdir())==[out] and res['libraw_equal'] and res['linear_raw']==34892
                    assert 'grade_merrill' in meta['compute']['passes']
                    case.update(res,mode=meta['compute']['color']['camera_mode'],single_file=True)
                    if pat=='50c3*.cr2':
                        ref=json.loads((BASE/'examples/5DII_DP1M_Color.jtf.json').read_text(encoding='utf8'))
                        assert case['pixel_sha256']==ref['result']['pixel_sha256']
                        case['matches_calibrated_example']=True
                    case['ok']=True
                    print('OK',case['model'],case['matrix'],case['shape'],flush=True)
            except Exception:
                case['error']=traceback.format_exc()
                print(case['error'],flush=True)
            finally:
                if inputs and inputs[2]:inputs[2].unlink(missing_ok=True)
                del inputs
                audit['cases'].append(case)
                audit['passed']=sum(c['ok'] for c in audit['cases'])
                output.write_text(json.dumps(audit,indent=2,ensure_ascii=False),encoding='utf8')
    print('passed',audit['passed'],'/',len(audit['cases']),flush=True)
    assert audit['passed']==len(audit['cases'])

if __name__=='__main__':
    try:
        run(sys.argv[1:] or samples,jtf.local(BASE/'verification'/('adc-subset.json' if sys.argv[1:] else 'adc-coverage.json')))
    finally:
        if 'frida' in sys.modules:sys.modules['frida'].shutdown()