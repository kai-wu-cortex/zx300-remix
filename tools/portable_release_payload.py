"""Prepare 1.3 offline from the compact archive, reviewed UI and pinned ARM builds.

No device state, installer, boot image, network service or account is needed.
Only the fixed local input is accepted. Keep all code and data addresses stable.
"""
import argparse
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile
import zlib

import public_payload as pp

VERSION = '1.3.0'
SOURCE = 'bf76444ff23343c31323f6fe127080c43e380ec6'
# Stripped ARM Linux hard-float builds, before equal-width path scrubbing.
NETWORK = {
    'network/client': '28adb891201519ea6276c4914e75723283f0ae47bd94d4a8bb7da9882f1ea731',
    'network/client-audio': '18ffb7e18e585a6e902df8346e1aef3e516cd26383e9a4c01cd28df97ed6b2fd',
    'network/cloud-music': 'aa9ecc002226d9aaf47e3ff90c1c7ca67f034a6b571f194306ce9f80217c915c',
}
UI_SHA = '5017ae2b072d71c366f3ff988334337d7ff5fc7fe857c27b225517268087540c'
INPUT = '08ff3e3b2b71e3f7b315a602e9c94b1b05d9e13f9d6dc8ea9e0f4133aba9dd0f'
PREVIOUS = '9fbdadbaa943d4cffbacd326c2e69be87feed377cf2ac74cbea57f107e173ecf'
# Exact diagnostic paths and total path counts from the pinned ELF files.
BINARIES = {
    'launcher': (71, {'qrcodegen.c'}),
    'network/client': (0, set()),
    'network/client-audio': (0, set()),
    'network/cloud-music': (10, {
        'ssl_misc.h', 'ssl_client.c', 'ssl_tls13_client.c', 'ssl_tls12_client.c',
        'ssl_tls13_keys.c', 'ssl_tls.c', 'ssl_tls13_server.c', 'ssl_tls12_server.c',
        'ssl_msg.c', 'ssl_tls13_generic.c'}),
    'network/cloud-player': (42, {'dr_flac.h'}),
    'network/state': (40, set()),
}
DEBUG = {'.debug_str', '.debug_info', '.debug_line'}
LOCAL = re.compile(rb'[A-Za-z]:[\\/]+Users[\\/]+([^\\/\x00]+)[\\/]+'
                   rb'(?:Documents[\\/]+Codex[\\/]+[^\\/\x00]+[\\/]+[^\\/\x00]+[\\/]+work[\\/]+'
                   rb'|AppData[\\/]+Local[\\/]+zig[\\/]+b[\\/]+[a-f0-9]{32}(?=\x00))')
PEM = re.compile(rb'-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[A-Za-z0-9+/=]{32,}')
# The locked Ubuntu runtime already contains its upstream crypto test vectors.
TLS = 'contents/.wiliwili-zx300/lib/libgnutls.so.30'
TLS_SHA = '327479bf46e2c4b1fc847dc7b150057426a76d7f2e9eeddc2cbebe2d6e30556f'


def require(ok, why):
    if not ok:
        raise ValueError(why)


def _region(blob, off, length):
    require(0 <= off <= len(blob) and 0 <= length <= len(blob)-off, 'Invalid ELF extent')
    return blob[off:off+length]


def scrub(binary, name):
    """Allow equal-length source path prefixes in DWARF and .rodata only."""
    expected_count, expected_sources = BINARIES[name]
    fields = struct.unpack('<16sHHIIIIIHHHHHH', _region(binary, 0, 52))
    magic, _, machine, _, _, ph, sh, _, eh, ps, pc, ss, sc, sn = fields
    require(magic[:7] == b'\x7fELF\x01\x01\x01' and machine == 40 and
            (eh, ps, ss) == (52, 32, 40) and 0 < pc <= 32 and 0 < sn < sc <= 128,
            'Unexpected ELF headers')
    protected = [(0, eh), (ph, ps*pc), (sh, ss*sc)]
    readonly = []
    code = []
    for i in range(pc):
        kind, start, _, _, length, _, flags, _ = struct.unpack(
            '<8I', _region(binary, ph+ps*i, ps))
        if kind == 1:
            _region(binary, start, length)
            if flags == 4:
                readonly.append((start, start+length))
            else:
                protected.append((start, length))
            if flags & 1:
                code.append(pp.archive.sha(binary[start:start+length]))
    require(readonly and code, 'Missing executable or read-only ELF segment')
    sections = [struct.unpack('<10I', _region(binary, sh+ss*i, ss)) for i in range(sc)]
    names = _region(binary, *sections[sn][4:6])
    output = bytearray(binary)
    count, sources, user_names = 0, [], set()
    for ni, kind, flags, _, start, length, *_ in sections:
        section = names[ni:names.index(b'\0', ni)].decode('ascii')
        if section not in DEBUG and section != '.rodata':
            continue
        require(kind == 1 and not flags & 5, 'Unexpected mutable or executable section')
        loaded = any(low <= start and start+length <= high for low, high in readonly)
        if section == '.rodata':
            require(loaded and flags & 2, 'Unexpected diagnostic section')
        else:
            require(not flags & 2 and all(start+length <= lo or start >= hi
                                            for lo, hi in readonly), 'Loaded debug section')
        area = _region(binary, start, length)
        for m in LOCAL.finditer(area):
            if section == '.rodata':
                end = area.index(b'\0', m.end())
                suffix = area[m.end():end].replace(b'\\', b'/')
                sources.append(suffix.split(b'/')[-1].decode('ascii'))
            count += 1
            user_names.add(m[1])
            # Length and the source suffix are retained, including all NULs.
            prefix = b'./remix-build/'
            width = len(m[0])
            require(width > len(prefix), 'Short build root')
            output[start+m.start():start+m.end()] = prefix.ljust(width-1, b'_') + b'/'
    require(count == expected_count and sorted(sources) == sorted(expected_sources),
            'Build paths differ from the reviewed application')
    require(len(output) == len(binary) and all(
        _region(binary, offset, size) == _region(output, offset, size)
        for offset, size in protected), 'ELF layout, code or writable data changed')
    return bytes(output), dict(paths=count, diagnostic_names=len(sources),
                               executable_segments_sha256=code), user_names


def inspect_bytes(name, raw, denied, counts, depth=0):
    """Scan application data and unpacked nested assets without extracting paths."""
    require(depth <= 3, 'Unexpected asset nesting')
    require(not any(tag in raw for tag in denied), 'Non-public build marker')
    if b'-----BEGIN' in raw and PEM.search(raw):
        require(name == TLS and pp.archive.sha(raw) == TLS_SHA, 'Unexpected key data')
    counts[depth] += 1
    if raw.startswith(b'\x1f\x8b'):
        require(name == pp.BASE+'payload.tar.gz', 'Unexpected compressed member')
        with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as tar:
            for item in tar:
                header = (item.name+'\0'+item.linkname+'\0'+item.uname+'\0'+item.gname).encode()
                require(not any(tag in header for tag in denied), 'Private nested metadata')
                if item.isfile():
                    inspect_bytes(item.name, tar.extractfile(item).read(), denied, counts, depth+1)
    elif raw.startswith(b'PK\x03\x04'):
        with zipfile.ZipFile(io.BytesIO(raw)) as nested:
            for item in nested.infolist():
                require(not any(tag in item.filename.encode() for tag in denied),
                        'Private nested filename')
                if not item.is_dir():
                    inspect_bytes(item.filename, nested.read(item), denied, counts, depth+1)


def _manifest(files, runtime, core=None):
    return dict(pp.manifest(files, runtime, core), version=VERSION, source_commit=SOURCE)


def reviewed_ui():
    generator = Path(__file__).resolve().with_name('build_sony_cloud_script.py')
    with tempfile.TemporaryDirectory() as temp:
        output = Path(temp)/'sony-cloud-body.js'
        subprocess.run([sys.executable, '-B', str(generator), '--output', str(output)],
                       timeout=60, check=True)
        data = output.read_bytes()
    require(pp.archive.sha(data) == UI_SHA, 'Unexpected cloud UI bundle')
    return data


def network_input(directory, name):
    require(directory is not None and not directory.is_symlink(), 'Missing ARM build directory')
    path = directory / Path(name).name
    require(path.is_file() and not path.is_symlink(), 'Missing regular ARM input: '+name)
    data = path.read_bytes()
    require(pp.archive.sha(data) == NETWORK[name], 'Wrong ARM build: '+name)
    return data


def _inputs(src, network):
    m = json.loads(src.read('manifest.json'))
    runtime = json.loads(pp.RUNTIME_LOCK.read_bytes())
    files = m['files']
    require(pp.archive.sha(pp.canonical(files)) == PREVIOUS and
            m == pp.manifest(files, runtime, m['source_core_sha256']) and
            src.read('payload/'+pp.DESCRIPTION) == pp.release_description(),
            'Wrong previous application inventory')
    changes, reports, users = {}, {}, set()
    for name in BINARIES:
        path = pp.BASE + name
        raw = network_input(network, name) if name in NETWORK else src.read('payload/'+path)
        data, report, tags = scrub(raw, name)
        changes[path], reports[name] = data, report
        users.update(tags)
    require(len(users) == 1, 'Unexpected developer paths')
    desc = json.loads(pp.release_description())
    changes[pp.BASE+'sony-cloud-body.js'] = reviewed_ui()
    changes[pp.DESCRIPTION] = pp.canonical(dict(desc, version=VERSION, source_commit=SOURCE))+b'\n'
    for path, data in changes.items():
        files[path] = pp.metadata(data, files[path]['mode'])
    changes[pp.CHECKS] = pp.checksums(files)
    files[pp.CHECKS] = pp.metadata(changes[pp.CHECKS], files[pp.CHECKS]['mode'])
    core = {n: row for n, row in files.items() if n not in runtime['files']}
    tags = [b'\\Users\\', b'/Users/', b'\\AppData\\', b'/AppData/', b'/Documents/Codex/',
            b'\\Documents\\Codex\\', b'\\Documents\\', b'/Documents/', b'0.5.8', *users]
    return files, core, runtime, changes, reports, tags+[t.decode().encode('utf-16le') for t in tags]


def verify(source, directory, network=None):
    core, full = directory/'core.zip', directory/'full.zip'
    require(not directory.is_symlink() and all(
        f.is_file() and not f.is_symlink() for f in (full, core)), 'Missing regular archives')
    with pp.pinned(source, INPUT) as src:
        files, subset, runtime, changes, reports, denied = _inputs(src, network)
    core_sha = pp.archive.file_sha(core)
    counts = [0]*4
    for path, expected in [(core, _manifest(subset, runtime)), (full, _manifest(files, runtime, core_sha))]:
        require(pp.archive.inspect(path, path == full) == expected, 'Release metadata mismatch')
        with zipfile.ZipFile(path) as z:
            pp.verify_envelope(z, expected['files'])
            require(z.read('manifest.json') == pp.canonical(expected)+b'\n', 'Reencoded manifest')
            for member in changes:
                require(z.read('payload/'+member) == changes[member], 'Changed application bytes')
            for entry in z.namelist():
                if path == full or entry == 'manifest.json':
                    member = entry[len('payload/'):] if entry.startswith('payload/') else entry
                    inspect_bytes(member, z.read(entry), denied, counts)
    return dict(kind='application-files-only', version=VERSION,
                input_sha256=INPUT, source_commit=SOURCE, network_sha256=NETWORK, full_sha256=pp.archive.file_sha(full),
                core_sha256=core_sha, inventory_sha256=pp.archive.sha(pp.canonical(files)),
                files=len(files), runtime_files=len(runtime['files']), checksum_rows=len(files)-1,
                changed_paths=sorted(changes), elf_review=reports, scanned_files_by_depth=counts,
                zlib=zlib.ZLIB_RUNTIME_VERSION)


def build(source, directory, network=None):
    if directory.exists() or directory.is_symlink():
        raise FileExistsError('Use a fresh release directory')
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as temp:
        stage = Path(temp)/'result'
        stage.mkdir()
        with pp.pinned(source, INPUT) as src:
            files, subset, runtime, changes, _, _ = _inputs(src, network)
            pp.write_zip(stage/'core.zip', _manifest(subset, runtime), src, changes)
            doc = _manifest(files, runtime, pp.archive.file_sha(stage/'core.zip'))
            pp.write_zip(stage/'full.zip', doc, src, changes)
        result = verify(source, stage, network)
        (stage/'report.json').write_bytes(pp.canonical(result)+b'\n')
        stage.rename(directory)
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('build', 'verify'))
    parser.add_argument('source', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--network', type=Path, required=True, help='Directory of the three reviewed ARM programs')
    args = parser.parse_args()
    print(json.dumps((build if args.action == 'build' else verify)(
        args.source, args.directory, args.network), indent=2))
