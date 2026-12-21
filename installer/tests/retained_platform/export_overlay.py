"""Copy current source modules to a new offline test overlay; never use ADB."""
import argparse
import hashlib
import json
from pathlib import Path

NAMES = ('source_platform.py', 'source_platform_transaction.py',
         'source_platform_engine.py', 'source_verify.py', 'source_upgrade.py',
         'source_repair.py', 'source_retained.py', 'platform_elf.py',
         'source_lateboot_r3.py')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    source, out = args.source.resolve(), args.out.absolute()
    if out.exists() or out.is_symlink():
        raise ValueError('Use a new output directory; preserve prior evidence')
    values = {}
    for name in NAMES:
        path = source / 'installer' / name
        if not path.is_file() or path.is_symlink() or path.resolve() != path:
            raise ValueError('Expected a plain source module: ' + name)
        values['installer/' + name] = path.read_bytes()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'installer').mkdir()
    for name, data in values.items():
        (out / name).write_bytes(data)
    if any((source / name).read_bytes() != data for name, data in values.items()):
        raise ValueError('Source changed during export; preserve this incomplete output')
    manifest = dict(kind='offline-test-overlay', outputs={
        name: hashlib.sha256(data).hexdigest() for name, data in values.items()})
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print('Offline test overlay exported; no device access or installation proof.')


if __name__ == '__main__':
    main()
