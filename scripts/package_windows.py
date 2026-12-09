#!/usr/bin/env python3
"""Build the portable Windows installer from tracked source and pinned runtimes.

No device commands. Upstream downloads must pass their locked SHA256 before
extraction. Binaries are release assets, never tracked in the source repository.
"""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'installer'))
from first_install.archive import download, file_sha

sys.path.insert(0, str(ROOT / 'scripts'))
from offline_payload import stage_offline
from windows_gui import stage_gui
VERSION = '0.5.7'


def extract_runtime(archive, destination, selected=None):
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or sum(m.file_size for m in z.infolist()) > 256 * 1024 * 1024:
            raise ValueError('Duplicate or oversized runtime archive')
        members = selected or {name: name for name in names if not name.endswith('/')}
        for source, target in members.items():
            if not target or '/' in target or '\\' in target or ':' in target or target in ('.', '..'):
                raise ValueError('Runtime files must be flat regular files')
            m = z.getinfo(source)
            if m.is_dir() or (m.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('Unexpected runtime member type')
            destination.mkdir(parents=True, exist_ok=True)
            (destination / target).write_bytes(z.read(m))


def build(out, cache):
    out.mkdir(parents=True, exist_ok=True)
    lock = json.loads((ROOT / 'installer/windows/runtime.lock.json').read_text())
    archives = {key: download(s['url'], s['sha256'], cache) for key, s in lock.items() if key != 'schema'}
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    with tempfile.TemporaryDirectory(prefix='zx300-bundle-') as tmp:
        stage = Path(tmp)
        for name in filter(None, tracked):
            if name in ('Install-Walkman-One.cmd', 'README.md', 'Agent_Install_Gudie.md', 'LICENSE') or name.startswith(('installer/', 'docs/', 'LICENSES/')):
                source = ROOT / name
                if source.is_symlink():
                    raise ValueError('Source symlink refused')
                dest = stage / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest)
        stage_offline(stage)
        backup_lock = stage_gui(stage, cache)
        python = stage / 'runtime/python'
        extract_runtime(archives['python'], python)
        # Keep embedded isolation: no site initialization, user packages or CWD.
        (python / lock['python']['path_file']).write_text(lock['python']['stdlib'] + '\n.\n../../installer\n', encoding='ascii')
        extract_runtime(archives['adb'], stage / 'runtime/adb', {'platform-tools/' + n: n for n in lock['adb']['members']})
        for required in ('Install-Walkman-One.cmd', 'installer/bundled_entry.py', 'installer/windows/Start-Setup.ps1', 'runtime/python/LICENSE.txt', 'runtime/adb/NOTICE.txt', 'ZX300-Remix-Installer.exe', 'installer/windows_backend.py', 'installer/first_install/services.py', 'installer/remix_uninstall.py', 'installer/maintenance.py', 'installer/device_text.py', 'installer/first_install/recovery.py', 'installer/firmware.py', 'docs/SONY_202_PROVENANCE.md', 'docs/UNINSTALL.md', 'installer/bootstrap/run-stock.sh', 'LICENSES/WBRT.txt'):
            if not (stage / required).is_file():
                raise ValueError('Missing build input: ' + required + '; add new source files to git before packaging')
        manifest = {'schema': 1, 'version': VERSION, 'target': 'windows-x64',
                    'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                    'upstream': lock, 'backup_upstream': backup_lock,
                    'files': {p.relative_to(stage).as_posix(): file_sha(p) for p in sorted(stage.rglob('*')) if p.is_file()}}
        (stage / 'runtime-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        archive = out / ('zx300-remix-windows-x64-' + VERSION + '.zip')
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for p in sorted(stage.rglob('*')):
                if p.is_file():
                    m = zipfile.ZipInfo(p.relative_to(stage).as_posix(), date_time=(2026, 12, 7, 0, 0, 0))
                    m.create_system = 3
                    m.compress_type = zipfile.ZIP_DEFLATED
                    m.external_attr = 0o100644 << 16
                    z.writestr(m, p.read_bytes())
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None:
                raise ValueError('ZIP validation failed')
        (out / 'SHA256SUMS').write_text(file_sha(archive) + '  ' + archive.name + '\n', encoding='ascii')
        print(archive, archive.stat().st_size, 'bytes')
        return archive


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / 'dist' / VERSION)
    parser.add_argument('--cache', type=Path, default=ROOT / 'build/windows-runtime/cache')
    args = parser.parse_args()
    build(args.out, args.cache)
