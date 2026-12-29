from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from hashlib import sha256
import sys,os
sys.path.insert(0,'E:/Tools/frida-17.24.3')
import frida
from adc_backend import ADC, TEMP
EXPECTED='6fd0af0d40e72ab634460fd00085a035ae7d5048bc69fbd19ae926c7e904e8a1'
sample=Path('D:/RAW_rack69/record_2614_P2630831.RW2')
def trace():
    with ADC.open('rb') as stream:
        if sha256(stream.read()).hexdigest()!=EXPECTED: raise ValueError('ADC version mismatch')
    with TemporaryDirectory(prefix='jsr-adc-probe-',dir=TEMP) as folder:
        base=Path(folder)
        env={}
        for key in ['TEMP','TMP','APPDATA','LOCALAPPDATA']:
            (base/key).mkdir()
            env[key]=str(base/key)
        out=base/'converted'
        out.mkdir()
        source=sample
        dev=frida.get_local_device()
        pid=dev.spawn([str(ADC),'-c','-p1','-d',str(out),str(source)],cwd=folder,env=env,stdio='pipe')
        done=Event()
        try:
            session=dev.attach(pid)
            session.on('detached',lambda *_:done.set())
            program=session.create_script(Path('diagnose.js').read_text(encoding='utf8'))
            program.on('message',lambda m,b:print(m.get('payload',m),flush=True))
            program.load()
            dev.resume(pid)
            if not done.wait(50):raise TimeoutError('ADC')
            print([(p.name,p.stat().st_size) for p in out.glob('*.dng')])
        finally:
            if not done.is_set():
                try:dev.kill(pid)
                except frida.ProcessNotFoundError:pass
if __name__=='__main__':trace()
