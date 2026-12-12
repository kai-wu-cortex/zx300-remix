"""Read release payloads locally. Packaged installers never fall back to HTTP."""
from pathlib import Path
import json
import os
import shutil

ROOT = Path(__file__).resolve().parents[2]


def enabled():
    return (ROOT / 'offline').exists() or (ROOT / 'installer/offline-required').exists()


def index():
    try:
        value = json.loads((ROOT / 'offline/manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError('Offline payload missing or damaged. Extract the complete release ZIP again; keep setup journals and backups.') from exc
    if value.get('schema') != 1 or not value.get('files'):
        raise ValueError('Invalid offline payload index')
    return value


def checked(name, digest):
    from .archive import file_sha
    if not name or '\\' in name or ':' in name or name.startswith('/') or any(p in ('', '.', '..') for p in name.split('/')):
        raise ValueError('Unsafe offline path')
    path = ROOT / 'offline' / name
    try:
        path.resolve().relative_to((ROOT / 'offline').resolve())
    except ValueError:
        raise ValueError('Offline path escapes package')
    if not path.is_file() or path.is_symlink() or file_sha(path) != digest:
        raise ValueError('Missing or corrupt offline dependency: ' + name + '. Extract the complete release ZIP again; no network fallback.')
    return path


def dependency(digest):
    for name, actual in index()['files'].items():
        if actual == digest:
            return checked(name, digest)
    raise ValueError('Dependency is not bundled in this release: ' + digest + '; no network fallback.')


def prepare_full(directory, core_digest):
    from .archive import inspect, file_sha
    meta = index()
    name = 'zx300-remix-full.zip'
    source = checked(name, meta['files'][name])
    expected = inspect(source)
    runtime = json.loads((ROOT / 'installer/first_install/runtime.lock.json').read_text())
    if expected.get('source_core_sha256') != core_digest or expected.get('runtime') != runtime:
        raise ValueError('Offline package does not match this installer core/runtime')
    directory = Path(directory); directory.mkdir(parents=True, exist_ok=True)
    target = directory / ('zx300-remix-full-' + core_digest + '.zip')
    if target.exists():
        # Old ZIP timestamps/compression may differ. Preserve bytes bound to a
        # previous transaction, but require identical validated payloads.
        if inspect(target) != expected:
            raise ValueError('Existing complete package differs; preserve it and the transaction for recovery')
    else:
        part = target.with_suffix('.partial')
        try:
            shutil.copyfile(source, part)
            if file_sha(part) != meta['files'][name]:
                raise ValueError('Offline payload copy failed verification')
            os.replace(part, target)
        finally:
            if part.exists(): part.unlink()
    return target
