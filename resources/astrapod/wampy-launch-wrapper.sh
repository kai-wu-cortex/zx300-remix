#!/bin/sh
# Preserve Wampy; keep manual launch/return and optionally start AstraPod.
if test -f /data/rockbox-zx300/enabled && test ! -e /contents/ZX300_REMIX_DISABLE; then
    /system/vendor/rockbox-zx300/launcher
    if test -f /data/rockbox-zx300/autostart &&
       test -f /system/vendor/rockbox-zx300/autostart.sh; then
        /system/xbin/busybox sh /system/vendor/rockbox-zx300/autostart.sh \
            </dev/null >/dev/null 2>&1 &
    fi
fi
exec /system/vendor/unknown321/bin/wampy.zx300-original "$@"
