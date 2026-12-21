"""Pure generation of a fixed four-file restoration to an audited baseline.

This is a separate recovery edge, not a source upgrade or a firmware updater.
The caller must supply validated identity/history admission and immutable local
evidence. No device I/O, activation, old receipt mutation or history exclusion
is performed here. The generated wrapper keeps the existing two global locks
and delegates all file writes and reverse recovery to standalone_transaction.
"""
import hashlib
import json
import re

from source_engine import BUSYBOX, CATALOG_IDLE, FIELDS, PAN_IDLE, transaction
from source_verify import BASE, ENTRY_PATHS

PATHS = ENTRY_PATHS[:4]
MODES = (0o755, 0o755, 0o644, 0o755)
CHECKS = BASE + 'firmware-checksums.sha256'


def _hex(value, length=64):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{%d}' % length, value):
        raise ValueError('Invalid restore identity')
    return value


def paths(ident):
    _hex(ident, 16)
    return ('/tmp/zx-restore-' + ident, '/data/zx300-remix-restore-' + ident,
            '/' + BASE + 'restore-' + ident)


def validate(rows):
    if (not isinstance(rows, list) or len(rows) != 4 or
            not all(isinstance(r, dict) and set(r) == FIELDS for r in rows) or
            tuple(r['path'] for r in rows) != PATHS):
        raise ValueError('Restore exactly the four fixed files in archive order')
    for i, row in enumerate(rows):
        _hex(row['before'])
        _hex(row['after'])
        if (type(row['before_mode']) is not int or
                row['before_mode'] not in ((0o600, 0o644) if i == 2 else (0o755,)) or
                type(row['mode']) is not int or row['mode'] != MODES[i] or
                any(type(row[k]) is not int or not 0 < row[k] < 12 * 1024**2
                    for k in ('before_size', 'size'))):
            raise ValueError('Invalid measured file metadata or baseline permissions')
    transaction.validate(rows)


def generate(ident, rows, guards, pending_hash, baseline_checks_hash, rollback=False):
    """Return shell bytes; guards is trusted host-generated read-only admission.

    The pending record is supplied and archived by the coordinator. The old
    checksum table is pinned but never replaced. A rollback restores measured
    before permissions (including a 0600 JS file), not assumed baseline modes.
    """
    stage, private, tx = paths(ident)
    _hex(pending_hash)
    _hex(baseline_checks_hash)
    validate(rows)
    if (type(rollback) is not bool or not isinstance(guards, str) or
            not guards.strip() or '\0' in guards or '\r' in guards):
        raise ValueError('Expected trusted restore admission')
    identity = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    parts = ['#!/system/xbin/busybox sh\nset -eu\numask 077\nB=' + BUSYBOX,
             f'TX={tx}\nSTAGE={stage}\nPRIVATE={private}\nIDENTITY={identity}\n'
             f'PENDING_SHA={pending_hash}\nCHECKS=/{CHECKS}\nCHECKS_SHA={baseline_checks_hash}\n'
             f'LAUNCHER=/{PATHS[3]}\nLAUNCHER_OLD={rows[3]["before"]}\nLAUNCHER_NEW={rows[3]["after"]}',
             _FUNCTIONS.replace('@IDLE@', PAN_IDLE + '\n' + CATALOG_IDLE)]
    for side in ('before', 'after', 'mixed', 'backups', 'staging', 'copy_new'):
        parts.append(side + '() {')
        for i, row in enumerate(rows):
            path = row['path']
            before = f'{row["before"]} {row["before_size"]} {row["before_mode"]:o}'
            after = f'{row["after"]} {row["size"]} {row["mode"]:o}'
            if side == 'before':
                line = f'item /{path} {before}'
            elif side == 'after':
                line = f'item /{path} {after}'
            elif side == 'mixed':
                line = f'item /{path} {before} || item /{path} {after}'
            elif side == 'backups':
                line = f'item "$TX/backup/{i}" {before}'
            elif side == 'staging':
                line = (f'check "$STAGE/new/{path}" {row["after"]}\n'
                        f' test "$($B stat -c %s "$STAGE/new/{path}")" = {row["size"]}')
            else:
                line = (f'$B cp "$STAGE/new/{path}" "$TX/new/{path}"\n'
                        f' check "$TX/new/{path}" {row["after"]}')
            parts.append(' ' + line)
        parts.append('}')

    def embedded(undo):
        # A fresh child shell retains errexit even when the parent inspects
        # its status. Never execute a script taken from the device archive.
        body = transaction.script(rows, transaction=tx, rollback=undo, busybox=BUSYBOX)
        return "$B sh -s <<'ZX_ENGINE_EOF'\n" + body + 'ZX_ENGINE_EOF'

    parts.extend(['undo_engine() {', embedded(True), '}', _RECOVERY,
                  'admit() (\nset -eu\n' + guards + '\n)', _LOCKS])
    if rollback:
        parts.append(_ROLLBACK)
    else:
        reserve = 16 * 1024**2 + sum(r['before_size'] + r['size'] +
                  max(0, r['size'] - r['before_size']) for r in rows)
        reserve += max(max(r['before_size'], r['size']) for r in rows)
        parts.extend([_APPLY.replace('@FREE@', str((reserve + 1023) // 1024)), embedded(False),
                      '''read_only
test "$($B cat "$TX/state")" = committed
after
dir "$TX/backup"
backups
baseline_table
restore_enabled
armed=0
echo RESTORE_COMMITTED'''])
    return ('\n'.join(parts) + '\n').encode('ascii')


_FUNCTIONS = r'''EN=/data/rockbox-zx300/enabled
SAVED=$PRIVATE/enabled.saved
PIDFILE=/tmp/zx300-launcher.pid
LAUNCH_LOCK=/tmp/zx300-launcher.lock
absent() { test ! -e "$1" && test ! -L "$1"; }
regular() { test -f "$1" && test ! -L "$1"; }
dir() { test -d "$1" && test ! -L "$1"; }
digest() { $B sha256sum "$1" | $B cut -d ' ' -f1; }
marker() { regular "$1" && test "$($B stat -c %a:%u:%h "$1")" = 600:0:1; }
check() { regular "$1" && test "$(digest "$1")" = "$2"; }
item() {
 regular "$1" && test "$($B stat -c %s:%a:%u:%h "$1")" = "$3:$4:0:1" &&
 test "$(digest "$1")" = "$2"
}
system_is() {
 $B awk -v mode="$1" '$2=="/system" {n++; if ($1=="/emmc@android" && $3=="ext4" && index("," $4 ",", "," mode ",")) ok++} END {exit !(n==1 && ok==1)}' /proc/mounts
}
read_only() {
 sync_error=0
 $B sync || sync_error=1
 if ! system_is ro; then $B mount -o remount,ro /system || return 1; fi
 system_is ro && test "$sync_error" = 0
}
writable() {
 if system_is rw; then return 0; fi
 system_is ro
 $B mount -o remount,rw /system
 system_is rw
}
idle() {
@IDLE@
 absent /tmp/zx300-ui
 absent /tmp/zx300-launch-session
 absent /tmp/zx300-wiliwili/active
 absent /tmp/zx300-sony-dispatch.lock
 for worker in cloud-music cloud-player; do
  worker_rc=0
  worker_pids=$($B pidof "$worker") || worker_rc=$?
  test "$worker_rc" = 1 && test -z "$worker_pids" || exit 49
 done
 lun=$($B cat /sys/class/android_usb/android0/f_mass_storage/lun*/file)
 test -z "$lun"
 pcm_seen=0
 for pcm in /proc/asound/card0/pcm*p/sub0/status; do
  regular "$pcm"
  test "$($B cat "$pcm")" = closed
  pcm_seen=1
 done
 test "$pcm_seen" = 1
}
launcher_absent() {
 absent "$PIDFILE"
 pid_rc=0
 running=$($B pidof launcher) || pid_rc=$?
 test "$pid_rc" = 1
 test -z "$running"
}
launcher_stamp() {
 $B awk -v pid="$pid" '$1==pid && $2=="(launcher)" && $22 ~ /^[0-9]+$/ {print $22}' "$proc/stat"
}
quiesced=0
quiesce_launcher() {
 idle
 if test "$quiesced" = 1; then launcher_absent; return; fi
 regular "$LAUNCHER"
 current=$(digest "$LAUNCHER")
 case "$current" in "$LAUNCHER_OLD"|"$LAUNCHER_NEW") :;; *) exit 45;; esac
 lock_open=0
 test ! -L "$LAUNCH_LOCK"
 if ! absent "$LAUNCH_LOCK"; then
  regular "$LAUNCH_LOCK"
  absent /proc/self/fd/4
  case "${ANDROID_PROPERTY_WORKSPACE:-}" in 4,*) exit 42;; esac
  exec 4<"$LAUNCH_LOCK"
  lock_open=1
 fi
 if ! absent "$PIDFILE"; then
  regular "$PIDFILE"
  pid=$($B cat "$PIDFILE")
  case "$pid" in ''|0*|*[!0-9]*) exit 46;; esac
  test "$pid" -gt 1
  test "$($B stat -c %s "$PIDFILE")" = "$((${#pid}+1))"
  test "$($B pidof launcher)" = "$pid"
  proc=/proc/$pid
  stamp=$(launcher_stamp)
  test -n "$stamp"
  test "$($B readlink "$proc/exe")" = "$LAUNCHER"
  test "$(digest "$proc/exe")" = "$current"
  idle
  regular "$PIDFILE"
  test "$($B cat "$PIDFILE")" = "$pid"
  test "$($B pidof launcher)" = "$pid"
  test "$($B readlink "$proc/exe")" = "$LAUNCHER"
  test "$(launcher_stamp)" = "$stamp"
  $B kill -15 "$pid"
  n=0
  while ! absent "$proc"; do
   n=$((n+1))
   test "$n" -le 50
   $B usleep 100000
  done
 fi
 launcher_absent
 if test "$lock_open" = 1; then
  regular "$LAUNCH_LOCK"
  $B flock -n 4
 else
  absent "$LAUNCH_LOCK"
 fi
 launcher_absent
 idle
 quiesced=1
}
private_ok() {
 dir "$PRIVATE"
 test "$($B stat -c %a:%u "$PRIVATE")" = 700:0
 marker "$PRIVATE/pending"
 check "$PRIVATE/pending" "$PENDING_SHA"
 device_id=$($B stat -c %d "$PRIVATE")
 test -n "$device_id"
 test "$device_id" = "$($B stat -c %d /data/rockbox-zx300)"
 check "$CHECKS" "$CHECKS_SHA"
}
baseline_table() (
 check "$CHECKS" "$CHECKS_SHA"
 cd /
 while read -r hash path; do regular "$path"; done < "$CHECKS"
 $B sha256sum -c "$CHECKS" >/dev/null
)
save_enabled() {
 marker "$EN"
 absent "$SAVED"
 enabled_hash=$(digest "$EN")
 test "$enabled_hash" != ""
 $B mv "$EN" "$SAVED"
 $B sync
 absent "$EN"
 marker "$SAVED"
 check "$SAVED" "$enabled_hash"
}
restore_enabled() {
 system_is ro
 private_ok
 absent "$EN"
 marker "$SAVED"
 check "$SAVED" "$enabled_hash"
 $B mv "$SAVED" "$EN"
 $B sync
 absent "$SAVED"
 marker "$EN"
 check "$EN" "$enabled_hash"
}'''

_RECOVERY = r'''inspect_transaction() {
 phase=none
 if absent "$TX"; then before; return; fi
 dir "$TX"
 if ! absent "$TX/state"; then
  regular "$TX/state"
  phase=$($B cat "$TX/state")
  test "$phase" != none
 fi
 if test "$phase" != none || ! absent "$TX/engine-id"; then
  regular "$TX/engine-id"
  test "$($B cat "$TX/engine-id")" = "$IDENTITY"
 fi
 case "$phase" in
  none|backing-up|rolled-back) before;;
  prepared|writing|rolling-back|committed)
   dir "$TX/backup"
   backups
   if test "$phase" = committed; then after; else mixed; fi;;
  *) exit 41;;
 esac
}
undo() {
 private_ok
 absent "$EN"
 marker "$SAVED"
 check "$SAVED" "$enabled_hash"
 inspect_transaction
 case "$phase" in
  prepared|writing|rolling-back|committed)
   quiesce_launcher
   writable
   result=0
   undo_engine || result=$?
   test "$result" = 10
   test "$($B cat "$TX/state")" = rolled-back;;
 esac
 read_only
 before
 restore_enabled
}
armed=0
cleanup() {
 rc=$?
 trap - EXIT
 trap '' HUP INT TERM
 set +e
 if test "$armed" = 1 && ! absent "$SAVED"; then
  (set -eu; undo)
  if test "$?" != 0; then rc=93; fi
 fi
 read_only || rc=94
 exit "$rc"
}'''

_LOCKS = r'''test "$($B id -u)" = 0
for d in /system /system/vendor /system/vendor/rockbox-zx300 /system/vendor/rockbox-zx300/network /tmp /contents /data /data/rockbox-zx300; do dir "$d"; done
system_is ro
case "${ANDROID_PROPERTY_WORKSPACE:-}" in 6,*|7,*|9,*) exit 42;; esac
for fd in 6 7 9; do test ! -L "/proc/self/fd/$fd"; done
regular /contents/.zx300-native-update.lock
test "$($B stat -c %s /contents/.zx300-native-update.lock)" = 0
marker /data/zx300-remix-first.lock
exec 7</contents/.zx300-native-update.lock
$B flock -n 7
exec 6</data/zx300-remix-first.lock
$B flock -n 6
private_ok
idle
admit
system_is ro
idle
trap cleanup EXIT
trap 'exit 143' HUP INT TERM'''

_ROLLBACK = r'''inspect_transaction
if absent "$SAVED"; then
 marker "$EN"
 case "$phase" in
  committed) quiesce_launcher; save_enabled;;
  rolled-back) echo RESTORE_ROLLED_BACK; exit 0;;
  *) exit 43;;
 esac
else
 absent "$EN"
 marker "$SAVED"
 enabled_hash=$(digest "$SAVED")
 test "$enabled_hash" != ""
fi
undo
echo RESTORE_ROLLED_BACK'''

_APPLY = r'''absent "$TX"
absent "$SAVED"
marker "$EN"
for d in "$STAGE" "$STAGE/new" "$STAGE/new/system" "$STAGE/new/system/vendor" "$STAGE/new/system/vendor/rockbox-zx300" "$STAGE/new/system/vendor/rockbox-zx300/network"; do dir "$d"; done
staging
before
free=$($B df -k /system | $B awk 'END {print $4}')
case "$free" in ''|*[!0-9]*) exit 44;; esac
test "$free" -ge @FREE@
quiesce_launcher
admit
before
armed=1
save_enabled
writable
$B mkdir "$TX"
$B mkdir -p "$TX/new/system/vendor/rockbox-zx300/network"
copy_new
$B sync
idle
launcher_absent'''
