"""Recovery wrapper for a self-contained installed-Remix update.

No host staging of engine, backups or application files is required. This route
does not bootstrap stock firmware: stock installation uses the pinned two-stage
boot updater plus the same payload/transaction components.
"""
import hashlib
import gzip
import io
import json
from pathlib import Path
import re
import sys
import tarfile
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from firmware_payload import extract_script, split_archive
from standalone_transaction import script as transaction_script, validate as validate_files
from sony_upg import pack, unpack, HARD_MAX_SIZE
from remix_release import transition,chain,request_name

# Include every retained Remix/firmware namespace, not just the older public
# install prefix. Only the exact, separately authenticated current transaction
# may be omitted on recovery reentry.
HISTORY_NATIVE="""for d in /data/zx300-remix-* /contents/.zx300-* /contents/ZX300-* /contents/RX*; do
 if test \"$d\" = \"$TX\" || test \"$d\" = /data/zx300-remix-native || test \"$d\" = /contents/ZX300-Remix.request || test \"$d\" = /contents/.zx300-native-update.lock; then continue; fi
 if test -e \"$d\" || test -L \"$d\"; then
  echo \"$d\"
  $B stat -c '%F' \"$d\"
  if test -d \"$d\" && test ! -L \"$d\"; then
   $B find \"$d\" -maxdepth 4 -type f | $B grep -E '/(complete|prepared|rolled-back|failed-prewrite|pending|installing|state|result|result.txt|engine-id|receipt.json|journal.json|stage2-started|stage2-committed)$' | while IFS= read -r f; do $B sha256sum \"$f\"; done
  elif test -f \"$d\"; then $B sha256sum \"$d\"; fi
 fi
done | $B sort"""

RECOVERY_REQUIRED={'/emmc@recovery','/xbin/busybox','/bin/nvpflag','/bin/nvpstr',
                   '/bin/fwpchk','/install_update_script/icx_start_update.sh'}
NORMAL_REQUIRED={'/emmc@bootimg','/system/xbin/busybox','/system/bin/fwpchk',
                 '/system/bin/nvpflag','/system/bin/nvpstr',
                 '/system/vendor/sony/bin/HgrmMediaPlayerApp',
                 '/system/vendor/sony/plugins/platforms/libqeglfs.so',
                 '/system/vendor/sony/lib/libSoundServiceFw.so','/system/vendor/sony/lib/libBtMw.so'}


def sha(data): return hashlib.sha256(data).hexdigest()


COMPLETION_FILES={'system/vendor/rockbox-zx300/firmware-checksums.sha256',
                  'system/vendor/rockbox-zx300/firmware-verify.sh'}
ALLOCATION=65536  # Supported FAT allocation unit ceiling; runtime checks it.


def install_files(files):
    """Reuse only hash-identical files whose effective permissions are retained."""
    return [f for f in files if f['path'] in COMPLETION_FILES or f['before']!=f['after']
            or (f['path'].startswith('system/') and f.get('before_mode')!=f['mode'])]


def allocated(size):
    return (size+ALLOCATION-1)//ALLOCATION*ALLOCATION


def space_budget(files, archive_bytes, script_bytes):
    """Bound one forward attempt and its rollback; never credit deleted old TXs.

    Keep UPG throughout. Remove only the verified current compressed scratch
    after all staged files verify, before backups/writes. Reserve both a failed
    temporary copy and a rollback temporary copy; round all files to FAT units.
    """
    active=install_files(files)
    for f in active:
        if f['before'] and (type(f.get('before_size')) is not int or not 0<=f['before_size']<=128*1024**2):
            raise ValueError('Missing/invalid original file size for space admission')
    if not 0<archive_bytes<=480*1024**2 or not 0<script_bytes<=16*1024**2:
        raise ValueError('Invalid bounded archive/scripts')
    staged=sum(allocated(f['size']) for f in active)
    backup=sum(allocated(f['before_size']) for f in active if f['before'])
    contents=[f for f in active if f['path'].startswith('contents/')]
    growth=sum(max(0,allocated(f['size'])-allocated(f['before_size'] if f['before'] else 0)) for f in contents)
    new_temp=max((allocated(f['size']) for f in active),default=0)
    old_temp=max((allocated(f['before_size']) for f in active if f['before']),default=0)
    parents=set()
    for f in active:
        parts=f['path'].split('/')[:-1]
        parents.update('/'.join(parts[:i]) for i in range(1,len(parts)+1))
    # Both staging and target directories, metadata and small journal files.
    overhead=(2*len(parents)+64)*ALLOCATION+2*allocated(script_bytes)
    extract_peak=allocated(archive_bytes)+staged+8*1024**2
    write_peak=staged+backup+growth+2*new_temp+old_temp
    work=16*1024**2+overhead+max(extract_peak,write_peak)
    # Conservative bounded script envelope avoids a manifest/script size cycle.
    upg=allocated(archive_bytes)+16*1024**2
    skip=allocated(upg+work+64*1024**2)
    return dict(schema=1,allocation_bytes=ALLOCATION,upg_bound_bytes=upg,
                staged_bytes=staged,backup_bytes=backup,growth_bytes=growth,
                peak_work_bytes=work,safety_bytes=64*1024**2,
                skip_bytes=skip,full_bytes=skip+838860800,
                installed_files=len(active),reused_files=len(files)-len(active))


def validate(p):
    from sony_models import model_info
    transition(p)
    model_info(p.get('model_id'))
    if not re.fullmatch('[0-9a-f]{16}',p.get('id','')):
        raise ValueError('Invalid identity/model profile')
    for name in ('device_sha256','usb_serial_sha256','history_sha256','installed_receipt_sha256'):
        if not re.fullmatch('[0-9a-f]{64}',p.get(name,'')):raise ValueError('Missing identity/history binding')
    for name,required in (('recovery',RECOVERY_REQUIRED),('normal',NORMAL_REQUIRED)):
        values=p.get(name,{})
        if not required<=values.keys():raise ValueError('Missing '+name+' interfaces')
        for path,digest in values.items():
            if not re.fullmatch(r'/[A-Za-z0-9_./@-]+',path) or '..' in path:raise ValueError('Unsafe guard path')
            if not re.fullmatch('[0-9a-f]{64}',digest):raise ValueError('Bad interface hash')
    if p.get('system_bytes')!=838860800:raise ValueError('Unvalidated system partition geometry')
    if p.get('history_schema')!=2:raise ValueError('Incomplete historical transaction inventory')
    # Space limits are derived from the authenticated file inventory, not supplied
    # by the caller. Legacy values in research profiles are ignored.


def request_script(p,manifest_sha):
    validate(p)
    if not re.fullmatch('[0-9a-f]{64}',manifest_sha):raise ValueError('Invalid manifest identity')
    return '''REQUEST=/contents/'''+request_name(p)+'''
test -f "$REQUEST"
test ! -L "$REQUEST"
test "$($B stat -c %s "$REQUEST")" -le 256
test "$($B wc -l < "$REQUEST")" = 6
exec 3< "$REQUEST"
IFS= read -r format <&3
IFS= read -r package <&3
IFS= read -r nonce <&3
IFS= read -r backup_mode <&3
IFS= read -r usb_hash <&3
IFS= read -r request_upg <&3
exec 3<&-
test "$format" = RX1
test "$package" = '''+p['id']+'''
test "${#nonce}" = 64
test "${#usb_hash}" = 64
test "${#request_upg}" = 64
test "$usb_hash" = '''+p['usb_serial_sha256']+'''
case "$nonce$usb_hash$request_upg" in *[!0-9a-f]*) exit 31;; esac
case "$backup_mode" in full|explicit-skip) ;; *) exit 32;; esac
$B printf 'RX1\\n%s\\n%s\\n%s\\n%s\\n%s\\n' "$package" "$nonce" "$backup_mode" "$usb_hash" "$request_upg" | $B cmp - "$REQUEST"
test -f /contents/NW_WM_FW.UPG
test ! -L /contents/NW_WM_FW.UPG
test "$($B sha256sum /contents/NW_WM_FW.UPG | $B cut -d ' ' -f1)" = "$request_upg"
MANIFEST='''+manifest_sha+'\n'


def extract_entry(index,data,name):
    if not re.fullmatch(r'[a-z-]+\.sh',name):raise ValueError('Invalid script entry name')
    padded=data.ljust((len(data)+4095)//4096*4096,b'\0')
    return f'''test ! -e "$TX/e{index}"
test ! -L "$TX/e{index}"
/bin/fwpchk -f /contents/NW_WM_FW.UPG -{index} "$TX/e{index}"
test "$($B stat -c %s "$TX/e{index}")" = {len(padded)}
test "$($B sha256sum "$TX/e{index}" | $B cut -d ' ' -f1)" = {sha(padded)}
test ! -e "$TX/{name}"
test ! -L "$TX/{name}"
$B head -c {len(data)} "$TX/e{index}" > "$TX/{name}"
test "$($B sha256sum "$TX/{name}" | $B cut -d ' ' -f1)" = {sha(data)}
'''


def reentry_script(rollback, before_checks):
    """Reentry is rollback-only. A fresh activation/forward resume is never made.

    The caller has checked recovery/system interfaces, the current request and
    all prior history before entering this block. The rollback script itself is
    pinned in entry zero; mutable files on USB cannot supply executable code.
    """
    return '''if test -e "$TX"; then
 test -d "$TX"
 test ! -L "$TX"
 test -f "$TX/request.txt"
 test ! -L "$TX/request.txt"
 $B cmp "$REQUEST" "$TX/request.txt"
 test ! -L "$TX/recovery-result.txt"
 if test -e "$TX/recovery-result.txt"; then test -f "$TX/recovery-result.txt"; fi
 test ! -L "$TX/rollback.log"
 if test -e "$TX/rollback.log"; then test -f "$TX/rollback.log"; fi
 test ! -e "$TX/result.txt"
 test ! -L "$TX/result.txt"
 phase=none
 test ! -L "$TX/state"
 if test -e "$TX/state"; then
  test -f "$TX/state"
  phase=$($B cat "$TX/state")
 fi
 case "$phase" in
 none|backing-up)
  # No destination could have changed yet. Prove this before stopping.
@@BEFORE@@
  owned=1
  exit 11
  ;;
 prepared|writing|rolling-back|committed|rolled-back)
  test -f "$TX/rollback.sh"
  test ! -L "$TX/rollback.sh"
  test "$($B sha256sum "$TX/rollback.sh" | $B cut -d ' ' -f1)" = @@ROLLBACK@@
  owned=1
  $B mount -o remount,rw /system
  system_rw=1
  set +e
  $B sh "$TX/rollback.sh" >> "$TX/rollback.log" 2>&1
  recovery_code=$?
  set -e
  test "$recovery_code" = 10 || exit 95
  exit 10
  ;;
 *) exit 36;;
 esac
fi
'''.replace('@@BEFORE@@',before_checks).replace('@@ROLLBACK@@',sha(rollback))


def backup_checks(p,files):
    tx='/contents/RX'+p['id']
    rows=[p['normal']['/emmc@bootimg']+'  '+tx+'/boot-before.img']
    rows += [f['before']+'  '+tx+'/backup/'+str(i) for i,f in enumerate(install_files(files)) if f['before']]
    return '\n'.join(rows)+'\n'


def wrapper(p,files,spec,engine,rollback,manifest_sha,checks_hash):
    validate(p);validate_files(files)
    active=install_files(files)
    budget=space_budget(files,spec['size'],len(engine)+len(rollback))
    tx='/contents/RX'+p['id']
    early=['test "$($B id -u)" = 0',
           '$B grep -Eq "(^| )icx_pm_helper.icx_modelid='+p['model_id']+'( |$)" /proc/cmdline',
           'serial=$($B sed -n "s/.*androidboot.serialno=\\([^ ]*\\).*/\\1/p" /proc/cmdline)',
           'test "$($B printf %s "$serial" | $B sha256sum | $B cut -d \' \' -f1)" = '+p['device_sha256']]
    for path,digest in sorted(p['recovery'].items()):
        early.append(f'test "$($B sha256sum {path} | $B cut -d \' \' -f1)" = {digest}')
    normal=[]
    for path,digest in sorted(p['normal'].items()):
        normal.append(f'test "$($B sha256sum {path} | $B cut -d \' \' -f1)" = {digest}')
    before=[]
    parents=set()
    for row in files:
        parts=row['path'].split('/')[:-1]
        parents.update('/'+'/'.join(parts[:i]) for i in range(1,len(parts)+1))
    for parent in sorted(parents):
        before += [f'test ! -L {parent}',f'if test -e {parent}; then test -d {parent}; fi']
    space=['system_need=16777216']
    for row in files:
        path='/'+row['path']
        before.append(f'test ! -L {path}')
        if row['before']:
            before.append(f'test -f {path}')
            before.append(f'test "$($B sha256sum {path} | $B cut -d \' \' -f1)" = {row["before"]}')
            if row in active:
                before.append(f'test "$($B stat -c %s {path})" = {row["before_size"]}')
            elif path.startswith('/system/'):
                before.append(f'test "$($B stat -c %a {path})" = {row["mode"]:o}')
        else:before.append(f'test ! -e {path}')
        if row in active and row['path'].startswith('system/'):
            if row['before']:
                space += [f'old_size=$($B stat -c %s {path})',f'growth=$(({row["size"]} - old_size))',
                          'if test "$growth" -gt 0; then system_need=$((system_need + growth)); fi']
            else:space.append(f'system_need=$((system_need + {row["size"]}))')
    largest=max((max(f['size'],f.get('before_size',0)) for f in active if f['path'].startswith('system/')),default=0)
    space += [f'system_need=$((system_need + {largest}))',
              'system_free=$($B df -k /system | $B awk \'END{print $4}\')',
              'case "$system_free" in \'\'|*[!0-9]*) exit 39;; esac',
              'test "$((system_free * 1024))" -ge "$system_need"']
    head='''#!/bin/sh
set -eu
umask 077
B=/xbin/busybox
TX=@@TX@@
own_system=0
own_data=0
system_rw=0
data_rw=0
owned=0
request_owned=0
committed=0
cleanup() {
 rc=$?
 trap - EXIT HUP INT TERM
 set +e
 if test "$rc" != 0 && test "$committed" = 1; then
   $B sh "$TX/rollback.sh" >> "$TX/rollback.log" 2>&1
   rollback_rc=$?
   test "$rollback_rc" = 10 || rc=95
 fi
 $B sync
 if test "$system_rw" = 1; then $B mount -o remount,ro /system || rc=90; fi
 if test "$data_rw" = 1; then $B mount -o remount,ro /data || rc=91; fi
 if test "$own_data" = 1; then $B umount /data || rc=92; fi
 if test "$own_system" = 1; then $B umount /system || rc=93; fi
 if test "$owned" = 1; then
   $B printf 'exit=%s\\n' "$rc" >> "$TX/recovery-result.txt"
   outcome=
   if test "$rc" = 10; then outcome=rolled-back; fi
   if test "$rc" = 11; then outcome=stopped-before-write; fi
   if test -n "$outcome" && test ! -e "$TX/result.txt" && test ! -L "$TX/result.txt" && test ! -e "$TX/result.part" && test ! -L "$TX/result.part"; then
     (set -C; $B printf 'RXR1\\n%s\\n%s\\n%s\\n%s\\n' "$package" "$nonce" "$outcome" "$MANIFEST" > "$TX/result.part") && $B sync && $B mv "$TX/result.part" "$TX/result.txt"
   fi
   $B sync
 fi
 if test "$rc" != 0 && test "$request_owned" = 1; then
   /bin/nvpflag fup -1
   /bin/nvpflag fur 0x47505545
 fi
 exit "$rc"
}
trap cleanup EXIT
trap 'exit 143' HUP INT TERM
@@EARLY@@
test "$(/bin/nvpflag -x fup)" = 0x70555766
test "$(/bin/nvpstr ufn)" = NW_WM_FW
test -z "$($B pidof HgrmMediaPlayerApp || true)"
@@REQUEST@@
test ! -L /contents/.zx300-native-update.lock
if test -e /contents/.zx300-native-update.lock; then test -f /contents/.zx300-native-update.lock; fi
exec 8>/contents/.zx300-native-update.lock
$B flock -n 8
request_owned=1
capacity=$($B cat /sys/class/power_supply/battery/capacity)
case "$capacity" in ''|*[!0-9]*) exit 33;; esac
test "$capacity" -ge 50
test "$capacity" -le 100
test ! -L "$TX"
for mount in /system /data; do
 test ! -L "$mount"
 if test ! -e "$mount"; then $B mkdir "$mount"; fi
 test -d "$mount"
done
test -z "$($B grep ' /system ' /proc/mounts || true)"
test -z "$($B grep ' /data ' /proc/mounts || true)"
$B mount -t ext4 -o ro /emmc@android /system
own_system=1
$B mount -t ext4 -o ro /emmc@usrdata /data
own_data=1
@@NORMAL@@
test -f /data/zx300-remix-first/complete
test ! -e /data/zx300-remix-first/rolled-back
test "$($B sha256sum /data/zx300-remix-first/receipt.json | $B cut -d ' ' -f1)" = @@RECEIPT@@
@@NATIVEOWNER@@
test "$(@@HISTORY@@ | $B sha256sum | $B cut -d ' ' -f1)" = @@HISTORYHASH@@
@@REENTRY@@
test ! -e /data/zx300-remix-native
test ! -L /data/zx300-remix-native
@@BEFORE@@
@@SYSTEMSPACE@@
allocation=$($B stat -f -c %S /contents)
case "$allocation" in ''|*[!0-9]*) exit 34;; esac
test "$allocation" -gt 0
test "$allocation" -le 65536
need=@@SKIPSPACE@@
if test "$backup_mode" = full; then need=@@FULLSPACE@@; fi
free=$($B df -k /contents | $B awk 'END{print $4}')
case "$free" in ''|*[!0-9]*) exit 34;; esac
upg_size=$($B stat -c %s /contents/NW_WM_FW.UPG)
test "$upg_size" -le @@UPGBOUND@@
test "$((free * 1024 + upg_size))" -ge "$need"
$B mkdir "$TX"
owned=1
$B cp "$REQUEST" "$TX/request.txt"
$B cmp "$REQUEST" "$TX/request.txt"
$B cat /proc/sys/kernel/random/boot_id > "$TX/recovery-boot-id"
$B printf '%s\\n' "$backup_mode" > "$TX/system-backup-policy"
$B dd if=/emmc@bootimg of="$TX/boot-before.img" bs=1048576
test "$($B stat -c %s "$TX/boot-before.img")" = 16777216
test "$($B sha256sum "$TX/boot-before.img" | $B cut -d ' ' -f1)" = @@BOOT@@
if test "$backup_mode" = full; then
 original=$($B sha256sum /emmc@android | $B cut -d ' ' -f1)
 $B dd if=/emmc@android of="$TX/system-before.img" bs=1048576
 test "$($B stat -c %s "$TX/system-before.img")" = 838860800
 test "$($B sha256sum "$TX/system-before.img" | $B cut -d ' ' -f1)" = "$original"
 $B printf '%s  system-before.img\\n' "$original" > "$TX/system-before.sha256"
fi
$B sync
@@SCRIPTS@@
@@PAYLOAD@@
test ! -e "$TX/staging"
test ! -L "$TX/staging"
$B mkdir "$TX/staging"
$B tar xzf "$TX/payload.tar.gz" -C "$TX/staging"
test ! -e "$TX/new"
test ! -L "$TX/new"
$B mv "$TX/staging/payload" "$TX/new"
@@STAGEDCHECKS@@
# This is authenticated scratch of this new transaction, never an old backup.
$B sync
$B rm "$TX/payload.tar.gz"
$B sync
$B mount -o remount,rw /system
system_rw=1
set +e
$B sh "$TX/engine.sh" > "$TX/engine.log" 2>&1
code=$?
set -e
if test "$code" != 0; then
 set +e
 $B sh "$TX/rollback.sh" >> "$TX/rollback.log" 2>&1
 rollback_code=$?
 set -e
 test "$rollback_code" = 10 || exit 95
 exit 10
fi
committed=1
$B mount -o remount,rw /data
data_rw=1
$B mkdir /data/zx300-remix-native
$B printf '%s\\n' @@BOOT@@ > /data/zx300-remix-native/boot.sha256
$B printf '%s' '@@BACKUPCHECKS@@' > /data/zx300-remix-native/backups.sha256
if test "$backup_mode" = full; then
 $B printf '%s  %s/system-before.img\\n' "$original" "$TX" >> /data/zx300-remix-native/backups.sha256
fi
$B sha256sum -c /data/zx300-remix-native/backups.sha256 > "$TX/backup-verify.log" 2>&1
$B printf 'RXP1\\n%s\\n%s\\n%s\\n%s\\n' "$package" "$nonce" "$MANIFEST" @@CHECKSHASH@@ > /data/zx300-remix-native/pending.part
$B chmod 600 /data/zx300-remix-native/pending.part
$B sync
$B mv /data/zx300-remix-native/pending.part /data/zx300-remix-native/pending
$B sync
exit 0
'''
    # The pinned current TX (not the metadata being written) owns reentry.
    # Power loss can truncate any of these files after commit. Preserve bytes
    # verbatim; none are rollback inputs. The pinned engine validates every
    # original backup/destination before restoring, and never resumes forward.
    native_owner='''test ! -L /data/zx300-remix-native
if test -e /data/zx300-remix-native; then
 test -d /data/zx300-remix-native
 test -d "$TX"
 test ! -L "$TX"
 test -f "$TX/request.txt"
 test ! -L "$TX/request.txt"
 $B cmp "$REQUEST" "$TX/request.txt"
 test -f "$TX/state"
 test ! -L "$TX/state"
 case "$($B cat "$TX/state")" in committed|rolling-back|rolled-back) ;; *) exit 37;; esac
 for item in /data/zx300-remix-native/* /data/zx300-remix-native/.[!.]* /data/zx300-remix-native/..?*; do
  test ! -L "$item"
  if test ! -e "$item"; then continue; fi
  test -f "$item"
  case "$item" in
   */pending|*/pending.part|*/boot.sha256|*/backups.sha256) : ;;
   *) exit 38;;
  esac
 done
fi
'''
    head,native_owner,history=chain(p,head,native_owner,HISTORY_NATIVE)
    replacements={'TX':tx,'EARLY':'\n'.join(early),'REQUEST':request_script(p,manifest_sha),
                  'NORMAL':'\n'.join(normal),'RECEIPT':p['installed_receipt_sha256'],
                  'HISTORY':history,'HISTORYHASH':p['history_sha256'],'BEFORE':'\n'.join(before),
                  'SYSTEMSPACE':'\n'.join(space),
                  'NATIVEOWNER':native_owner,'REENTRY':reentry_script(rollback,'\n'.join(before)),
                  'BACKUPCHECKS':backup_checks(p,files),
                  'SKIPSPACE':str(budget['skip_bytes']),'FULLSPACE':str(budget['full_bytes']),
                  'UPGBOUND':str(budget['upg_bound_bytes']),
                  'STAGEDCHECKS':'\n'.join(f'test "$($B sha256sum "$TX/new/{f["path"]}" | $B cut -d \' \' -f1)" = {f["after"]}' for f in active),
                  'BOOT':p['normal']['/emmc@bootimg'],'CHECKSHASH':checks_hash,
                  'SCRIPTS':extract_entry(2,engine,'engine.sh')+extract_entry(3,rollback,'rollback.sh'),
                  'PAYLOAD':extract_script(spec,transaction=tx,first_index=4)}
    for name,value in replacements.items():head=head.replace('@@'+name+'@@',value)
    if '@@' in head:raise ValueError('Unexpanded wrapper template')
    return head


def validate_archive(archive,files,*,delta=False):
    validate_files(files)
    checksum_path='system/vendor/rockbox-zx300/firmware-checksums.sha256'
    verifier_path='system/vendor/rockbox-zx300/firmware-verify.sh'
    canonical_checks=''.join(f['after']+'  /'+f['path']+'\n' for f in sorted(files,key=lambda row:row['path']) if f['path']!=checksum_path).encode()
    verifier=(Path(__file__).resolve().parents[1]/'installer/native/device-verify.sh').read_bytes().replace(b'\r\n',b'\n')
    # Validate every tar member and byte against the fixed destination inventory.
    expected={'payload/'+f['path']:f for f in (install_files(files) if delta else files)}
    with tarfile.open(archive) as tar:
        members=tar.getmembers()
        if len(members)!=len(expected)+1 or {m.name for m in members}!={'manifest.json'}|set(expected):
            raise ValueError('Archive inventory mismatch')
        for member in members:
            if not member.isfile():raise ValueError('Non-regular payload entry')
            if member.name=='manifest.json':
                if member.size>8*1024**2:raise ValueError('Oversized payload metadata')
                continue
            f=expected[member.name]
            data=tar.extractfile(member).read()
            if member.size!=f['size'] or member.mode!=f['mode'] or sha(data)!=f['after']:
                raise ValueError('Archive payload changed')
            if f['path']==checksum_path and data!=canonical_checks:raise ValueError('Incomplete or noncanonical completion checksums')
            if f['path']==verifier_path and data!=verifier:raise ValueError('Unrecognized normal-boot verifier')
    if not {checksum_path,verifier_path}<={f['path'] for f in files}:
        raise ValueError('Missing normal-boot checksum inventory')


def delta_archive(source,files,output):
    """Derive a deterministic subset only after validating the COMPLETE input."""
    validate_archive(source,files)
    keep={'manifest.json'}|{'payload/'+f['path'] for f in install_files(files)}
    with tarfile.open(source) as src, Path(output).open('xb') as raw:
        with gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0) as gz:
            with tarfile.open(fileobj=gz,mode='w|',format=tarfile.USTAR_FORMAT) as dst:
                for member in src.getmembers():
                    if member.name in keep:
                        dst.addfile(member,io.BytesIO(src.extractfile(member).read()))
    validate_archive(output,files,delta=True)


def verify_built_package(directory):
    """Reproduce executable entries and verify every payload before embedding.

    A valid UPG envelope alone is not evidence of the installer it contains.
    Metadata cannot turn an unrelated, structurally valid UPG into this route.
    """
    from firmware_payload import validate_spec
    directory=Path(directory)
    for name in ('manifest.json','native-package.json','NW_WM_FW.UPG'):
        path=directory/name
        if path.is_symlink() or not path.is_file():raise ValueError('Invalid package file type')
    raw_manifest=(directory/'manifest.json').read_bytes()
    manifest=json.loads(raw_manifest)
    metadata=json.loads((directory/'native-package.json').read_text(encoding='utf-8'))
    identity=sha(raw_manifest)
    if manifest.get('schema')!=1 or manifest.get('route')!='installed-remix-self-contained':
        raise ValueError('Unknown device route')
    p=manifest['profile'];files=manifest['files'];spec=manifest['archive']
    validate(p);validate_files(files);validate_spec(spec,4)
    if metadata.get('schema')!=1 or metadata.get('route')!='self-contained-native' or metadata.get('completion')!='RXR1':
        raise ValueError('Invalid native metadata')
    active=install_files(files)
    tx='/contents/RX'+p['id']
    engine=transaction_script(active,transaction=tx).encode()
    rollback=transaction_script(active,transaction=tx,rollback=True).encode()
    budget=space_budget(files,spec['size'],len(engine)+len(rollback))
    expected={'manifest_sha256':identity,'id':p['id'],'model_id':p['model_id'],
              'space_skip_bytes':budget['skip_bytes'],'space_full_bytes':budget['full_bytes'],
              'space_budget':budget,
              'usb_serial_sha256':p.get('usb_serial_sha256',''),
              'superseded_upg_sha256':p.get('superseded_upg_sha256',''),
              'files':len(files),'stock_first_install':False}
    if any(metadata.get(k)!=v for k,v in expected.items()):raise ValueError('Manifest/metadata binding mismatch')
    path=directory/'NW_WM_FW.UPG'
    if not 0<path.stat().st_size<=min(HARD_MAX_SIZE,budget['upg_bound_bytes']):raise ValueError('UPG outside supported size')
    raw=path.read_bytes()
    if sha(raw)!=metadata.get('upg_sha256'):raise ValueError('UPG hash mismatch')
    entries=unpack(raw,max_size=HARD_MAX_SIZE)
    if len(entries)!=4+len(spec['chunks']):raise ValueError('UPG entry count mismatch')
    checks=next((f['after'] for f in files if f['path']=='system/vendor/rockbox-zx300/firmware-checksums.sha256'),None)
    if checks is None:raise ValueError('Missing completion checksums')
    expected_entries=[wrapper(p,files,spec,engine,rollback,identity,checks).encode(),
                      b'Remix standalone file update; normal boot receipt required\n',engine,rollback]
    for actual,wanted in zip(entries,expected_entries):
        if actual!=wanted.ljust((len(wanted)+4095)//4096*4096,b'\0'):
            raise ValueError('UPG executable differs from checked implementation')
    with tempfile.TemporaryDirectory(prefix='rx-package-verify-') as tmp:
        archive=Path(tmp)/'payload.tar.gz';digest=hashlib.sha256()
        with archive.open('xb') as out:
            for actual,row in zip(entries[4:],spec['chunks']):
                if len(actual)!=row['padded_size'] or sha(actual)!=row['padded_sha256']:
                    raise ValueError('UPG chunk/padding mismatch')
                data=actual[:row['size']]
                if sha(data)!=row['sha256']:raise ValueError('UPG chunk mismatch')
                out.write(data);digest.update(data)
        if archive.stat().st_size!=spec['size'] or digest.hexdigest()!=spec['sha256']:
            raise ValueError('UPG payload mismatch')
        validate_archive(archive,files,delta=True)
    return metadata


def build(profile,archive,files,output):
    validate(profile);validate_files(files)
    archive=Path(archive);output=Path(output)
    validate_archive(archive,files)
    checks=next(f['after'] for f in files if f['path']=='system/vendor/rockbox-zx300/firmware-checksums.sha256')
    tx='/contents/RX'+profile['id']
    active=install_files(files)
    engine=transaction_script(active,transaction=tx).encode()
    rollback=transaction_script(active,transaction=tx,rollback=True).encode()
    with tempfile.TemporaryDirectory(prefix='rx-delta-') as tmp:
        delta=Path(tmp)/'payload.tar.gz'
        delta_archive(archive,files,delta)
        chunks,spec=split_archive(delta)
    budget=space_budget(files,spec['size'],len(engine)+len(rollback))
    manifest=json.dumps({'schema':1,'route':'installed-remix-self-contained','profile':profile,
                         'files':files,'archive':spec},sort_keys=True,separators=(',',':')).encode()
    identity=sha(manifest)
    code=wrapper(profile,files,spec,engine,rollback,identity,checks).encode()
    raw=pack([code,b'Remix standalone file update; normal boot receipt required\n',engine,rollback]+chunks,max_size=HARD_MAX_SIZE)
    if len(raw)>budget['upg_bound_bytes']:raise ValueError('UPG exceeds calculated space envelope')
    if unpack(raw,max_size=HARD_MAX_SIZE)[0].rstrip(b'\0')!=code:raise ValueError('UPG roundtrip failure')
    output.mkdir(exist_ok=False)
    for name,data in [('NW_WM_FW.UPG',raw),('manifest.json',manifest),('update.sh',code),('engine.sh',engine),('rollback.sh',rollback)]:
        (output/name).write_bytes(data)
    result={'schema':1,'route':'self-contained-native','completion':'RXR1','id':profile['id'],
            'model_id':profile['model_id'],'upg_sha256':sha(raw),'manifest_sha256':identity,
            'usb_serial_sha256':profile.get('usb_serial_sha256',''),
            'superseded_upg_sha256':profile.get('superseded_upg_sha256',''),
            'space_skip_bytes':budget['skip_bytes'],'space_full_bytes':budget['full_bytes'],
            'space_budget':budget,
            'stock_first_install':False,'device_tested':False,'files':len(files)}
    (output/'native-package.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result
