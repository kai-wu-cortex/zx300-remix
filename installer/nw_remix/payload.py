"""Remix 1.3 application overlay for a prepared Wampy filesystem.

No input supplied by a device is allowed into the distribution archive.
The payload has no means to select a drive, flash firmware or start ADB.
"""
from pathlib import Path
import hashlib
import io
import json
import tarfile
import zipfile

from first_install import archive, layout
import portable_contract as contract
from .upstream import check_source

HERE = Path(__file__).resolve().parent
PLUGIN = 'system/vendor/sony/plugins/platforms/libqeglfs.so'
SONY = 'system/vendor/sony/bin/HgrmMediaPlayerApp'
CONFIG = layout.APPCFG
WAMPY = layout.WAMPY
BASE = {
    **{k.lstrip('/'): v for k, v in layout.HASHES.items()},
    CONFIG: contract.STOCK['/' + CONFIG],
    SONY: contract.STOCK['/' + SONY],
    PLUGIN + '_vendor': contract.STOCK['/' + PLUGIN],
    WAMPY: layout.WAMPY_SHA256,
    'system/xbin/busybox': contract.BUSYBOX,
}
RADIO = {k.lstrip('/'): v for k, v in layout.RADIO_MD5.items()}
PRODUCTION = 'prepared-wampy-reference'
FIXTURE = 'synthetic-test-only'
APP_PACKAGE = 'remix-1.3.0.nw-stage.tar'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sums(items):
    return ''.join(f'{v}  {name}\n' for name, v in sorted(items.items())).encode('ascii')


def review_bundle(path):
    m = contract.inspect_bundle(path)
    files = m['files']
    require(len(files) == 899 and len(m['runtime']['files']) == 505, 'inventory size mismatch')
    require(len({n.casefold() for n in files}) == len(files), 'case collision')
    require(WAMPY in files and CONFIG not in files, 'launch contract changed')
    for name, spec in files.items():
        require(layout.allowed(name) and name.startswith(('system/', 'contents/')), 'destination rejected')
        require(not any(p.endswith('.') for p in name.split('/')), 'ambiguous FAT path')
        require(spec['mode'] in (0o755, 0o644), 'mode denied')
    # Compare with the independent runtime checksum list before repackaging.
    with zipfile.ZipFile(path) as source:
        expected = sums({'/' + k: v['sha256'] for k, v in files.items() if k != contract.CHECKS})
        actual = source.read('payload/' + contract.CHECKS)
        require(sorted(actual.splitlines()) == sorted(expected.splitlines()), 'runtime checksums disagree')
    return m


def material(manifest, source, *, fixture=None):
    """Fixture hashes exist only in an ephemeral test archive, never in build()."""
    target = BASE if fixture is None else fixture
    expected = BASE.keys() | RADIO.keys() if fixture is not None else BASE.keys()
    require(target.keys() == expected, 'incomplete base')
    radio = sums({k: (target[k] if fixture is not None else v) for k, v in RADIO.items()})
    mode = PRODUCTION if fixture is None else FIXTURE
    payload = sums({k: v['sha256'] for k, v in manifest['files'].items()})
    base = sums({k: target[k] for k in BASE})
    originals = sums({'wampy': target[WAMPY], 'appcfg': target[CONFIG]})
    template = (HERE / 'run.sh').read_bytes().replace(b'\r\n', b'\n')
    binding = {
        'version': contract.TARGET, 'model': contract.MODEL, 'fw': '2.02',
        'source': source['commit'], 'profile': mode, 'bundle': contract.BUNDLE,
        'inventory': contract.INVENTORY, 'base': digest(base), 'payload': digest(payload),
        'originals': digest(originals), 'template': digest(template), 'radio': digest(radio),
    }
    plan = digest(contract.canonical(binding))
    for key, value in [('PLAN', plan), ('WAMPY', WAMPY), ('MODEL', contract.MODEL), ('CONFIG', CONFIG)]:
        template = template.replace(f'@{key}@'.encode(), value.encode())
    return plan, {'run.sh': template, 'base.sha256': base, 'originals.sha256': originals,
                  'payload.sha256': payload, 'radio.md5': radio,
                  'profile.json': contract.canonical(binding)}


def _add(tar, name, data, mode):
    info = tarfile.TarInfo(name)
    info.mode = mode
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def write_stage(source_zip, out, manifest, generated):
    # Upstream install() uses tar -xf. Store plain USTAR, including the prefix
    # field for paths over 100 bytes. No GNU/PAX extensions, links or devices.
    with zipfile.ZipFile(source_zip) as src, tarfile.open(fileobj=out, mode='w', format=tarfile.USTAR_FORMAT) as tar:
        for name, data in generated.items():
            _add(tar, name, data, 0o755 if name == 'run.sh' else 0o644)
        for name, spec in sorted(manifest['files'].items()):
            data = src.read('payload/' + name)
            require(len(data) == spec['size'] and digest(data) == spec['sha256'], 'input changed')
            _add(tar, 'files/' + name, data, spec['mode'])


def verify_stage(path, manifest, generated):
    expected = {n: (len(b), digest(b), 0o755 if n == 'run.sh' else 0o644)
                for n, b in generated.items()}
    expected.update({'files/' + n: (s['size'], s['sha256'], s['mode'])
                     for n, s in manifest['files'].items()})
    size = 0
    with path.open('rb') as f:
        for name, (length, expected_hash, mode) in expected.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = length, mode
            require(f.read(512) == info.tobuf(tarfile.USTAR_FORMAT), 'noncanonical USTAR header: ' + name)
            data = f.read(length)
            require(len(data) == length and digest(data) == expected_hash, 'member digest mismatch: ' + name)
            pad = (-length) % 512
            require(f.read(pad) == bytes(pad), 'invalid alignment')
            size += length
        trailer = 1024 + (-(f.tell() + 1024)) % tarfile.RECORDSIZE
        require(f.read(trailer + 1) == bytes(trailer), 'unexpected archive trailer')
    return {'checked_members': len(expected), 'bytes': size, 'format': 'USTAR',
            'pax_records': 0, 'long_names': sum(len(n) > 100 for n in expected)}


def build(nw, bundle, output):
    source = check_source(nw)
    manifest = review_bundle(bundle)
    plan, generated = material(manifest, source)
    output.mkdir(parents=True, exist_ok=False)
    path = output / APP_PACKAGE
    with path.open('xb') as handle:
        write_stage(bundle, handle, manifest, generated)
    audit = verify_stage(path, manifest, generated)
    report = dict(audit, stage_sha256=archive.file_sha(path), plan=plan,
                  release=contract.TARGET, profile=PRODUCTION, bundle_sha256=contract.BUNDLE,
                  system_files=sum(n.startswith('system/') for n in manifest['files']),
                  contents_files=sum(n.startswith('contents/') for n in manifest['files']),
                  source=source, firmware_created=False, device_access=False,
                  requires_prepared_base=True, flashable=False)
    (output / 'build.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    return report
