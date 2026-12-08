#!/usr/bin/env python3
"""Publish matching upstream source next to the offline binary installers."""
from pathlib import Path
import argparse
import io
import json
import sys
import tarfile
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'installer'))
from first_install.archive import download, file_sha
VERSION = '0.4.2'


def build(cache, out):
    out.mkdir(parents=True, exist_ok=True)
    for kind in ('runtime', 'wampy'):
        lock = json.loads((ROOT / ('installer/first_install/' + kind + '-sources.lock.json')).read_text())
        entries = []
        for item in lock:
            if kind == 'runtime':
                for name, spec in item['files'].items():
                    entries.append((item['directory'] + '/' + name, spec))
            else:
                entries.append((item['file'], {'url': 'https://codeload.github.com/' + item['repo'] + '/tar.gz/' + item['ref'], 'sha256': item['sha256']}))
        archive = out / ('zx300-remix-' + kind + '-sources-' + VERSION + '.tar.gz')
        with tarfile.open(archive, 'w:gz', compresslevel=1) as dst:
            for name, spec in entries:
                if name.startswith('/') or '..' in Path(name).parts: raise ValueError('Unsafe source path')
                local = cache / (kind + '-sources') / name
                if not local.is_file() or file_sha(local) != spec['sha256']:
                    local = download(spec['url'], spec['sha256'], cache / 'downloads')
                info = tarfile.TarInfo(name); info.size = local.stat().st_size; info.mode = 0o644
                with local.open('rb') as f: dst.addfile(info, f)
            data = (json.dumps(lock, indent=2) + '\n').encode()
            info = tarfile.TarInfo('sources.json'); info.size = len(data); info.mode = 0o644
            dst.addfile(info, io.BytesIO(data))
        print(archive, file_sha(archive), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / 'build/release-0.4.2')
    parser.add_argument('--out', type=Path, default=ROOT / 'dist' / VERSION)
    a = parser.parse_args(); build(a.cache, a.out)
