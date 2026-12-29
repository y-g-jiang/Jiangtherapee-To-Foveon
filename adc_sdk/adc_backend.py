"""Windows test adapter. The ADC output is private to the context."""
import os
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

ADC = Path("C:/Program Files/Adobe/Adobe DNG Converter/Adobe DNG Converter.exe")
TEMP = Path("E:/Temp/bcm18")

@contextmanager
def convert(source, full_preview=False, timeout=120, *, preview=None, compressed=True, linear=False):
    if preview is None:
        preview = 'full' if full_preview else 'standard'
    flag = {'none':'-p0','standard':'-p1','full':'-p2'}[preview]
    source = Path(source).resolve(strict=True)
    if not source.is_file() or not ADC.is_file():
        raise FileNotFoundError("Missing input or Adobe DNG Converter")
    scratch = TEMP.resolve(strict=True)
    if scratch.drive.upper() not in ("E:", "F:"):
        raise ValueError("Scratch drive must be E: or F:")
    with tempfile.TemporaryDirectory(dir=scratch, prefix="jsr-adc-") as tmp:
        base = Path(tmp)
        out = base / "out"
        out.mkdir()
        env = os.environ.copy()
        for key in ("TEMP", "TMP", "APPDATA", "LOCALAPPDATA"):
            folder = base / key
            folder.mkdir()
            env[key] = str(folder)
        options = ["-c" if compressed else "-u", flag]
        if linear:
            options.append("-l")
        options += ["-d", str(out)]
        result = subprocess.run([str(ADC), *options, str(source)], env=env,
            cwd=base, creationflags=subprocess.CREATE_NO_WINDOW, timeout=timeout,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        files = list(out.glob("*.dng"))
        if result.returncode or len(files) != 1 or not files[0].stat().st_size:
            raise RuntimeError((result.returncode, len(files), result.stderr[-1024:]))
        import tifffile
        with tifffile.TiffFile(files[0]) as tf:
            if 50706 not in tf.pages[0].tags:
                raise RuntimeError('No DNGVersion in ADC output')
        yield files[0]
