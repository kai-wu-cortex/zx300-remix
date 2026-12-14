"""Create a compact application bundle from the unreleased 0.5.8 build.

Only byte-identical PBF faces share storage. FAT contains ordinary files.
The already RAM-resident AstraPod tar supplies each original font name.
No device, firmware route, private profile or network service is used.
"""
import argparse
import gzip
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
import tempfile
import zipfile

import public_payload as pp

INPUT_SHA = '2e6f66c787b05d0322309d1dee7097122338ba57a38503edc3794ef1cb2341a0'
STORE = 'contents/.astrapod-zx300/fonts-r14/'
FONT_DIR = 'root/.rockbox/fonts'
TAR = pp.BASE + 'payload.tar.gz'
OTHER_LINKS = {
    'root/CloudMusic': '/contents/.astrapod-zx300/cloud',
    'root/Photos': '/contents/Photos',
    'root/Pictures': '/contents/Pictures',
    'root/Videos': '/contents/Videos',
}


def font_map(files):
    """Map every original basename to a canonical on-disk basename."""
    aliases, faces = {}, {}
    for path in sorted(files):
        if not path.startswith(STORE):
            continue
        name = path[len(STORE):]
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]*', name):
            raise ValueError('Unsafe font name')
        if name.endswith('.pbf'):
            faces.setdefault(files[path]['sha256'], []).append(name)
        else:
            # Keep each notice, license and icon file even for duplicate bytes.
            aliases[name] = name
    for names in faces.values():
        chosen = min(names, key=lambda n: (STORE+n not in pp.layout.REQUIRED,
                                           '-noto-sans' not in n, '-noto-' not in n, n))
        for name in names:
            if files[STORE+name] != files[STORE+chosen]:
                raise ValueError('Conflicting font metadata')
            aliases[name] = chosen
    return dict(sorted(aliases.items()))


def rewrite(data, aliases):
    out = io.BytesIO()
    found = False
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as src, \
            gzip.GzipFile(fileobj=out, mode='wb', mtime=0, compresslevel=6) as gz, \
            tarfile.open(fileobj=gz, mode='w', format=tarfile.PAX_FORMAT) as dst:
        for item in src:
            if item.name == FONT_DIR:
                if found or not item.issym() or item.linkname != '/' + STORE.rstrip('/'):
                    raise ValueError('Unexpected application font root')
                found = True
                directory = tarfile.TarInfo(FONT_DIR)
                directory.type, directory.mode = tarfile.DIRTYPE, 0o755
                dst.addfile(directory)
                for name, target in aliases.items():
                    link = tarfile.TarInfo(FONT_DIR + '/' + name)
                    link.type, link.mode = tarfile.SYMTYPE, 0o777
                    link.linkname = '/' + STORE + target
                    dst.addfile(link)
                continue
            if item.name.startswith(FONT_DIR + '/'):
                raise ValueError('Nested font collision')
            if item.issym():
                if OTHER_LINKS.get(item.name) != item.linkname:
                    raise ValueError('Unexpected application link')
            elif not (item.isdir() or item.isfile()):
                raise ValueError('Unexpected application member type')
            dst.addfile(item, src.extractfile(item) if item.isfile() else None)
    if not found:
        raise ValueError('Missing application font root')
    return out.getvalue()


def tar_inventory(data):
    rows = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as t:
        for item in t:
            path = PurePosixPath(item.name)
            if (path.is_absolute() or '..' in path.parts or str(path) != item.name
                    or item.name in rows):
                raise ValueError('Ambiguous application path')
            content = pp.archive.sha(t.extractfile(item).read()) if item.isfile() else None
            rows[item.name] = (item.type, item.mode, item.linkname, content)
    return rows


def check_links(old_tar, new_tar, original, compact):
    """Verify every runtime name resolves directly to the same original bytes."""
    old, new = tar_inventory(old_tar), tar_inventory(new_tar)
    if old.pop(FONT_DIR)[2] != '/' + STORE.rstrip('/'):
        raise ValueError('Original font link changed')
    if new.pop(FONT_DIR, None) != (tarfile.DIRTYPE, 0o755, '', None):
        raise ValueError('Runtime font directory missing')
    aliases = font_map(original)
    for name, target in aliases.items():
        link = new.pop(FONT_DIR + '/' + name, None)
        if (link != (tarfile.SYMTYPE, 0o777, '/' + STORE + target, None)
                or compact.get(STORE + target) != original[STORE + name]):
            raise ValueError('Invalid runtime font mapping')
    if old != new:
        raise ValueError('Unrelated application entries changed')
    return aliases


def verify(source, directory):
    full, core = directory / 'full.zip', directory / 'core.zip'
    files = pp.archive.inspect(full)['files']
    runtime = json.loads(pp.RUNTIME_LOCK.read_bytes())
    core_files = {n: v for n, v in files.items() if n not in runtime['files']}
    core_sha = pp.archive.file_sha(core)
    for path, doc in ((full, pp.manifest(files, runtime, core_sha)),
                      (core, pp.manifest(core_files, runtime))):
        if path == core and pp.archive.inspect(core, False) != doc:
            raise ValueError('Unexpected compact core')
        with zipfile.ZipFile(path) as z:
            if (z.read('manifest.json') != pp.canonical(doc) + b'\n'
                    or z.read('payload/' + pp.CHECKS) != pp.checksums(files)):
                raise ValueError('Unexpected compact metadata')
            pp.verify_envelope(z, doc['files'])
    with pp.pinned(source, INPUT_SHA) as src, zipfile.ZipFile(full) as dest:
        original = json.loads(src.read('manifest.json'))['files']
        aliases = check_links(src.read('payload/' + TAR), dest.read('payload/' + TAR),
                              original, files)
    removed = {STORE + n for n, target in aliases.items() if n != target}
    if (set(original) - removed != set(files)
            or any(files[n] != original[n] for n in files if n not in (TAR, pp.CHECKS))
            or any(files[n]['mode'] != original[n]['mode'] for n in (TAR, pp.CHECKS))):
        raise ValueError('Unexpected application file change')
    contents = [v['size'] for n, v in files.items() if n.startswith('contents/')]
    return dict(kind='application-files-only', flashable=False, input_sha256=INPUT_SHA,
                full_sha256=pp.archive.file_sha(full), core_sha256=core_sha,
                inventory_sha256=pp.archive.sha(pp.canonical(files)),
                files=len(files), checksum_rows=len(files)-1,
                font_names=aliases, removed_bytes=sum(original[n]['size'] for n in removed),
                contents_files=len(contents), contents_bytes=sum(contents),
                contents_allocated_64k=sum((size+65535)//65536*65536 for size in contents),
                system_bytes=sum(v['size'] for n, v in files.items() if n.startswith('system/')))


def build(source, directory):
    if directory.exists() or directory.is_symlink():
        raise FileExistsError('Use a fresh destination directory')
    runtime = json.loads(pp.RUNTIME_LOCK.read_bytes())
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as temp:
        stage = Path(temp) / 'result'
        stage.mkdir()
        with pp.pinned(source, INPUT_SHA) as src:
            manifest = json.loads(src.read('manifest.json'))
            files = manifest['files']
            if (pp.archive.sha(pp.canonical(files)) != pp.INVENTORY_SHA
                    or manifest != pp.manifest(files, runtime, manifest['source_core_sha256'])):
                raise ValueError('Unexpected application source')
            aliases = font_map(files)
            for name, target in aliases.items():
                if name != target:
                    del files[STORE + name]
            additions = {TAR: rewrite(src.read('payload/' + TAR), aliases)}
            files[TAR] = pp.metadata(additions[TAR], files[TAR]['mode'])
            additions[pp.CHECKS] = pp.checksums(files)
            files[pp.CHECKS] = pp.metadata(additions[pp.CHECKS], files[pp.CHECKS]['mode'])
            selected = {k: v for k, v in files.items() if k not in runtime['files']}
            core = stage / 'core.zip'
            pp.write_zip(core, pp.manifest(selected, runtime), src, additions)
            pp.write_zip(stage / 'full.zip', pp.manifest(files, runtime, pp.archive.file_sha(core)),
                         src, additions)
        report = verify(source, stage)
        (stage / 'report.json').write_bytes(pp.canonical(report) + b'\n')
        stage.rename(directory)
        return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('build', 'verify'))
    parser.add_argument('source', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    report = (build if args.action == 'build' else verify)(args.source, args.directory)
    print(json.dumps(report, indent=2))
