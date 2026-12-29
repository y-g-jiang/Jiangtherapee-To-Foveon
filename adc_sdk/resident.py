"""Private local ADC 18.7 lab adapter. A single process, one ADC application context."""
import json, queue, sys, tempfile, threading
from pathlib import Path
import tifffile
from runtime_files import verify, PRIVATE
TEMP=Path('E:/Temp/bcm18')
try:
    import frida
except ModuleNotFoundError:
    sys.path.append('E:/Tools/frida-17.24.3')
    import frida
FORMATS=set('.dng .rw2 .cr2 .cr3 .nef .nrw .orf .arw .raf .pef .srw .3fr .iiq .raw .rwl .mrw .sr2 .erf'.split())

class ADCSession:
    """Serial. DNGs in the per-session work area are valid until close."""
    def __init__(self, *, linear=False, runtime=PRIVATE, audit=False):
        self.audit=audit
        self.resources=[]
        self.exe=verify(runtime)
        if TEMP.resolve(strict=True).drive.upper() not in ('E:','F:'):
            raise ValueError('invalid temporary storage')
        self.linear=linear
        self.seq=0
        self._state='new'
        self._lock=threading.RLock()
        self._messages=queue.Queue()
        self._ended=threading.Event()
        self.pid=None

    def _message(self,msg,data):
        if isinstance(msg.get('payload'),dict) and msg['payload'].get('event')=='resource':
            self.resources.append(msg['payload']['path'])
            return
        self._messages.put(msg.get('payload',msg))
    def _detached(self,reason,*args):
        self._ended.set()
        self._messages.put({'event':'detached','reason':reason})
    def _wait(self,expected,seconds):
        try:
            msg=self._messages.get(timeout=seconds)
        except queue.Empty:
            self._state='broken'
            raise TimeoutError(expected)
        if msg.get('event')!=expected or msg.get('pid')!=self.pid:
            self._state='broken'
            raise RuntimeError(msg)
        return msg

    def __enter__(self):
        if self._state!='new':
            raise RuntimeError('start once per session')
        self._tmp=tempfile.TemporaryDirectory(dir=TEMP,prefix='jsr-adc-worker-')
        self.root=Path(self._tmp.name)
        try:
            env={}
            for k in ('TEMP','TMP','APPDATA','LOCALAPPDATA','PROGRAMDATA'):
                (self.root/k).mkdir()
                env[k]=str(self.root/k)
            self._out=self.root/'out'
            self._out.mkdir()
            self._dev=frida.get_local_device()
            args=[str(self.exe),'-c','-p1']+(['-l'] if self.linear else [])+['-d',str(self._out)]
            self.pid=self._dev.spawn(args,cwd=str(self.root),env=env,stdio='pipe')
            self._session=self._dev.attach(self.pid)
            self._session.on('detached',self._detached)
            folders={26:env['APPDATA'],28:env['LOCALAPPDATA'],35:env['PROGRAMDATA']}
            code='const FOLDERS='+json.dumps(folders)+';\nconst OUT_DIR='+json.dumps(str(self._out))+';\n'+Path(__file__).with_suffix('.js').read_text(encoding='utf8')
            if self.audit:
                code+='\n'+Path(__file__).with_name('resources.js').read_text(encoding='utf8')
            self._script=self._session.create_script(code)
            self._script.on('message',self._message)
            self._script.load()
            self._dev.resume(self.pid)
            self.ready=self._wait('ready',30)
            self._state='ready'
            return self
        except BaseException:
            self.close()
            raise

    def convert(self, source, *, preview='standard', compressed=True, timeout=120):
        src=Path(source).resolve(strict=True)
        if not src.is_file() or src.suffix.lower() not in FORMATS or len(src.drive)!=2:
            raise ValueError('Not a supported local RAW/DNG')
        level={'none':'-p0','standard':'-p1','full':'-p2'}[preview]
        with self._lock:
            if self._state!='ready': raise RuntimeError('not ready')
            if list(self._out.iterdir()): raise RuntimeError('unclean output directory')
            self.seq+=1
            self._script.post({'type':'convert','payload':{'seq':self.seq,'file':str(src),
                         'options':['-c' if compressed else '-u',level]}})
            self.last=self._wait('result',timeout)
            if self.last['seq']!=self.seq or self.last['thread']!=self.ready['thread']:
                self._state='broken'
                raise RuntimeError('unexpected job identity')
            files=list(self._out.glob('*.dng'))
            if self.last['result']!=1 or len(files)!=1:
                raise ValueError('ADC did not produce exactly one DNG')
            with tifffile.TiffFile(files[0]) as tf:
                if 50706 not in tf.pages[0].tags: raise ValueError('no DNG version')
            dest=self.root/('result-%06d.dng'%self.seq)
            files[0].rename(dest)
            return dest

    def close(self):
        with self._lock:
            if self._state=='closed':return
            if self.pid is not None:
                if self._state=='ready' and not self._ended.is_set():
                    try:self._script.post({'type':'convert','payload':{'stop':True}})
                    except frida.InvalidOperationError:pass
                    self._ended.wait(8)
                if not self._ended.is_set():
                    try:self._dev.kill(self.pid)
                    except frida.ProcessNotFoundError:pass
                    self._ended.wait(2)
            self._state='closed'
            if hasattr(self,'_tmp'):self._tmp.cleanup()
    def __exit__(self,*args):self.close()
