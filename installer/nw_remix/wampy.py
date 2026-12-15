"""Read the app data in two hash-pinned upstream NSIS releases, never run them."""
import io
from pathlib import Path
import struct
import tarfile
import zipfile
import zlib

from .payload import digest, require, BASE, WAMPY, PLUGIN, review_bundle

# Exact release assets only. The two installers use the same NSIS Deflate
# format and contain both install and uninstall archives with the same name.
# The sizes below refer to the larger *install* member in each pinned asset.
VERSIONS = {
    '2c7cdcf795e519fce4aa2d34b632ea408d51252394bd3b5a958800a63a348488':
        ('1.14.1', 19302128, 28999680),
    'bd832fb71f48b89929f88cb7bb01d61f95562fb08bb7e0de032af247a6cec2c6':
        ('1.14.6', 19296628, 28979200),
}
NAMES = ('init.wampy.rc', 'libqeglfs.so', 'wampy', 'run.sh')
SERVICE = '4213d9e65418416b547aa04e83451756a5f38d2a2731d7cbdf979048edac8e27'
SCRIPTS = ('sony-cloud-entry.sh', 'sony-handoff.sh')


def read_asset(path: Path):
    require(path.stat().st_size < 48*1024**2, 'wrong Wampy installer size')
    data = path.read_bytes()
    sha = digest(data)
    require(sha in VERSIONS, 'unknown Wampy release')
    version, size, unpacked = VERSIONS[sha]
    key = struct.pack('<I', size | 0x80000000)
    require(data.count(key) == 1, 'ambiguous NSIS member')
    start = data.index(key) + 4
    stream = zlib.decompressobj(-15)
    raw = stream.decompress(data[start:start+size], unpacked+1)
    require(stream.eof and not stream.unused_data and not stream.unconsumed_tail
            and len(raw) == unpacked, 'truncated public install archive')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as t:
        require(len(t.getmembers()) == 29, 'unexpected upstream contents')
        result = {}
        for name in NAMES:
            require(t.getnames().count(name) == 1 and t.getmember(name).isfile(), 'invalid asset')
            result[name] = t.extractfile(name).read()
    return version, sha, result


def runtime_pins(bundle):
    pins = {}
    with zipfile.ZipFile(bundle) as z:
        for name in SCRIPTS:
            data = z.read('payload/system/vendor/rockbox-zx300/' + name)
            lines = [line for line in data.splitlines() if line.startswith(b'expected=')]
            require(len(lines) == 1 and ('/' + PLUGIN).encode() in data, 'unknown runtime guard')
            pins[name] = lines[0].partition(b'=')[2].decode('ascii')
    require(set(pins.values()) == {BASE[PLUGIN]}, 'inconsistent runtime guards')
    return pins


def inspect_asset(path, bundle):
    review_bundle(bundle)
    pins = runtime_pins(bundle)
    version, asset, data = read_asset(path)
    actual = {k: digest(v) for k, v in data.items()}
    checks = {'wampy': actual['wampy'] == BASE[WAMPY],
              'libqeglfs.so': actual['libqeglfs.so'] == BASE[PLUGIN],
              'init.wampy.rc': actual['init.wampy.rc'] == SERVICE,
              **{name: pin == actual['libqeglfs.so'] for name, pin in pins.items()}}
    return {'upstream': version, 'asset_sha256': asset, 'application_members': actual,
            'runtime_pins': pins, 'checks': checks, 'reference_matches': all(checks.values()),
            'device_compatibility_proven': False, 'flashable': False}
