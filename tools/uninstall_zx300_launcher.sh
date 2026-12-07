#!/bin/sh
# Restore the saved Wampy entry; keep user settings and diagnostic logs.
set -eu
B=/system/xbin/busybox
BASE=/system/vendor/rockbox-zx300
WAMPY=/system/vendor/unknown321/bin/wampy
test ! -e /tmp/zx300-launch-session || { echo 'Return to Sony first'; exit 1; }
test -f "$WAMPY.zx300-original"
$B rm -f /data/rockbox-zx300/enabled
if test -f /tmp/zx300-launcher.pid; then
    pid=$(cat /tmp/zx300-launcher.pid)
    if test -r "/proc/$pid/cmdline" && $B grep -q "$BASE/launcher" "/proc/$pid/cmdline"; then
        kill -15 "$pid"
    fi
fi
mount -o remount,rw /emmc@android /system
trap 'mount -o remount,ro /emmc@android /system' EXIT
$B mv "$WAMPY.zx300-original" "$WAMPY"
$B rm -rf "$BASE"
sync
echo 'Original Wampy entry restored; settings retained under /data/rockbox-zx300.'
