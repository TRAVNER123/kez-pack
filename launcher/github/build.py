"""Собирает dist/KezLauncher.exe. Запускать на Windows; обычно это делает GitHub Actions."""
import os
from pathlib import Path
import PyInstaller.__main__

R = Path(__file__).resolve().parents[2]
DATA = ['src/install.py', 'src/vpkread.py', 'largo/src/largo_install.py', 'yeti/src/yeti_install.py', 'launcher/build.json',
        *(p.relative_to(R).as_posix() for p in (R / 'launcher/img').iterdir() if p.suffix in ('.jpg', '.png'))]
# установщики подключаются по пути, поэтому их модули перечислены явно
HIDDEN = ('argparse', 'ctypes.wintypes', 'hashlib', 'importlib.util', 'shutil', 'tempfile', 'winreg', 'zlib', 'certifi')
os.chdir(R)
PyInstaller.__main__.run([
    'launcher/launcher.py', '--name=KezLauncher', '--onefile', '--windowed', '--noconfirm', '--clean', '--noupx',
    f'--icon={R / "launcher/img/kez-launcher.png"}', '--paths=launcher', '--specpath=work', '--workpath=work/pyinstaller',
    *(f'--add-data={R / p}{os.pathsep}{Path(p).parent.as_posix()}' for p in DATA), *(f'--hidden-import={m}' for m in HIDDEN)])
