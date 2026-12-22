"""Cloud-only profile for fresh, pinned Wampy on the explicit develop branch."""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .layout import WAMPY

ROOT = Path(__file__).resolve().parents[2]
PROFILE = 'develop-cloud-v1'
BASE = 'system/vendor/rockbox-zx300/'
NET = BASE + 'network/'
FONTS = 'system/vendor/sony/fonts-zx300/'
NATIVE = {BASE+n: n for n in ('launcher', 'sony-probe-send', 'sony-qt-probe-patch')}
NATIVE.update({NET+n: n for n in ('cloud-player', 'cloud-music', 'state', 'btmw-handoff')})
PAN = {NET+n: n for n in ('client', 'client-audio')}
SCRIPTS = {
    WAMPY: 'resources/sony-cloud/wampy-cloud-entry.sh',
    BASE+'sony-cloud-entry.sh': 'tools/zx300_sony_cloud_entry.sh',
}
for name, source in (
    ('networkctl', 'networkctl'), ('service', 'network_service'), ('restore', 'network_restore'),
    ('watchdog', 'network_watchdog'), ('worker', 'worker'), ('dhcp-hook', 'dhcp_hook'),
    ('stream_power', 'stream_power'),
):
    SCRIPTS[NET+name+'.sh'] = 'tools/pan/'+source+'.sh'
STATIC = {
    FONTS+'NotoSansCJKsc-Regular.otf': 'resources/sony-cloud/fonts/NotoSansCJKsc-Regular.otf',
    FONTS+'LICENSE.txt': 'resources/sony-cloud/fonts/LICENSE.txt',
    BASE+'licenses/Remix-LICENSE': 'LICENSE',
    BASE+'licenses/GPL-2.0.txt': 'LICENSES/GPL-2.0.txt',
    BASE+'licenses/QR-Code-generator-MIT.txt': 'LICENSES/QR-Code-generator-MIT.txt',
    BASE+'licenses/NETEASE_URL_LICENSE': 'tools/pan/NETEASE_URL_LICENSE',
}
DEPS = {
    NET+'ca.pem': 'e356a5219f234da64b8589947e3a6f1ed9fc0906358c8d354d804bf3c0ff2f12',
    BASE+'licenses/Mozilla-MPL-2.0.txt': 'fab3dd6bdab226f1c08630b1dd917e11fcb4ec5e1e020e2c16f83a0a13863e85',
    BASE+'licenses/BTstack-LICENSE': '8f056ee4b0bbcf0a47775a5c754b5a9c7b0fe2dd65f06de2d52cc0847f3aa9ce',
    BASE+'licenses/Apache-2.0.txt': 'c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4',
    BASE+'licenses/Bluedroid-NOTICE.txt': 'd37cc4a7930b5962b2adc2118465f89c287fefdc4314f89799745215cbbe6f63',
    BASE+'licenses/curl-COPYING': '82f2f4427d6545ee5aaac4f0b80428da6cc8ba41c2cf5da3a03680ec327b9681',
    BASE+'licenses/mbedTLS-LICENSE': '9b405ef4c89342f5eae1dd828882f931747f71001cfba7d114801039b52ad09b',
    BASE+'licenses/cJSON-LICENSE': 'a36dda207c36db5818729c54e7ad4e8b0c6fba847491ba64f372c1a2037b6d5c',
}
BODY = BASE+'sony-cloud-body.js'
EXEC = set(NATIVE) | set(PAN) | set(SCRIPTS)
PATHS = EXEC | set(STATIC) | set(DEPS) | {BODY}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def local_commit():
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()
    head = git('rev-parse','HEAD')
    need(Path(git('rev-parse','--show-toplevel')).resolve() == ROOT and
         git('branch','--show-current') == 'develop' and
         git('rev-parse','origin/develop') == head and
         not git('status','--porcelain=v1','--untracked-files=normal','--ignore-submodules=none'),
         'Use a clean develop checkout matching origin/develop')
    return head


def validate(m):
    need(m.get('profile') == PROFILE and m.get('kind') == 'first-install-complete'
         and m.get('schema') == 2 and m.get('runtime') == {'files':{}, 'packages':{}}
         and re.fullmatch('[0-9a-f]{40}',m['source_commit']), 'Invalid develop archive')
    need(set(m['files']) == PATHS, 'Cloud profile requires the exact file inventory')
    for name, spec in m['files'].items():
        need(spec['mode'] == (0o755 if name in EXEC else 0o644)
             and 0 < spec['size'] <= 24*1024*1024 and re.fullmatch('[0-9a-f]{64}',spec['sha256']),
             'Unexpected file metadata: '+name)
        if name in DEPS:
            need(spec['sha256'] == DEPS[name], 'Dependency mismatch: '+name)


def collect(commit, native, pan, deps):
    """Use only fixed files from this tree and two fresh, same-revision builds."""
    result = {}
    for folder, report, paths in ((native,'build.json',NATIVE),(pan,'pan-build.json',PAN)):
        meta = json.loads((folder/report).read_text('utf-8'))
        need(meta.get('source_commit') == commit and
             (meta.get('verified_checkout') is True and meta.get('base') == commit if paths is NATIVE else
              meta.get('preflight_only') is False and meta.get('checkout_head') == commit and
              meta.get('btstack_commit') == json.loads((ROOT/'tools/pan/dependencies.json').read_text())['btstack']['commit']),
             'Build does not belong to the selected commit')
        for name, src in paths.items():
            data = (folder/src).read_bytes()
            spec = meta['files'][src]
            need(len(data) == spec['bytes'] and digest(data) == spec['sha256'] and
                 data[:6] == b'\x7fELF\x01\x01' and data[18:20] == b'\x28\0' and
                 int.from_bytes(data[36:40], 'little') & 0xff000600 == 0x05000400,
                 'Bad ARM EABI5 hard-float binary: '+src)
            result[name] = data
    for name, src in {**SCRIPTS, **STATIC}.items():
        data = (ROOT/src).read_bytes()
        if name in SCRIPTS:
            need(b'\r' not in data and data.startswith(b'#!'), 'Invalid script: '+src)
        result[name] = data
    for name in DEPS:
        result[name] = (deps/Path(name).name).read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)/'cloud.js'
        subprocess.run([sys.executable,'-B',str(ROOT/'tools/build_sony_cloud_script.py'),
                        '--output',str(p)], check=True, timeout=60)
        result[BODY] = p.read_bytes()
    for name in (BASE+'launcher', BODY):
        content = result[name]
        need(all(x in content for x in (b'stockRate',b'analysis-pcm',b'dspRequested')) and
             not any(x in content for x in (b'ZX300SonyPlaybackSession',b'sony-catalog/',b'sonyDirectTicket',
                                             b'sony-stream-catalog-reader',b'TrackSequenceModel')),
             'Outdated or experimental build')
    need(b'ZRAM_BOOT disabled-by-build' in result[BASE+'launcher'] and
         b'VAR_SWAP policy=pressure size=16MiB' in result[BASE+'launcher'], 'Unexpected memory policy')
    files = {name:dict(size=len(data), mode=0o755 if name in EXEC else 0o644, sha256=digest(data))
             for name, data in sorted(result.items())}
    m = dict(schema=2, profile=PROFILE, kind='first-install-complete', source_commit=commit,
             runtime=dict(files={}, packages={}), files=files)
    validate(m)
    return m, result
