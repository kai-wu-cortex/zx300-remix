"""Use only the release's private Python/ADB; self-test never talks to USB."""
from pathlib import Path
import argparse
import ctypes
import gzip
import hashlib
import importlib
import json
import lzma
import os
import ssl
import subprocess
import sys
import zipfile
from first_install.archive import file_sha

ROOT = Path(__file__).resolve().parents[1]


def verify(root):
    manifest = json.loads((root / 'runtime-manifest.json').read_text(encoding='utf-8'))
    if manifest.get('schema') != 1 or not manifest.get('files'):
        raise ValueError('Invalid bundled runtime manifest')
    for name, digest in manifest['files'].items():
        if name.startswith('/') or any(x in name for x in ('\\', ':')) or any(p in ('', '.', '..') for p in name.split('/')):
            raise ValueError('Unsafe package path')
        path = root / name
        if not path.is_file() or file_sha(path) != digest:
            raise ValueError('Missing or corrupt package file: ' + name)
    return manifest


def main():
    verify(ROOT)
    adb = ROOT / 'runtime/adb/adb.exe'
    # No PYTHONPATH, registry/site-packages or external ADB selection.
    if Path(sys.executable).resolve() != (ROOT / 'runtime/python/python.exe').resolve():
        raise ValueError('Run Install-Walkman-One.cmd from the complete bundled ZIP')
    if sys.argv[1:] == ['--self-test']:
        for module in ('setup_walkman_one', 'first_install.archive', 'first_install.layout', 'remix'):
            importlib.import_module(module)
        data = b'ZX300 embedded standard library test'
        assert lzma.decompress(lzma.compress(data)) == data
        assert gzip.decompress(gzip.compress(data)) == data
        ssl.create_default_context()
        version = subprocess.check_output([str(adb), 'version'], text=True, timeout=15)
        assert 'Android Debug Bridge' in version
        subprocess.run([sys.executable, '-I', str(ROOT / 'installer/setup_walkman_one.py'), '--help'], check=True, timeout=15, stdout=subprocess.DEVNULL)
        print('Bundled Python', sys.version.split()[0], '/', version.splitlines()[0])
        print('Runtime self-test PASS. No ADB server, USB commands or firmware writes.')
        return
    if '--adb' in sys.argv or any(a.startswith('--adb=') for a in sys.argv):
        raise ValueError('The bundled installer uses its own ADB')
    sys.argv = [str(ROOT / 'installer/setup_walkman_one.py'), '--adb', str(adb)] + sys.argv[1:]
    import setup_walkman_one
    setup_walkman_one.main()


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        print('Stopped:', exc, file=sys.stderr)
        sys.exit(1)
