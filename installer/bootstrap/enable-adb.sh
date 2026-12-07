#!/bin/sh
# One-shot USB setup only. No automatic reboot and no TCP ADB listener.
set -eu
B=/system/xbin/busybox
TOKEN=/contents/.zx300-remix-setup-token
test ! -f /data/zx300-remix-first/complete || exit 0
n=0
while test ! -r "$TOKEN"; do
    n=$((n+1)); test "$n" -lt 30 || exit 0
    $B sleep 2
done
token=$($B cat "$TOKEN")
case "$token" in ''|*[!0-9a-f]*) exit 1;; esac
test "${#token}" -eq 64
$B grep -Eq '(^| )icx_pm_helper.icx_modelid=0x2300000[467]( |$)' /proc/cmdline
# This is the same vendor helper invoked by Wampy's Debug button.
/system/vendor/sony/bin/AdbEnabler
# Existing Sony init.usbcfg.rc handles unexporting USB storage and starting adbd.
/bin/setprop sys.sony.config adb
