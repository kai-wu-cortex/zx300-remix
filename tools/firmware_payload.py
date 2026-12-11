"""Build-only complete payloads; no device I/O, activation or mount commands.

Extraction uses at most one 8 MiB entry scratch file on /contents. The complete
archive is kept on internal storage, never materialized in recovery's /tmp.
The caller must perform device/interface/transaction admission before this code.
"""
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'installer'))
from first_install.archive import inspect, file_sha

CHUNK_SIZE = 8 * 1024 * 1024
MAX_ARCHIVE = 480 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_archive(bundle, output):
    """Validate the full allowlisted ZIP before producing a deterministic tar.gz."""
    bundle, output = Path(bundle), Path(output)
    if bundle.is_symlink() or not bundle.is_file():
        raise ValueError('Expected regular complete bundle')
    manifest = inspect(bundle)
    with output.open('xb') as raw:
        with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode='w|', format=tarfile.USTAR_FORMAT) as tar:
                def add(name, data, mode):
                    info = tarfile.TarInfo(name)
                    info.size, info.mode, info.mtime = len(data), mode, 0
                    info.uid = info.gid = 0
                    info.uname = info.gname = ''
                    tar.addfile(info, io.BytesIO(data))
                add('manifest.json', json.dumps(manifest, sort_keys=True,
                    separators=(',', ':')).encode(), 0o644)
                with zipfile.ZipFile(bundle) as source:
                    for name, spec in sorted(manifest['files'].items()):
                        data = source.read('payload/' + name)
                        if len(data) != spec['size'] or sha(data) != spec['sha256']:
                            raise ValueError('Bundle changed during archive creation')
                        add('payload/' + name, data, spec['mode'])
    if not 0 < output.stat().st_size <= MAX_ARCHIVE:
        raise ValueError('Archive exceeds bounded firmware capacity; retain partial evidence')
    return {'size': output.stat().st_size, 'sha256': file_sha(output),
            'unpacked_size': sum(s['size'] for s in manifest['files'].values()),
            'files': len(manifest['files'])}


def split_archive(path, *, chunk_size=CHUNK_SIZE):
    if type(chunk_size) is not int or not 4096 <= chunk_size <= CHUNK_SIZE or chunk_size % 4096:
        raise ValueError('Invalid chunk size')
    path = Path(path)
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= MAX_ARCHIVE:
        raise ValueError('Invalid archive size/type')
    chunks, rows, total, whole = [], [], 0, hashlib.sha256()
    with path.open('rb') as f:
        while data := f.read(chunk_size):
            total += len(data)
            if total > MAX_ARCHIVE or len(chunks) >= 62:
                raise ValueError('Too many firmware chunks')
            padded = (len(data) + 4095) // 4096 * 4096
            rows.append({'size': len(data), 'sha256': sha(data), 'padded_size': padded,
                         'padded_sha256': sha(data.ljust(padded, b'\0'))})
            chunks.append(data)
            whole.update(data)
    if total != path.stat().st_size:
        raise ValueError('Archive changed while reading')
    return chunks, {'size': total, 'sha256': whole.hexdigest(), 'chunks': rows}


def validate_spec(spec, first_index):
    def digest(value):
        if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
            raise ValueError('Invalid digest')
    if type(first_index) is not int or not 2 <= first_index <= 63:
        raise ValueError('Invalid first payload entry')
    rows = spec['chunks']
    if not isinstance(rows, list) or not 1 <= len(rows) <= 64 - first_index:
        raise ValueError('Invalid chunk count')
    digest(spec['sha256'])
    total = 0
    for row in rows:
        size, padded = row['size'], row['padded_size']
        if type(size) is not int or not 0 < size <= CHUNK_SIZE:
            raise ValueError('Invalid chunk length')
        if type(padded) is not int or padded != (size+4095)//4096*4096:
            raise ValueError('Invalid padding')
        digest(row['sha256']); digest(row['padded_sha256'])
        total += size
    if type(spec['size']) is not int or spec['size'] != total or total > MAX_ARCHIVE:
        raise ValueError('Inconsistent archive size')


def extract_script(spec, *, transaction, first_index):
    """Generate a fail-closed, fixed-path reconstruction snippet (not an installer)."""
    validate_spec(spec, first_index)
    if not re.fullmatch('/contents/RX[0-9a-f]{16}', transaction):
        raise ValueError('Invalid firmware transaction root')
    lines = ['#!/bin/sh', 'set -eu', 'B=/xbin/busybox', 'TX='+transaction,
             'UPG=/contents/NW_WM_FW.UPG',
             'test -d "$TX"', 'test ! -L "$TX"',
             'test -f "$UPG"', 'test ! -L "$UPG"',
             'test ! -e "$TX/payload.tar.gz"', 'test ! -L "$TX/payload.tar.gz"',
             'test ! -e "$TX/payload.part"', 'test ! -L "$TX/payload.part"',
             '(set -C; : > "$TX/payload.part")']
    for i, row in enumerate(spec['chunks']):
        name = f'$TX/c{i:02d}'
        lines += [f'test ! -e "{name}"', f'test ! -L "{name}"',
                  f'/bin/fwpchk -f "$UPG" -{first_index+i} "{name}"',
                  f'test -f "{name}"', f'test ! -L "{name}"',
                  f'test "$($B stat -c %s "{name}")" = {row["padded_size"]}',
                  f'test "$($B sha256sum "{name}" | $B cut -d " " -f1)" = {row["padded_sha256"]}',
                  f'$B head -c {row["size"]} "{name}" >> "$TX/payload.part"',
                  f'$B rm "{name}"']
    lines += [f'test "$($B stat -c %s "$TX/payload.part")" = {spec["size"]}',
              f'test "$($B sha256sum "$TX/payload.part" | $B cut -d " " -f1)" = {spec["sha256"]}',
              '$B sync', '$B mv "$TX/payload.part" "$TX/payload.tar.gz"', '$B sync']
    return '\n'.join(lines) + '\n'
