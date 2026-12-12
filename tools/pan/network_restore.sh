#!/system/xbin/busybox sh
# Shared idempotent cleanup, scoped to a unique test session directory.
set -eu
B=/system/xbin/busybox
BASE=/system/vendor/rockbox-zx300/network
session=$1
case "$session" in /tmp/zx300-pan-r22/session-*) ;; *) exit 2;; esac
# A completed session must never stop or restart a later session's radio.
test ! -f "$session/done" || exit 0
test "$($B cat /tmp/zx300-pan-r22/active 2>/dev/null || true)" = "$session" || exit 0
$B mkdir "$session/restoring" 2>/dev/null || exit 0
if test -f "$BASE/stream_power.sh"; then
    . "$BASE/stream_power.sh"
    # Retry under the old session lock. Never replay radio teardown or
    # lower a newer session's CPU floor after handing back the controller.
    for attempt in 1 2 3; do
        stream_cpu_release "$session" && break
        $B usleep 100000
    done
    test ! -f "$session/stream-base-before" || echo stream_floor_restore_failed >&2
fi
for kind in dhcp child; do
if test -r "$session/$kind"; then
    read pid stamp < "$session/$kind"
    current=$($B awk '{print $22}' "/proc/$pid/stat" 2>/dev/null || true)
    if test "$current" = "$stamp" && test -n "$stamp"; then
        $B kill -9 "$pid" 2>/dev/null || true
        for n in 1 2 3 4 5 6 7 8 9 10; do
            test ! -d "/proc/$pid" && break
            $B usleep 100000
        done
    fi
fi
done
if test -f "$session/resolv.owned" && $B cmp -s /tmp/resolv.conf "$session/resolv.installed"; then
    if test -f "$session/resolv.before"; then
        $B cp -p "$session/resolv.before" /tmp/resolv.conf
    else
        $B rm -f /tmp/resolv.conf
    fi
fi
if test -f "$session/wake-owned"; then printf zx300_pan_native > /sys/power/wake_unlock || true; fi
if test -f "$session/radio-owned" && test -f "$session/native-running"; then start mtkbt || true; fi
if test -r "$session/btmw-guard"; then
    while read pid stamp; do
        current=$($B awk '{print $22}' "/proc/$pid/stat" 2>/dev/null || true)
        if test "$current" = "$stamp" && test -n "$stamp"; then
            /system/vendor/rockbox-zx300/network/btmw-handoff "$pid" restore || true
        fi
    done < "$session/btmw-guard"
fi
if test -r "$session/resume"; then
    while read pid stamp; do
        current=$($B awk '{print $22}' "/proc/$pid/stat" 2>/dev/null || true)
        if test "$current" = "$stamp" && test -n "$stamp"; then $B kill -CONT "$pid" 2>/dev/null || true; fi
    done < "$session/resume"
fi
if test "$(cat /tmp/zx300-pan-r22/active 2>/dev/null)" = "$session"; then
    if test -f "$session/stop" || test "$(cat "$session/mode")" = scan; then
        echo disconnected > /tmp/zx300-pan-r22/status.new
    else
        echo failed > /tmp/zx300-pan-r22/status.new
    fi
    $B mv /tmp/zx300-pan-r22/status.new /tmp/zx300-pan-r22/status
    $B rm -f /tmp/zx300-pan-r22/active
fi
/system/vendor/rockbox-zx300/network/state checkpoint >/dev/null 2>&1 || true
$B touch "$session/done"
$B rmdir /tmp/zx300-pan-r22/lock 2>/dev/null || true
