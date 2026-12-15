"""Local overlay builder. Never run the upstream firmware or Windows updater."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from first_install import archive
from . import upstream
from .payload import (APP_PACKAGE, BASE, RADIO, CONFIG, FIXTURE, PRODUCTION, WAMPY,
                      PLUGIN, contract, digest, material, require, review_bundle, verify_stage)
from .wampy import read_asset, SERVICE



def dispatch_source(nw):
    """Reuse only the tar/entrypoint lines after verifying the source blob.

    Check both results and leave all state with the outer verifier. Include
    no update, cleanup, boot or mount commands from the upstream script.
    """
    upstream.check_source(nw)
    raw = upstream._read(nw, 'installer/install.sh')
    require(digest(raw) == upstream.SHA256['installer/install.sh'], 'source changed')
    source = raw.decode('utf8')
    head = source.split('\ninstall() {', 1)[1].split('  log "removing unpacked userdata"', 1)[0]
    extract = '  ${TAR} -C ${USERDATA_DIR} -xf ${USERDATA}'
    call = '  log "$(INITRD_UNPACKED=${INITRD_UNPACKED} LOG_FILE=${LOG_FILE} /bin/sh ${USERDATA_DIR}/run.sh)"'
    lines = [s.strip() for s in head.splitlines() if s in (extract, call)]
    require(lines == [extract.strip(), call.strip()], 'unexpected upstream layout')
    # Quote paths for Windows accounts with spaces. Propagate run.sh failure
    # instead of only recording its output in a successful log() call.
    unpack = lines[0].replace('${USERDATA_DIR}', '"${USERDATA_DIR}"').replace('${USERDATA}', '"${USERDATA}"')
    invoke = lines[1][len('log "$('):-2].replace('${USERDATA_DIR}', '"${USERDATA_DIR}"')
    require(invoke.endswith('/run.sh'), 'bad adapter')
    return '''#!/bin/sh
set -eu
export PATH=/usr/bin:/bin
umask 077
RX_ROOT=$(pwd -P)
test -s plan && test -d base && test ! -e result
RX_CONTEXT=offline-image-v1
export RX_ROOT RX_CONTEXT
USERDATA="$RX_ROOT/contents/userdata.tar.gz"
USERDATA_DIR="$RX_ROOT/contents/userdata"
INITRD_UNPACKED="$RX_ROOT/no-boot-image"
LOG_FILE="$RX_ROOT/app.log"
TAR=tar
mkdir "$USERDATA_DIR"
''' + unpack + '\ncd "$USERDATA_DIR"\n' + invoke + '\n'


def _shell():
    if os.name == 'nt':
        shell = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Git/usr/bin/bash.exe'
        require(shell.is_file(), 'Git for Windows Bash required for offline integration')
        return [str(shell), '--noprofile', '--norc', '-s']
    return ['/bin/sh', '-s']


def dispatch(nw, work):
    # work is always a new host-side workspace made by the coordinator.
    env = {k: os.environ[k] for k in ('SystemRoot', 'WINDIR', 'TMP', 'TEMP') if k in os.environ}
    env.update(PATH='/usr/bin:/bin', LC_ALL='C')
    return subprocess.run(_shell(), input=dispatch_source(nw).encode('utf8'), cwd=work, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=240)


def reference_digest(path, rel):
    if rel in RADIO:
        # This matches the legacy driver version identifiers, not a signature.
        return hashlib.md5(path.read_bytes()).hexdigest()
    return archive.file_sha(path)


def verify_image(work, manifest, plan, base):
    tx = work / 'transaction'
    tree = tx / 'tree'
    require((tx / 'ready').read_bytes() == (plan + '\n').encode('ascii'), 'wrong stage receipt')
    require((tx / 'state').read_bytes() == b'staged\n', 'missing stage receipt')
    for path, backup in ((WAMPY, 'wampy'), (CONFIG, 'appcfg')):
        require(archive.file_sha(tx / 'originals' / backup) == base[path], 'backup mismatch')
    for path, expected in base.items():
        require(reference_digest(work / 'base' / path, path) == expected, 'input base modified')
    cfg = (tx / 'originals/appcfg').read_bytes()
    require(cfg.splitlines().count(b'command: HgrmMediaPlayerApp') == 1, 'entry count mismatch')
    cfg = b'\n'.join(b'command: ZX300NativeUI' if l == b'command: HgrmMediaPlayerApp' else l
                     for l in cfg.split(b'\n'))
    expected = {name: spec['sha256'] for name, spec in manifest['files'].items()}
    expected.update({CONFIG: digest(cfg), WAMPY+'.zx300-original': base[WAMPY],
                     'data/rockbox-zx300/enabled': digest(b'')})
    paths = set()
    for p in tree.rglob('*'):
        require(not p.is_symlink(), 'symbolic link in stage')
        if p.is_file():
            rel = p.relative_to(tree).as_posix()
            require(rel in expected and archive.file_sha(p) == expected[rel], 'image mismatch: ' + rel)
            paths.add(rel)
    require(paths == expected.keys(), 'incomplete image')
    return len(paths)


def _apply(nw, work, manifest, plan, base, profile):
    require(profile in (FIXTURE, PRODUCTION), 'invalid profile')
    require((profile == FIXTURE) == (base != {**BASE, **RADIO}), 'profile mismatch')
    result = dispatch(nw, work)
    if result.returncode:
        raise ValueError('Application staging stopped: ' + result.stderr.decode('utf8', 'replace')[-300:])
    count = verify_image(work, manifest, plan, base)
    tx = work / 'transaction'
    # A rename is the only publication point, under the new workspace.
    require(not (work/'result').exists() and not (work/'result').is_symlink(), 'existing result')
    report = dict(profile=profile, status='overlay-verified', files=count,
                  original_files=2, device_access=False, firmware_created=False,
                  plan=plan, boot_verified=False, flashable=False)
    (tx / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    tx.rename(work / 'result')
    return report


def compose_reference(image, reader, wampy_path, dest):
    """Build offline inputs from the audited, public 2.02 filesystem image.

    Reject any other image before invoking the reader. Read only eight fixed
    public software files, with no partition, player or personal backup I/O.
    The target is a build profile, not a physical model attestation.
    """
    upstream._plain(image, False)
    require(image.stat().st_size == 838860800 and archive.file_sha(image) == contract.SYSTEM,
            'expected the verified Sony 2.02 reference image')
    version, asset, members = read_asset(wampy_path)
    require(digest(members['init.wampy.rc']) == SERVICE and
            digest(members['wampy']) == BASE[WAMPY] and
            digest(members['libqeglfs.so']) == BASE[PLUGIN], 'unsupported Wampy base ' + version)
    refs = {**BASE, **RADIO}
    dest.mkdir()
    for rel, value in [('model', contract.MODEL), ('version', '2.02'), ('status', 'fresh-prepared')]:
        (dest/rel).write_bytes((value + '\n').encode('ascii'))
    for rel, expected in refs.items():
        if rel in (WAMPY, PLUGIN):
            data = members['wampy' if rel == WAMPY else 'libqeglfs.so']
        else:
            name = PLUGIN if rel == PLUGIN + '_vendor' else rel
            require(name.startswith('system/'), 'unexpected image path')
            data = subprocess.check_output([str(reader.resolve(strict=True)), 'x', '-tExt', '-so',
                                            str(image.resolve(strict=True)), name[len('system/'):]],
                                           timeout=60)
        actual = hashlib.md5(data).hexdigest() if rel in RADIO else digest(data)
        require(actual == expected, 'incompatible reference: ' + rel)
        path = dest/rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        require(reference_digest(path, rel) == expected, 'reference changed during copy')
    report = dict(target=contract.MODEL, stock_image=contract.SYSTEM,
                  wampy_source=asset, wampy_version=version, stock_files=len(refs)-2,
                  wampy_files=2, service_definition_verified=True, hashes=refs,
                  physical_model_checked=False, device_access=False)
    (dest.parent/'base.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    return refs


def prepare(nw, bundle, stage, image, reader, wampy_path, work):
    """Only an offline application overlay can be produced by this command."""
    manifest = review_bundle(bundle)
    source = upstream.check_source(nw)
    plan, generated = material(manifest, source)
    work.mkdir(parents=True, exist_ok=False)
    refs = compose_reference(image, reader, wampy_path, work/'base')
    (work/'contents').mkdir()
    package = work / 'contents/userdata.tar.gz'
    shutil.copyfile(stage / APP_PACKAGE, package)
    verify_stage(package, manifest, generated)
    (work / 'plan').write_bytes((plan + '\n').encode('ascii'))
    return _apply(nw, work, manifest, plan, refs, PRODUCTION)
