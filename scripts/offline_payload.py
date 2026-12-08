"""Build-time downloads only: stage a fully assembled, hash-checked release."""
from pathlib import Path
import json
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'installer'))
from first_install.archive import download, prepare_cached, file_sha, inspect
from setup_walkman_one import CORE, SCSI


def stage_offline(destination, cache=None):
    cache = Path(cache or ROOT / 'build/first-install/assembly-cache')
    cache.mkdir(parents=True, exist_ok=True)
    core = download(CORE['url'], CORE['sha256'], cache)
    full = prepare_cached(core, cache, cache)
    dest = destination / 'offline'; dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(full, dest / 'zx300-remix-full.zip')
    lock = json.loads((ROOT / 'installer/first_install/bootstrap.lock.json').read_text())
    provenance = {}
    copied = set()
    for base, roles in lock.items():
        for spec in roles.values():
            if spec['sha256'] in copied: continue
            copied.add(spec['sha256'])
            name = 'wampy/' + base + '/' + spec['name']
            path = dest / name; path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(download(spec['url'], spec['sha256'], cache), path)
            provenance[name] = spec
    tool = dest / 'scsitool.exe'
    shutil.copyfile(download(SCSI['url'], SCSI['sha256'], cache), tool)
    provenance['scsitool.exe'] = SCSI
    manifest = {'schema': 1, 'source_core': CORE, 'upstream': provenance,
                'files': {p.relative_to(dest).as_posix(): file_sha(p) for p in sorted(dest.rglob('*')) if p.is_file()}}
    (dest / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (destination / 'installer').mkdir(exist_ok=True)
    (destination / 'installer/offline-required').write_text('All install dependencies are bundled. Never download at install time.\n')
    print('Offline payload:', len(inspect(full)['files']), 'validated files; bootstrap and rollback files included', flush=True)
