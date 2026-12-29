from pathlib import Path
import subprocess,json,sys,os
import tifffile, numpy as np
from tempfile import TemporaryDirectory

def main():
    root=Path(__file__).resolve().parent
    fixture=json.loads((root/'result.json').read_text(encoding='utf8'))
    with TemporaryDirectory(dir='E:/Temp/bcm18',prefix='jsr-adc-pipe-test-') as temp:
        p=subprocess.Popen([sys.executable,'-B',str(root/'bridge.py')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
              creationflags=subprocess.CREATE_NO_WINDOW,encoding='utf8',env=dict(os.environ,TEMP=temp,TMP=temp))
        log=[]
        try:
            ready=json.loads(p.stdout.readline())
            print(ready,flush=True)
            def send(op,success=True,**kw):
                row=dict(id=len(log)+1,op=op,**kw)
                p.stdin.write(json.dumps(row)+'\n')
                p.stdin.flush()
                reply=json.loads(p.stdout.readline())
                assert reply['id']==row['id'] and reply['ok']==success,reply
                assert reply.get('pid',ready['pid'])==ready['pid']
                log.append(dict(op=op,id=reply['id'],success=success,job=reply.get('job')))
                return reply
            ref=send('reference',source=fixture['source'])
            a=send('decode',source=fixture['source'])
            assert a['info']['hw']==[4008,6008]
            bayer=np.load(a['path'],allow_pickle=False)
            crop=Path(temp)/'裁片 测试.npy'
            np.save(crop,bayer[:768,:1152],allow_pickle=False)
            bl=a['info']['tags']['50714']
            wl=a['info']['tags']['50717']
            cfa=''.join('RGB'[c] for c in a['info']['tags']['33422'])
            enc=send('encode',source=str(crop),reference=ref['handle'],cfa=cfa,black=bl[0]//bl[1],white=wl,
                     baseline=0,orientation=1,preview='full')
            dest=Path(temp)/'中文 成品.dng'
            send('save',handle=enc['handle'],destination=str(dest))
            send('save',False,handle=enc['handle'],destination=str(dest))
            with tifffile.TiffFile(dest) as f:
                assert np.array_equal(f.pages[0].pages[0].asarray(),bayer[:768,:1152])
            send('release',handle=a['handle'])
            assert not Path(a['path']).exists()
            img=send('preview',handle=enc['handle'])
            assert Path(img['path']).read_bytes()[:2]==b'\xff\xd8'
            redo=send('convert',source=str(dest),compressed=False,preview='none')
            assert redo['info']['images'][1]['compression']==1
            send('close')
            assert p.wait(timeout=25)==0
            assert not Path(ref['path']).exists()
            print(log,flush=True)
            (root/'bridge_result.json').write_text(json.dumps(dict(ready=ready,operations=log,clean_exit=True),indent=2),encoding='utf8')
        finally:
            p.stdin.close()
            if p.poll() is None:p.wait(timeout=25)
if __name__=='__main__':main()
