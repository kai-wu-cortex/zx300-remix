#!/system/xbin/busybox sh
set -eu
B=/system/xbin/busybox
BASE=/system/vendor/rockbox-zx300/network
STATE=/data/rockbox-zx300/network
ROOT=/tmp/zx300-pan-r22
umask 077
$B mkdir "$ROOT/lock" || exit 2
session="$ROOT/session-$$-$($B date +%s)"
$B mkdir "$session"
printf '%s\n' "$1" > "$session/mode"
printf '%s\n' "$session" > "$ROOT/active"
status() { printf '%s\n' "$1" > "$ROOT/status.new"; $B mv "$ROOT/status.new" "$ROOT/status"; }
cleanup() { "$B" sh "$BASE/restore.sh" "$session"; }
trap cleanup EXIT
trap 'exit 143' HUP INT TERM
status preparing
test "$($B md5sum /system/bin/mtkbt | $B cut -d ' ' -f1)" = dace380f89f0457688be1cf2ac50fb57 || exit 2
test "$($B md5sum /system/lib/libbtdrv.so | $B cut -d ' ' -f1)" = 8fdb86502ab8515eb02852d6cb4f1a87 || exit 2
# getprop relies on an inherited Android property fd. UI workers deliberately
# close inherited device fds, so use the actual process as the ownership check.
if test -n "$($B pidof mtkbt)"; then $B touch "$session/native-running"; fi
# AstraPod owns a separate UI and can suspend legacy HAL clients. The native
# Sony frontend must keep ALL framework services responsive (volume/connection
# RPCs are synchronous). Only mtkbt and its radio fd are taken over below.
if test "${ZX300_PAN_NATIVE_UI:-0}" != 1; then
for maps in /proc/[0-9]*/maps; do
    $B grep -q libbluetooth.blueangel.so "$maps" 2>/dev/null || continue
    p=${maps#/proc/};p=${p%/maps}
    # The native cloud UI lives inside Sony's Qt process. Suspending it also
    # suspends its system heartbeat. It is a Bluetooth client, not the owner of
    # /dev/stpbt; stop mtkbt below, but leave the UI event loop alive.
    comm=$($B cat "/proc/$p/comm" 2>/dev/null || true)
    case "$comm" in HgrmMediaPlayer|HgrmMediaPlayerApp) continue;; esac
    state=$($B awk '/^State:/ {print $2}' "/proc/$p/status")
    case "$state" in T|t) continue;; esac
    echo "$p $($B awk '{print $22}' /proc/$p/stat)" >> "$session/resume"
done
fi
echo "$$ $($B awk '{print $22}' /proc/$$/stat)" > "$session/manager"
# Fresh independent process, not a subshell inheriting this shell's traps.
$B setsid "$B" sh "$BASE/watchdog.sh" "$session" </dev/null >"$session/watchdog.log" 2>&1 &
if test -f "$session/resume"; then while read p stamp; do $B kill -STOP "$p"; done < "$session/resume"; fi
# Expected daemon ownership handoff must not invoke libBtMw's fatal-death
# callback on Sony's next power-save RPC. Only this exact firmware is supported.
if test "${ZX300_PAN_NATIVE_UI:-0}" = 1; then
    test "$($B sha256sum /system/vendor/sony/lib/libBtMw.so | $B cut -d ' ' -f1)" = 4d07f1c1080135253be96868a25ae7e6ae7694d73999a0a424d45f8081e1ef2e || exit 2
    test -x "$BASE/btmw-handoff" || exit 2
    for maps in /proc/[0-9]*/maps; do
        $B grep -q /system/vendor/sony/lib/libBtMw.so "$maps" 2>/dev/null || continue
        p=${maps#/proc/};p=${p%/maps}
        echo "$p $($B awk '{print $22}' /proc/$p/stat)" >> "$session/btmw-guard"
        "$BASE/btmw-handoff" "$p" apply || exit 3
    done
    test -s "$session/btmw-guard" || exit 3
    # Keep the active BNEP transport alive while Sony blanks the display.
    printf zx300_pan_native > /sys/power/wake_lock
    $B touch "$session/wake-owned"
fi
$B touch "$session/radio-owned"
if test -f "$session/native-running"; then stop mtkbt; fi
n=0
while test -n "$($B pidof mtkbt)"; do n=$((n+1));test "$n" -le 20 || exit 3;$B usleep 100000;done
test -z "$($B fuser /dev/stpbt 2>/dev/null)" || exit 3
export ZX300_PAN_KEYS="$STATE/keys.tlv"
if test "$1" = scan; then
    status scanning
    "$BASE/client" --scan > "$ROOT/scan.log" 2>&1 &
    child=$!;echo "$child $($B awk '{print $22}' /proc/$child/stat)" > "$session/child"
    wait "$child" || exit 4
    $B sed -n 's/^device=//p' "$ROOT/scan.log"
    exit 0
fi
phone=$($B cat "$STATE/phone")
printf '%s\n' "$phone" | $B grep -Eq '^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$' || exit 2
stop_attempt() {
    for kind in dhcp child; do
        if test -r "$session/$kind"; then
            read p stamp < "$session/$kind"
            current=$($B awk '{print $22}' /proc/$p/stat 2>/dev/null || true)
            if test -n "$stamp" && test "$current" = "$stamp"; then
                $B kill -9 "$p" 2>/dev/null || true
                wait "$p" 2>/dev/null || true
            fi
            $B rm -f "$session/$kind"
        fi
    done
}
connect_attempt() {
    $B rm -f "$ROOT/interface" "$ROOT/lease.txt"
    status connecting
    "$BASE/client" --connect "$phone" 0 > "$ROOT/client.log" 2>&1 &
    child=$!;echo "$child $($B awk '{print $22}' /proc/$child/stat)" > "$session/child"
    n=0
    while test ! -s "$ROOT/interface"; do
        test ! -f "$session/stop" || return 0
        if ! $B kill -0 "$child" 2>/dev/null; then
            # Do not keep prompting a phone after pairing failed/rejected.
            result=0;wait "$child" || result=$?
            test "$result" != 10 || return 7
            return 4
        fi
        n=$((n+1));test "$n" -le 95 || return 4
        $B sleep 1
    done
    iface=$($B cat "$ROOT/interface")
    case "$iface" in bnep[0-9]*) ;; *) return 4;; esac
    status dhcp
    $B udhcpc -f -n -t 5 -T 2 -i "$iface" -s "$BASE/dhcp-hook.sh" > "$ROOT/dhcp.log" 2>&1 &
    dhcp=$!;echo "$dhcp $($B awk '{print $22}' /proc/$dhcp/stat)" > "$session/dhcp"
    n=0
    while test ! -s "$ROOT/lease.txt"; do
        test ! -f "$session/stop" || return 0
        $B kill -0 "$dhcp" 2>/dev/null || return 5
        n=$((n+1));test "$n" -le 20 || return 5
        $B sleep 1
    done
    test "$($B readlink /etc/resolv.conf)" = /tmp/resolv.conf || return 6
    dns=$($B awk -F= '/^dns=/ {print $2}' "$ROOT/lease.txt")
    : > "$session/resolv.installed"
    for ip in $dns; do
        printf '%s\n' "$ip" | $B awk -F. 'NF!=4 {exit 1} {for(i=1;i<=4;i++) if($i!~/^[0-9]+$/ || $i>255) exit 1}' || continue
        printf 'nameserver %s\n' "$ip" >> "$session/resolv.installed"
    done
    test -s "$session/resolv.installed" || return 6
    if test ! -f "$session/resolv.owned"; then
        test ! -e /tmp/resolv.conf || $B cp -p /tmp/resolv.conf "$session/resolv.before"
        $B touch "$session/resolv.owned"
    fi
    $B cp "$session/resolv.installed" /tmp/resolv.conf || return 6
    status connected
    retry_delay=2
    heartbeat=0
    gateway=$($B awk -F= '/^router=/ {print $2}' "$ROOT/lease.txt" | $B awk '{print $1}')
    while test ! -f "$session/stop"; do
        $B kill -0 "$child" 2>/dev/null || return 4
        $B kill -0 "$dhcp" 2>/dev/null || return 5
        heartbeat=$((heartbeat+1))
        if test "$heartbeat" -ge 30; then
            heartbeat=0
            case "$gateway" in *[!0-9.]*|'') ;; *) $B ping -c 1 -W 2 "$gateway" >/dev/null 2>&1 || true;; esac
        fi
        $B sleep 1
    done
}
retry_delay=2
while test ! -f "$session/stop"; do
    result=0;connect_attempt || result=$?
    stop_attempt
    if test "$result" = 7; then
        echo pairing_failed_confirm_on_phone >&2
        exit 7
    fi
    test ! -f "$session/stop" || break
    status reconnecting
    n=0
    while test "$n" -lt "$retry_delay" && test ! -f "$session/stop"; do
        $B sleep 1;n=$((n+1))
    done
    retry_delay=$((retry_delay*2));test "$retry_delay" -le 30 || retry_delay=30
done
