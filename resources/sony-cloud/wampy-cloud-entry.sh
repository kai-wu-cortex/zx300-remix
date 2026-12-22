#!/bin/sh
# One trial until the computer verifies the install and confirms activation.
# If power is lost before acceptance the next boot runs the original Wampy.
B=/system/xbin/busybox
S=/data/zx300-remix-first
BASE=/system/vendor/rockbox-zx300
if test -f /data/rockbox-zx300/enabled && test -f "$S/complete" &&
   test ! -e "$S/rolled-back" && test ! -e /contents/ZX300_REMIX_DISABLE; then
    if test -f "$S/accepted" || ( "$B" mkdir "$S/trial" && "$B" sync ); then
        "$BASE/launcher"
    fi
fi
exec /system/vendor/unknown321/bin/wampy.zx300-original "$@"
