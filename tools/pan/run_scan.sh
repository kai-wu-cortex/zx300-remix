#!/bin/sh
# Temporary, exclusive radio test, with an independent restore watchdog.
# Does not install a startup service or alter original executables.
set -eu
B=/system/xbin/busybox
ROOT=/tmp/zx300-pan-r22
case "${1:-}" in
    --scan) test "$#" -eq 1 || exit 2; deadline=35;;
    --connect)
        test "$#" -eq 2 || test "$#" -eq 3 || exit 2
        printf '%s\n' "$2" | $B grep -Eq '^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$' || exit 2
        seconds=${3:-180}
        case "$seconds" in ''|*[!0-9]*) exit 2;; esac
        test "$seconds" -ge 30 && test "$seconds" -le 1800 || exit 2
        deadline=$((seconds + 15));;
    *) exit 2;;
esac
test -x "$ROOT/client" || exit 2
test -r "$ROOT/restore-radio.sh" || exit 2
test "$(getprop init.svc.mtkbt)" = running || exit 2
test "$($B md5sum /system/bin/mtkbt | $B cut -d ' ' -f 1)" = dace380f89f0457688be1cf2ac50fb57 || exit 2
test "$($B md5sum /system/lib/libbtdrv.so | $B cut -d ' ' -f 1)" = 8fdb86502ab8515eb02852d6cb4f1a87 || exit 2
$B mkdir "$ROOT/lock" || exit 2
session="$ROOT/session-$$-$($B date +%s)"
$B mkdir "$session"
umask 077
resume=""
child=""
cleanup() {
    sh "$ROOT/restore-radio.sh" "$session"
}
trap cleanup EXIT
trap 'exit 1' 1 2 15
# Suspend only currently running HAL clients, preserving preexisting STOP state.
for maps in /proc/[0-9]*/maps; do
    $B grep -q libbluetooth.blueangel.so "$maps" 2>/dev/null || continue
    p=${maps#/proc/}; p=${p%/maps}
    state=$($B awk '/^State:/ {print $2}' "/proc/$p/status")
    case "$state" in T|t) continue;; esac
    resume="$resume $p"
    echo "$p $($B awk '{print $22}' "/proc/$p/stat")" >> "$session/resume"
done
# Fresh shell: no inherited cleanup trap and no shared child PID file.
sh -c 'trap "" 1; /system/xbin/busybox sleep "$1"; exec sh /tmp/zx300-pan-r22/restore-radio.sh "$2"' watchdog "$deadline" "$session" </dev/null >"$session/watchdog.log" 2>&1 &
for p in $resume; do kill -STOP "$p"; done
stop mtkbt
count=0
while test -n "$($B pidof mtkbt)"; do
    count=$((count + 1)); test "$count" -le 20 || exit 3
    $B usleep 100000
done
test -z "$($B fuser /dev/stpbt 2>/dev/null)" || exit 3
echo "radio_handoff=exclusive"
$B rm -f "$ROOT/interface"
$B rm -f "$ROOT/lease.txt"
"$ROOT/client" "$@" &
child=$!
echo "$child $($B awk '{print $22}' "/proc/$child/stat")" > "$session/child"
if test "$1" = --connect; then
    count=0
    while test ! -s "$ROOT/interface"; do
        kill -0 "$child" 2>/dev/null || exit 4
        count=$((count + 1)); test "$count" -le 60 || exit 4
        $B sleep 1
    done
    iface=$($B cat "$ROOT/interface")
    case "$iface" in bnep[0-9]*) ;; *) exit 4;; esac
    $B udhcpc -f -n -q -t 5 -T 2 -i "$iface" -s "$ROOT/dhcp-hook.sh" || exit 5
    # This firmware uses /etc/resolv.conf -> /tmp/resolv.conf. Save and restore
    # only that runtime target, never remount /system or replace an unknown link.
    test "$($B readlink /etc/resolv.conf)" = /tmp/resolv.conf || exit 6
    dns=$($B awk -F= '/^dns=/ {print $2}' "$ROOT/lease.txt")
    : > "$session/resolv.installed"
    for ip in $dns; do
        printf '%s\n' "$ip" | $B awk -F. 'NF!=4 {exit 1} {for(i=1;i<=4;i++) if($i!~/^[0-9]+$/ || $i>255) exit 1}' || continue
        printf 'nameserver %s\n' "$ip" >> "$session/resolv.installed"
    done
    test -s "$session/resolv.installed" || exit 6
    if test -e /tmp/resolv.conf; then $B cp -p /tmp/resolv.conf "$session/resolv.before"; fi
    $B touch "$session/resolv.owned"
    $B cp "$session/resolv.installed" /tmp/resolv.conf
    echo "network_ready=$iface"
fi
result=0
wait "$child" || result=$?
child=""
$B rm -f "$session/child"
echo "client_exit=$result"
exit "$result"
