#!/usr/bin/env python3
"""Build the portable Python CLI installer/docs without runtime or user state."""
from pathlib import Path
import hashlib
import json
import sys
import subprocess
import zipfile
import tempfile
from offline_payload import stage_offline

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.5.7'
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
with tempfile.TemporaryDirectory(prefix='zx300-tools-offline-') as tmp:
    stage = Path(tmp); stage_offline(stage)
    with zipfile.ZipFile(target, 'a', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in sorted(stage.rglob('*')):
            if path.is_file(): z.write(path, path.relative_to(stage).as_posix())
with zipfile.ZipFile(target, 'a', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    manifest = {'schema': 1, 'version': VERSION,
                'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                'files': {name: hashlib.sha256(z.read(name)).hexdigest() for name in z.namelist()}}
    for required in ('installer/first_install/services.py', 'installer/device_text.py', 'installer/first_install/recovery.py'):
        if required not in manifest['files']: raise ValueError('Missing tracked source: ' + required)
    z.writestr('tools-manifest.json', json.dumps(manifest, indent=2) + '\n')
with zipfile.ZipFile(target) as z:
    if z.testzip() is not None:
        raise ValueError('Corrupt tools archive')
    with tempfile.TemporaryDirectory(prefix='zx300-tools-test-') as tmp:
        z.extractall(tmp)  # This archive was just built from tracked/locked inputs.
        subprocess.run([sys.executable, '-B', str(Path(tmp)/'installer/offline_self_test.py')], check=True)
h = hashlib.sha256()
with target.open('rb') as f:
    for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
(out/'SHA256SUMS').write_text(h.hexdigest()+'  '+target.name+'\n', encoding='ascii')
print(target)
