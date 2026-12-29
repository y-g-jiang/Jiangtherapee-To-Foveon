"""Run the fixed local regression and clean up the instrumentation runtime's unpacked files."""
import os,sys,subprocess,tempfile
from pathlib import Path
if __name__=='__main__':
    root=Path('E:/Temp/bcm18').resolve(strict=True)
    if root.drive.upper() not in ('E:','F:'):raise ValueError('Unexpected temporary drive')
    with tempfile.TemporaryDirectory(dir=root,prefix='jsr-adc-validation-') as folder:
        env=dict(os.environ,TEMP=folder,TMP=folder,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='4',PYTHONUTF8='1')
        subprocess.run([sys.executable,'-B',str(Path(__file__).with_name('verify_resident.py'))],
                       env=env,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
