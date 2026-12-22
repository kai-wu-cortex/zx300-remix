"""Build or verify the exact develop first deployment, without a device."""
import argparse
import json
from pathlib import Path
import sys
import zipfile

from check_install_source import current_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'installer'))
from first_install import develop, archive


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('native','pan','deps','bundle'):
        p.add_argument('--'+key, type=Path, required=True)
    p.add_argument('--check', action='store_true')
    args = p.parse_args()
    commit = current_source(True)
    m, files = develop.collect(commit,args.native,args.pan,args.deps)
    if not args.check:
        with zipfile.ZipFile(args.bundle,'x') as z:
            for name in sorted(files):
                z.writestr(zipfile.ZipInfo('payload/'+name), files[name], zipfile.ZIP_DEFLATED)
            z.writestr(zipfile.ZipInfo('manifest.json'), json.dumps(m,sort_keys=True).encode())
    if archive.inspect(args.bundle) != m or develop.local_commit()!=commit:
        raise ValueError('Source or payload differs from this build')
    print(json.dumps(dict(source_commit=commit, files=len(files), sha256=archive.file_sha(args.bundle))))


if __name__ == '__main__':
    main()
