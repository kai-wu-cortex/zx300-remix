#!/usr/bin/env python3
"""Build the portable Python CLI installer/docs without runtime or user state."""
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.4.0'
out = ROOT / 'dist' / VERSION
out.mkdir(parents=True, exist_ok=True)
names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
target = out / ('zx300-remix-tools-' + VERSION + '.zip')
with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for name in sorted(filter(None, names)):
        if name in ('README.md', 'Agent_Install_Gudie.md', 'LICENSE') or name.startswith(('installer/', 'docs/', 'LICENSES/')):
            path = ROOT / name
            if path.is_symlink():
                raise ValueError('Unexpected source symlink')
            z.write(path, name)
with zipfile.ZipFile(target) as z:
    if z.testzip() is not None:
        raise ValueError('Corrupt tools archive')
print(target)
