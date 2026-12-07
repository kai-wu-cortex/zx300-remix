#!/bin/sh
# Called asynchronously by the existing Wampy wrapper, once per boot.
# No init/boot image changes; the existing supervisor owns Sony restoration.
set -eu
B=/system/xbin/busybox
BASE=/system/vendor/rockbox-zx300
STATE=/data/rockbox-zx300
ONCE=/tmp/zx300-autostart-once
test -f "$STATE/enabled" && test -f "$STATE/autostart" || exit 0
# /tmp is tmpfs on the verified device. Keep the marker even after failure or
# Return to Sony: an init service restart must not start another session.
$B mkdir "$ONCE" 2>/dev/null || exit 0
exec >> "$STATE/autostart.log" 2>&1
echo 'Waiting for Sony and storage before automatic AstraPod launch'
ready=0
tick=0
while test "$tick" -lt 120; do
    test -f "$STATE/enabled" && test -f "$STATE/autostart" || exit 0
    if test -e /contents/ROCKBOX_DISABLE; then
        echo 'Automatic launch disabled by ROCKBOX_DISABLE'
        exit 0
    fi
    # A manually started session consumes this boot's automatic opportunity.
    if test -e /tmp/zx300-launch-session || test -e /tmp/zx300-ui; then
        echo 'Existing session detected; automatic launch skipped'
        exit 0
    fi
    idle=true
    found=false
    for status in /proc/asound/card0/pcm*p/sub0/status; do
        test -f "$status" || continue
        found=true
        if test "$($B cat "$status")" != closed; then idle=false; fi
    done
    if $found && $idle &&
       $B grep -q ' /contents vfat ' /proc/mounts &&
       $B pidof HgrmMediaPlayerApp >/dev/null &&
       test -e /dev/graphics/fb0; then
        ready=$((ready + 1))
    else
        ready=0
    fi
    # Allow early boot to settle, then require five consecutive idle samples.
    if test "$tick" -ge 15 && test "$ready" -ge 5; then
        echo 'Starting AstraPod once for this boot'
        # run.sh rechecks storage/PCM and takes its atomic session lock.
        result=0
        "$B" sh "$BASE/run.sh" || result=$?
        echo "AstraPod session ended (status=$result); leaving Sony active"
        exit "$result"
    fi
    tick=$((tick + 1))
    "$B" sleep 1
done
echo 'Sony/storage/audio not ready within 120 seconds; leaving Sony active'
exit 0
