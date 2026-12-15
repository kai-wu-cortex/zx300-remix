"""Build and check one offline portable Sony SFX. No USB or updater execution.

Inputs are the vendor reference, local pinned tools and public application
assets. The output directory must be new. Only the two extracted, check-only
entry points run. Keep verified/ intact for later read-only preflight.
"""
import argparse
import ast
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'installer')]
import portable_sfx as sfx
from portable_contract import BUNDLE, TARGET
from portable_deploy import COMPACT_SHA
from portable_package import BOOTSTRAP_TAR
from unified_windows import compat_runtime

SOURCES = (
    'LICENSE',
    'LICENSES/WAMPY-LICENSE.txt',
    'LICENSES/BTstack-NONCOMMERCIAL.txt',
    'LICENSES/GPL-2.0.txt',
    'LICENSES/WINDOWS-RUNTIME.md',
    'installer/portable_host.py',
    'installer/portable_factory.py',
    'installer/portable_contract.py',
    'installer/portable_player.py',
    'installer/portable_commit.py',
    'installer/portable_deploy.py',
    'installer/portable_package.py',
    'installer/portable_upgrade.py',
    'installer/portable_windows.py',
    'installer/restore_evidence.py',
    'installer/distribution_admission.py',
    'installer/first_install/__init__.py',
    'installer/first_install/archive.py',
    'installer/first_install/layout.py',
    'installer/first_install/services.py',
    'installer/first_install/offline.py',
    'installer/bootstrap/run-stock.sh',
    'installer/bootstrap/enable-adb.sh',
    'installer/native/device-verify.sh',
    'tools/native_recovery.py',
    'tools/sony_models.py',
    'tools/remix_release.py',
    'tools/standalone_transaction.py',
    'tools/firmware_payload.py',
    'tools/stock_bootstrap.py',
    'tools/sony_cng.py',
    'tools/sony_upg.py',
    'tools/inspect_distribution_device.py',
)
PTH = b'python38.zip\n.\n../../installer\n../../tools\n'


def _stage(assets, compat, app, upstream):
    """Build the tree from explicitly named local files. Never copy a previous EXE."""
    targets = {'bundle/full.zip': (app, BUNDLE),
               'bundle/nw-zx300.tar.gz': (upstream, BOOTSTRAP_TAR)}
    for name in SOURCES:
        src = ROOT/name
        if not stat.S_ISREG(sfx._safe_entry(src).st_mode):
            raise ValueError('Expected source file '+name)
        if name.endswith('.py'):
            ast.parse(src.read_bytes(),filename=name,feature_version=(3,8))
        dest_name='bundle/notices/'+src.name if name.startswith('LICENSE') else name
        targets[dest_name] = (src, sfx.sha(src))
    assets.mkdir()
    for name, (src, expected) in targets.items():
        if not stat.S_ISREG(sfx._safe_entry(src).st_mode) or sfx.sha(src)!=expected:
            raise ValueError('Input digest mismatch for '+name)
        dest=assets/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,dest)
        if sfx.sha(dest)!=expected:
            raise ValueError('Copy verification failed for '+name)
    compat_runtime(compat,assets/'runtime')
    (assets/'runtime/python/python38._pth').write_bytes(PTH)
    return sfx._asset_hashes(assets)


def _check(root,args):
    result = subprocess.run([str(root/args[0]),*args[1:]],cwd=root,
        creationflags=0x08000000,capture_output=True,timeout=240)
    if result.returncode:
        # Neither an interactive launch nor a device action may be retried here.
        error=result.stderr.decode('utf-8',errors='replace')[-1000:]
        raise RuntimeError(f'{args[0]} --check-package exited {result.returncode}. '+error)
    return result.stdout


def _verify(out,report,expected):
    exe=Path(report['exe'])
    if sfx.sha(exe)!=report['sha256']:
        raise ValueError('Output changed before offline checks')
    files=report['files']
    if (set(files)!=(sfx.MEMBERS-{sfx.UPG})|expected.keys()|{sfx.ENTRY,'scsitool.exe'}
            or any(files[name]!=h for name,h in expected.items())
            or files['scsitool.exe']!=sfx.SCSI_SHA):
        raise ValueError('Unexpected package input list')
    verified=out/'verified'
    verified.mkdir()
    with tempfile.TemporaryDirectory(prefix='rx-readback-') as wd:
        cab=Path(wd)/'remix.cab'
        cab.write_bytes(sfx.parse(exe.read_bytes())['cab'])
        sfx.run('expand.exe',['-F:*',cab,verified],wd)
    if sfx.inventory(verified)!=files:
        raise ValueError('Portable EXE readback differs from staged files')
    _check(verified,[sfx.ENTRY,'--check-package'])
    host=json.loads(_check(verified,['runtime/python/python.exe','-I','-B',
                                      'installer/portable_host.py','--check-package']))
    if (host.get('package') is not True or host.get('target')!=TARGET
            or host.get('device_access') is not False or host.get('sony_components')!=len(sfx.PINNED)
            or type(host.get('files')) is not int or host['files']<=0):
        raise ValueError('The extracted coordinator did not confirm the offline package')
    if sfx.inventory(verified)!=files or sfx.sha(exe)!=report['sha256']:
        raise ValueError('Offline checks changed the installed inputs')
    result=dict(exe=str(exe),sha256=report['sha256'],bytes=report['bytes'],files=len(files),
                verified=str(verified),native_check=True,host_check=True,app_files=host['files'],
                target=TARGET,device_access=False,
                updater_launched=False,release_ready=False)
    with (out/'offline-checks.json').open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2)
        f.write('\n')
    return result


def build(source,zig,scsi,compat,app,upstream,out):
    display=sfx.DISPLAY_VERSION.split('.')
    normalized='.'.join(display+['0']) if len(display)==2 else sfx.DISPLAY_VERSION
    if TARGET!=normalized or BUNDLE!=COMPACT_SHA:
        raise ValueError('Inconsistent public installer version or application digest')
    out=Path(out).absolute()
    if out.exists() or out.is_symlink():
        raise ValueError('Use a new output directory')
    with tempfile.TemporaryDirectory(prefix='rx-stage-') as wd:
        assets=Path(wd)/'assets'
        expected=_stage(assets,Path(compat),Path(app),Path(upstream))
        report=sfx.build(source,zig,scsi,assets,out)
    return _verify(out,report,expected)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('source','zig','scsi','compat','app','upstream','out'):
        parser.add_argument('--'+key,type=Path,required=True)
    print(json.dumps(build(**vars(parser.parse_args())),indent=2))
