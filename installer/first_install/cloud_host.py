"""Checks specific to the cloud-only development build on an existing Wampy."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from . import develop, recovery
from .transaction import B
from .archive import file_sha, inspect
from remix import require

CODECS = {
    '/system/lib/libasound.so': 'b090c9448e1f72825b410766ab7e3ecbcb5a55534a47500288755aae5051ac5d',
    '/system/lib/libMtkOmxFlacDec.so': '7f6aafbd785595ef9f1b1cb35608a18b63c3ce6e0cde34363f887752cce2b447',
    '/system/lib/libMtkOmxMp3Dec.so': '48455f9416ec6bbb230a53890495b9685a2e7c2d0e32cc4b0472377f05fe0711',
}


def boot_digest(d):
    boot = d.shell(B+' cat /proc/sys/kernel/random/boot_id')
    require(re.fullmatch('[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',boot), 'Missing boot identity')
    return hashlib.sha256(boot.encode()).hexdigest()


def retained_update(d):
    path = '/contents/NW_WM_FW.UPG'
    state = d.shell('test ! -L '+path+' || exit 1; if test -e '+path+
                    '; then test -f '+path+' && echo present; else echo absent; fi')
    require(state in ('absent','present'), 'Uncertain retained update')
    return recovery.remote_hash(d,path) if state == 'present' else None


def ready(d, fresh=False):
    recovery.verify_files(d, CODECS)
    d.shell('B='+B+r'''
set -eu
test "$(/bin/nvpflag -x fup)" = 0xFFFFFFFF
test "$(/bin/nvpflag -x fur)" = 0x4C504D43
test "$(getprop sys.sony.config)" = adb
test "$($B cat /sys/class/power_supply/usb/online)" = 1
test "$($B cat /sys/class/power_supply/battery/capacity)" -ge 50
test -z "$($B cat /sys/class/android_usb/android0/f_mass_storage/lun*/file)"
test ! -e /contents/ZX300_REMIX_DISABLE
test "$(getprop init.svc.wampy)" = running
$B pidof HgrmMediaPlayerApp >/dev/null
''')
    if fresh:
        d.shell('''for f in /contents/ZX300-* /contents/.zx300-* /data/zx300-* /data/rockbox-zx300 \
/contents/ZX300_REMIX_DISABLE /tmp/zx300-pan-r22/lock /tmp/zx300-launcher.pid; do
 test ! -e "$f" && test ! -L "$f" || exit 1
done''')


def authorize(bundle, m, builds, skip):
    require(builds and skip, 'Cloud installation requires --develop-build NATIVE PAN DEPS and an explicit --skip-system-backup')
    native,pan,deps = builds
    output = subprocess.check_output([
        sys.executable,'-B',str(develop.ROOT/'scripts/package_develop_cloud.py'),
        '--check','--native',native,'--pan',pan,'--deps',deps,'--bundle',bundle
    ],text=True,timeout=150)
    checked = json.loads(output.splitlines()[-1])
    require(checked['source_commit'] == m['source_commit'] and checked['sha256'] == file_sha(bundle)
            and m == inspect(bundle), 'Source or archive changed')
    return checked['sha256']


def verify(d, model, bundle, backup_dir, accept):
    m = inspect(bundle)
    require(m.get('profile') == develop.PROFILE, 'Expected cloud profile')
    root = Path(backup_dir).resolve()
    r = recovery.receipt_for(d,bundle,root,model)
    ready(d)
    require(retained_update(d) == r['upg_sha256'], 'Retained update differs')
    recovery.completed(d,m,r,root)
    boot = boot_digest(d)
    require(boot != r['install_boot_sha256'], 'Activation reboot still required')
    launcher = m['files'][develop.BASE+'launcher']['sha256']
    guard = '''B='''+B+'''
set -eu
S=/data/zx300-remix-first
test -d "$S/trial" && test ! -L "$S/trial" || exit 1
test -f "$S/complete"
test ! -e "$S/rolled-back"
test -f /data/rockbox-zx300/enabled
test "$($B sha256sum "$S/receipt.json" | $B cut -d" " -f1)" = '''+recovery.sha(json.dumps(r).encode())+'''
read p < /tmp/zx300-launcher.pid
case "$p" in ""|*[!0-9]*) exit 1;; esac
test "$($B readlink /proc/$p/exe)" = /system/vendor/rockbox-zx300/launcher
test "$($B sha256sum /proc/$p/exe | $B cut -d" " -f1)" = '''+launcher+'''
test -z "$($B pidof client-audio cloud-player || true)"
test -z "$($B grep zram /proc/swaps || true)"
test ! -e /tmp/zx300-sony-dispatch.lock
test -s /tmp/zx300-cloud-endpoint
$B grep -qx 'ZX300 launcher ready' /data/rockbox-zx300/launcher.log
$B grep -qx 'ZRAM_BOOT disabled-by-build' /data/rockbox-zx300/launcher.log
$B grep -qx 'VAR_SWAP policy=pressure size=16MiB' /data/rockbox-zx300/launcher.log
sony=$($B pidof HgrmMediaPlayerApp)
case "$sony" in ""|*[!0-9]*) exit 1;; esac
test "$($B grep '^Cloud UI ready pid=' /data/rockbox-zx300/launcher.log | $B tail -n 1)" = "Cloud UI ready pid=$sony"
wampy=0
for exe in /proc/[0-9]*/exe; do
 if test "$($B readlink "$exe")" = /system/vendor/unknown321/bin/wampy.zx300-original; then
  wampy=$((wampy+1))
 fi
done
test "$wampy" = 1
'''
    d.shell(guard)
    require(boot_digest(d) == boot, 'Unexpected reboot during verification')
    if accept:
        d.shell(guard+'''
test ! -L "$S/accepted"
test ! -e "$S/accepted"
$B touch "$S/accepted"
$B sync
test -f "$S/accepted"''')
    mode = d.shell('if test -f /data/zx300-remix-first/accepted; then echo accepted; else echo trial; fi')
    require(mode in ('accepted','trial') and (not accept or mode == 'accepted'), 'Acceptance not recorded')
    proof = dict(transaction=r['transaction'], source_commit=m['source_commit'], files=len(m['files']),
                 bundle_sha256=r['bundle_sha256'],boot_sha256=boot,mode=mode)
    if accept:
        recovery.preserve(root/'verified.json',(json.dumps(proof, indent=2)+'\n').encode())
    print(json.dumps(proof))
