"""Private JSON-lines adapter. Pipe stdin/stdout from JSR. No network service."""
import json, os, sys, tempfile
from pathlib import Path

def serve(worker):
    from jsr_plugin import inspect,read_tags,read_jpeg,save_new
    import numpy as np
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8')
    def emit(**fields):
        print(json.dumps(fields,ensure_ascii=False,allow_nan=False),flush=True)
    objects={}
    counter=0
    emit(ready=True,pid=worker.pid,linear=worker.linear)
    for line in sys.stdin:
        rid=None
        try:
            req=json.loads(line)
            rid=req.get('id')
            op=req['op']
            if op=='close':
                emit(id=rid,ok=True)
                break
            if op=='release':
                p=objects[req['handle']]
                p.unlink()
                del objects[req['handle']]
                emit(id=rid,ok=True)
                continue
            if op=='save':
                p=objects[req['handle']]
                if p.suffix!='.dng':raise ValueError('save accepts a DNG')
                saved=save_new(p,req['destination'])
                emit(id=rid,ok=True,path=str(saved))
                continue
            if len(objects)>=8:raise ValueError('release unused temporary handles first')
            counter+=1
            opt=dict(preview=req.get('preview','standard'),compressed=req.get('compressed',True))
            extra={}
            if op=='convert':
                p=worker.convert(req['source'],**opt)
            elif op=='reference':
                p=worker.reference(req['source'])
            elif op=='decode':
                image,tags=worker.decode(req['source'])
                p=worker.root/f'bayer-{counter}.npy'
                np.save(p,image,allow_pickle=False)
                extra=dict(hw=list(image.shape),dtype=str(image.dtype),
                           tags={k:(list(v) if isinstance(v,bytes) else v) for k,v in tags.items()})
                del image
            elif op=='encode':
                image=np.load(req['source'],allow_pickle=False,mmap_mode='r')
                try:
                    p=worker.encode(image,objects[req['reference']],cfa=req['cfa'],black=req['black'],
                          white=req['white'],baseline=req['baseline'],orientation=req['orientation'],**opt)
                finally:del image
            elif op=='finish':
                p=worker.finish(req['source'],objects[req['reference']],**opt)
            elif op=='preview':
                p=worker.root/f'preview-{counter}.jpg'
                p.write_bytes(read_jpeg(objects[req['handle']]))
            else:raise ValueError('unsupported operation')
            if p.suffix=='.dng':
                extra=inspect(p)
            objects[counter]=p
            emit(id=rid,ok=True,handle=counter,path=str(p),info=extra,pid=worker.pid,job=worker.seq)
        except Exception as exc:
            emit(id=rid,ok=False,error=str(exc)[:500])
            if worker._state!='ready':break

def main():
    root=Path('E:/Temp/bcm18').resolve(strict=True)
    if root.drive.upper() not in ('E:','F:'):raise ValueError('Unexpected temporary drive')
    with tempfile.TemporaryDirectory(dir=root,prefix='jsr-adc-bridge-') as temp:
        os.environ.update(TEMP=temp,TMP=temp)
        from jsr_plugin import Converter
        import frida
        try:
            with Converter(linear='--linear' in sys.argv) as worker:
                serve(worker)
        finally:
            frida.shutdown()

if __name__=='__main__':main()
