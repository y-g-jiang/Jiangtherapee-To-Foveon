"""Use a local, unmodified 18.7 runtime for private testing. No network or installation."""
from pathlib import Path
import hashlib, shutil
PRIVATE = Path(__file__).resolve().parent / 'local_runtime'
NAME='Adobe DNG Converter.exe'
FILES={NAME:'6fd0af0d40e72ab634460fd00085a035ae7d5048bc69fbd19ae926c7e904e8a1',
       'adobe_c2pa.dll':'5fc07929d02848b2de5e7b6b4086bdcc4f2e595460900c31e3d27721ea73dc6c',
       'vcruntime140.dll':'5e197a086b6a7711baa09afe4ea7c68f0e777b2ff33f1df25a21f375b7d9693a',
       'vcruntime140_1.dll':'7b8f70dd3bdae110e61823d1ca6fd8955a5617119f5405cdd6b14cad3656dfc7'}

def sha256(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):
            h.update(b)
    return h.hexdigest()

def verify(directory):
    folder=Path(directory).resolve(strict=True)
    for name,expected in FILES.items():
        p=folder/name
        if not p.is_file() or p.resolve()!=p or sha256(p)!=expected:
            raise ValueError('Missing or incompatible ADC 18.7 runtime file: '+name)
    return folder/NAME

def prepare(directory):
    verify(directory)
    if PRIVATE.resolve().drive.upper() not in ('E:','F:'):
        raise ValueError('Expected E: or F:')
    PRIVATE.mkdir(exist_ok=True)
    for name in FILES:
        dest=PRIVATE/name
        if not dest.exists():
            with (Path(directory)/name).open('rb') as src,dest.open('xb') as out:
                shutil.copyfileobj(src,out,1<<20)
    return verify(PRIVATE)

if __name__=='__main__':
    import sys
    print(prepare(sys.argv[1]))
