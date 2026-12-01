# Build a directory bundle: Windows services need a stable winws.exe path.
from pathlib import Path
import ssl
root = Path(SPECPATH)
ssl_sidecar = Path(ssl.__file__).with_name('codex-rejected-cas.pem')
ssl_data = [(str(ssl_sidecar), '.')] if ssl_sidecar.is_file() else []
a = Analysis([str(root / 'main.py')], pathex=[str(root)],
             binaries=[], datas=[(str(root / 'assets'), 'assets'),
                                 (str(root / 'vendor'), 'vendor'),
                                 (str(root / 'LICENSE'), '.'),
                                 (str(root / 'LICENSES'), 'LICENSES'),
                                 (str(root / 'THIRD_PARTY.md'), '.')] + ssl_data,
             hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='KORSHUN ZAPRET', debug=False,
          bootloader_ignore_signals=False, strip=False, upx=False, console=False,
          icon=str(root / 'assets' / 'logo.ico'), version=str(root / 'windows-version.txt'),
          uac_admin=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='KORSHUN ZAPRET')
