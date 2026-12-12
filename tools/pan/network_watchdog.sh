#!/system/xbin/busybox sh
set -eu
B=/system/xbin/busybox
session=$1
read pid stamp < "$session/manager"
while test ! -f "$session/done"; do
    current=$($B awk '{print $22}' /proc/$pid/stat 2>/dev/null || true)
    if test "$current" != "$stamp"; then
        while test ! -f "$session/done"; do
            test "$($B cat /tmp/zx300-pan-r22/active 2>/dev/null || true)" = "$session" || exit 0
            "$B" sh /system/vendor/rockbox-zx300/network/restore.sh "$session" || true
            $B sleep 2
        done
        exit 0
    fi
    $B sleep 2
done
