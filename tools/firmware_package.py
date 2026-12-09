"""Build a target-bound, file-only Sony UPG; no flashing in this builder."""
import hashlib,json,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'installer/firmware'))
import reconcile
from firmware_transaction import engine,validate
from sony_upg import pack,unpack

OWNED={'launcher','sony-cloud-body.js','network/cloud-music','network/cloud-player','firmware-updater.json'}
HISTORY="for d in /data/zx300-remix-* /contents/.zx300-remix-* /contents/ZX300-Remix-*; do if test -e \"$d\"; then echo \"$d\"; if test -d \"$d\"; then /xbin/busybox find \"$d\" -maxdepth 3 -type f | /xbin/busybox grep -E '/(complete|prepared|rolled-back|failed-prewrite|pending|installing|state|receipt.json|journal.json)$' | while read f; do /xbin/busybox sha256sum \"$f\"; done; fi; fi; done | /xbin/busybox sort"
def sha(b):return hashlib.sha256(b).hexdigest()
def owned(path):
    if path not in OWNED:raise ValueError('Unowned firmware destination: '+str(path))
def safe_path(p):
    if not re.fullmatch(r'/[A-Za-z0-9_./@+-]+',p) or '..' in p:raise ValueError('path')
def digest(v):
    if not isinstance(v,str) or not re.fullmatch('[0-9a-f]{64}',v):raise ValueError('digest')
def validate_manifest(m):
    validate(m['files'])
    if m['schema']!=2 or m['route']!='installed-remix-file-upgrade':raise ValueError('Recovery-aware schema 2 required')
    if m['model_id']!='0x23000004':raise ValueError('Unvalidated model')
    if m['system_backup']!='explicit-skip':raise ValueError('Explicit backup choice required')
    if not re.fullmatch('[0-9a-f]{16}',m['id']):raise ValueError('transaction id')
    digest(m['device_sha256']);digest(m['history_sha256'])
    if set(f['path'] for f in m['files'])!=OWNED:raise ValueError('Payload inventory')
    for f in m['files']:
        owned(f['path'])
        if f['before'] is None and f['path']!='firmware-updater.json':raise ValueError('Missing existing Remix file')
    for p,h in m['guards'].items():safe_path(p);digest(h)
    normal={'/bin/nvpflag','/bin/nvpstr','/bin/fwpchk','/emmc@bootimg','/install_update_script/icx_start_update.sh'}
    if not normal.issubset(m['guards']):raise ValueError('Missing normal interface binding')
    if '/data/zx300-remix-first/receipt.json' not in m['guards']:raise ValueError('Missing installed receipt binding')
    required={'/emmc@recovery','/xbin/busybox','/bin/nvpflag','/bin/nvpstr','/bin/fwpchk','/install_update_script/icx_start_update.sh'}
    recovery=m.get('recovery_guards',{})
    if not required.issubset(recovery):raise ValueError('Missing recovery interface binding')
    for p,h in recovery.items():safe_path(p);digest(h)
    if recovery['/emmc@recovery']!=m['guards'].get('/emmc@recovery'):raise ValueError('Recovery partition not bound by host admission')
    if '/emmc@bootimg' not in m['guards']:raise ValueError('Normal boot image binding required')
    if m.get('predecessor') is not None:
        p=m['predecessor'];reconcile.validate(p)
        if p['id']==m['id']:raise ValueError('Cannot reuse failed transaction id')
        backups={'host-backup/'+str(i):f['before'] for i,f in enumerate(m['files']) if f['before']}
        if {n:h for n,h in p['files'].items() if n.startswith('host-backup/')}!=backups:
            raise ValueError('Predecessor originals do not match new before state')

def identity_guards(m,*,recovery=False):
    validate_manifest(m)
    interfaces=m['recovery_guards'] if recovery else m['guards']
    busybox_hash=interfaces['/xbin/busybox'] if recovery else '662be9356f538c6acb8152cd4fa98f5283bff1517d9a0507c38fda74c7632750'
    s=['test "$($B id -u)" = 0',
       'test "$($B sha256sum /xbin/busybox | $B cut -d " " -f1)" = '+busybox_hash,
       '$B grep -Eq "(^| )icx_pm_helper.icx_modelid='+m['model_id']+'( |$)" /proc/cmdline',
       'serial=$($B sed -n "s/.*androidboot.serialno=\\([^ ]*\\).*/\\1/p" /proc/cmdline)',
       'test "$($B printf %s "$serial" | $B sha256sum | $B cut -d " " -f1)" = '+m['device_sha256']]
    for p in (sorted(interfaces) if recovery else ('/bin/nvpflag','/bin/nvpstr','/bin/fwpchk')):
        s.append('test "$($B sha256sum '+p+' | $B cut -d " " -f1)" = '+interfaces[p])
    return '\n'.join(s)+'\n'
def guards(m,*,recovery=False):
    validate_manifest(m)
    s=[identity_guards(m,recovery=recovery),
       'test -f /data/zx300-remix-first/complete && test ! -e /data/zx300-remix-first/rolled-back',
       'test "$('+HISTORY+' | $B sha256sum | $B cut -d " " -f1)" = '+m['history_sha256']]
    for p,h in sorted(m['guards'].items()):
        if recovery:
            # /bin and /xbin belong to the recovery ramdisk in the updater.
            # Normal-boot utilities are still verified from mounted /system.
            if p.startswith(('/bin/','/xbin/')):p='/system'+p
            elif p.startswith('/install_update_script/'):
                # This normal ramdisk path is covered by the exact boot image;
                # its recovery counterpart is independently checked above.
                continue
        s.append('test "$($B sha256sum '+p+' | $B cut -d " " -f1)" = '+h)
    if m.get('predecessor'):s.append(reconcile.device_checks(m['predecessor']))
    return '\n'.join(s)+'\n'

def build(m,payload,out):
    validate_manifest(m);out=Path(out);out.mkdir(exist_ok=False)
    data=json.dumps(m,sort_keys=True,separators=(',',':')).encode();identity=sha(data)
    transaction='/contents/ZX300-FW-'+m['id']
    script=engine(m['files'],system='/system/vendor/rockbox-zx300',transaction=transaction)
    rollback=engine(m['files'],system='/system/vendor/rockbox-zx300',transaction=transaction,mode='rollback')
    (out/'engine.sh').write_text(script,encoding='utf-8',newline='\n')
    (out/'rollback.sh').write_text(rollback,encoding='utf-8',newline='\n')
    (out/'manifest.json').write_bytes(data)
    admission='#!/bin/sh\nset -eu\nB=/xbin/busybox\n'+guards(m)
    (out/'admit.sh').write_text(admission,encoding='utf-8',newline='\n')
    # Mounting belongs to this wrapper, outside the file transaction tested separately.
    wrapper='''#!/bin/sh
set -eu
B=/xbin/busybox
TX=TRANSACTION
own_system=0
own_data=0
rw=0
admitted=0
cancel_owned_update=0
result=failed
stage=identity
logged=0
cleanup() {
 rc=$?
 trap - EXIT HUP INT TERM
 set +e
 if test "$logged" = 1; then $B printf 'stage=%s exit=%s\\n' "$stage" "$rc"; $B sync; fi
 if test "$rw" = 1; then $B sync; $B mount -o remount,ro /system || rc=90; fi
 if test "$own_data" = 1; then $B umount /data || rc=91; fi
 if test "$own_system" = 1; then $B umount /system || rc=92; fi
 if test "$admitted" = 1 && test ! -L "$TX/result" && test ! -L "$TX/result.tmp"; then
   $B printf '%s:%s\\n' "$result" "$rc" > "$TX/result.tmp"
   $B sync
   $B mv "$TX/result.tmp" "$TX/result"
   $B sync
 fi
 if test "$rc" != 0 && test "$cancel_owned_update" = 1; then
   /bin/nvpflag fup -1
   /bin/nvpflag fur 0x47505545
 fi
 exit "$rc"
}
trap cleanup EXIT
trap 'exit 143' HUP INT TERM
EARLYGUARDS
test "$(/bin/nvpflag -x fup)" = 0x70555766
test "$(/bin/nvpstr ufn)" = NW_WM_FW
test -z "$($B pidof HgrmMediaPlayerApp || true)"
test -d "$TX" && test ! -L "$TX"
test ! -L "$TX/admission"
test "$($B cat "$TX/admission")" = IDENTITY
test ! -L "$TX/result" && test ! -L "$TX/result.tmp"
admitted=1
test ! -L "$TX/wrapper.log"
if test -e "$TX/wrapper.log"; then test -f "$TX/wrapper.log"; fi
exec >> "$TX/wrapper.log" 2>&1
logged=1
stage=package-ownership
test -f "$TX/package.bin" && test ! -L "$TX/package.bin"
test ! -L /contents/NW_WM_FW.UPG
test "$($B sha256sum "$TX/package.bin" | $B cut -d ' ' -f1)" = "$($B sha256sum /contents/NW_WM_FW.UPG | $B cut -d ' ' -f1)"
cancel_owned_update=1
initial_phase=$($B cat "$TX/state" 2>/dev/null || true)
case "$initial_phase" in prepared|writing|rolling-back) result=recovery-required;; esac
mountpoint() {
 test ! -L "$1"
 if test ! -e "$1"; then $B mkdir "$1"; fi
 test -d "$1"
}
if ! $B grep -q ' /system ' /proc/mounts; then
 mountpoint /system
 $B mount -t ext4 -o ro /emmc@android /system; own_system=1
fi
if ! $B grep -q ' /data ' /proc/mounts; then
 mountpoint /data
 $B mount -t ext4 -o ro /emmc@usrdata /data; own_data=1
fi
stage=interfaces-and-history
GUARDS
stage=transaction-preflight
test -d "$TX/new" && test ! -L "$TX/new"
test -d "$TX/new/network" && test ! -L "$TX/new/network"
test -d "$TX/host-backup" && test ! -L "$TX/host-backup"
test ! -L "$TX/engine.sh" && test ! -L "$TX/rollback.sh"
test ! -L "$TX/engine.log" && test ! -L "$TX/update-complete"
test ! -L "$TX/state" && test ! -L "$TX/host-backup-complete"
test "$($B sha256sum "$TX/engine.sh" | $B cut -d ' ' -f1)" = ENGINEHASH
test -f "$TX/host-backup-complete"
HOSTBACKUPS
phase=$($B cat "$TX/state" 2>/dev/null || true)
ENGINE="$TX/engine.sh"
intent=apply
if test -e "$TX/rollback.request"; then
 test ! -L "$TX/rollback.request"
 test "$($B cat "$TX/rollback.request")" = IDENTITY
 test "$($B sha256sum "$TX/rollback.sh" | $B cut -d ' ' -f1)" = ROLLBACKHASH
 ENGINE="$TX/rollback.sh"
 intent=rollback
fi
case "$phase" in
 prepared|writing|rolling-back) result=recovery-required ;;
 committed|rolled-back) ;;
 ''|backing-up)
 test "$intent" = apply
stage=extract
EXTRACT
 ;;
 *) exit 21 ;;
esac
stage=mount-system-rw
$B mount -o remount,rw /system
rw=1
stage=file-engine
set +e
$B sh "$ENGINE" >> "$TX/engine.log" 2>&1
code=$?
set -e
if test "$code" != 0 && test "$code" != 10; then
 phase=$($B cat "$TX/state" 2>/dev/null || true)
 case "$phase" in prepared|writing|rolling-back)
   set +e
   $B sh "$ENGINE" >> "$TX/engine.log" 2>&1
   code=$?
   set -e
   ;;
 esac
fi
if test "$code" = 0; then
 $B printf '%s\\n' IDENTITY > "$TX/update-complete"
 $B sync
 result=committed; exit 0
fi
if test "$code" = 10; then
 result=rolled-back
 if test "$intent" = rollback; then exit 0; fi
 exit 10
fi
result=recovery-required
exit 20
'''
    entries=[];extract=[];host=[]
    for i,f in enumerate(m['files']):
        b=(Path(payload)/f['path']).read_bytes()
        if sha(b)!=f['after'] or len(b)!=f['size']:raise ValueError('Payload changed')
        entries.append(b)
        if f['before']:host.append(f'test "$($B sha256sum "$TX/host-backup/{i}" | $B cut -d " " -f1)" = {f["before"]}')
        # All fixed paths pre-created by host. /tmp paths stay below fwpchk limit.
        extract.extend([f'test ! -L "$TX/new/{f["path"]}" && test ! -L "$TX/new/{f["path"]}.part"',
          f'test ! -e /tmp/fu{i} && test ! -L /tmp/fu{i}',
          f'/bin/fwpchk -f /contents/NW_WM_FW.UPG -{i+2} /tmp/fu{i}',
          f'$B head -c {f["size"]} /tmp/fu{i} > "$TX/new/{f["path"]}.part"',
          f'test "$($B sha256sum "$TX/new/{f["path"]}.part" | $B cut -d " " -f1)" = {f["after"]}',
          f'$B mv "$TX/new/{f["path"]}.part" "$TX/new/{f["path"]}"',f'$B rm /tmp/fu{i}'])
    for key,value in [('TRANSACTION',transaction),('IDENTITY',identity),('EARLYGUARDS',identity_guards(m,recovery=True)),('GUARDS',guards(m,recovery=True)),('ENGINEHASH',sha(script.encode())),('ROLLBACKHASH',sha(rollback.encode())),('HOSTBACKUPS','\n'.join(host)),('EXTRACT','\n'.join(extract))]:wrapper=wrapper.replace(key,value)
    (out/'update.sh').write_text(wrapper,encoding='utf-8',newline='\n')
    raw=pack([wrapper.encode(),b'Remix file transaction; no partition image\n']+entries)
    if not unpack(raw)[0].startswith(wrapper.encode()):raise ValueError('Roundtrip')
    (out/'NW_WM_FW.UPG').write_bytes(raw)
    package={'schema':1,'id':m['id'],'manifest_sha256':identity,'upg_sha256':sha(raw),'files':{n:sha((out/n).read_bytes()) for n in ('manifest.json','engine.sh','rollback.sh','admit.sh','update.sh','NW_WM_FW.UPG')}}
    (out/'package.json').write_text(json.dumps(package,indent=2),encoding='utf-8')
    return package
