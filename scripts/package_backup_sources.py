#!/usr/bin/env python3
"""Publish unchanged pinned sources for the Windows backup/driver binaries."""
from pathlib import Path
import argparse
import json
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'installer'))
from first_install.archive import download,file_sha


def build(out,cache):
    lock=ROOT/'installer/windows/backup-sources.lock.json'
    out.mkdir(parents=True,exist_ok=True)
    archive=out/'zx300-remix-backup-sources-0.5.0.tar.gz'
    with tarfile.open(archive,'w:gz') as dst:
        for spec in json.loads(lock.read_text()):
            local=cache/spec['file']
            if not local.is_file() or file_sha(local)!=spec['sha256']:
                local=download(spec['url'],spec['sha256'],cache/'downloads')
            dst.add(local,arcname=spec['file'],recursive=False)
        dst.add(lock,arcname='sources.lock.json',recursive=False)
        for name in ['WINDOWS-BACKUP.md','WBRT.txt','LIBWDI.txt','MEDIA_TEK_FLASH_TOOL.txt']:
            dst.add(ROOT/'LICENSES'/name,arcname='LICENSES/'+name,recursive=False)
    print(archive,file_sha(archive))
    return archive


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,default=ROOT/'dist/0.5.0')
    p.add_argument('--cache',type=Path,default=ROOT/'build/windows-gui/sources')
    a=p.parse_args();build(a.out,a.cache)
