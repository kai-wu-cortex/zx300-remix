#!/bin/sh
# Run with: adb -s SERIAL shell sh < tools/collect_runtime.sh > evidence/runtime.txt
# Read-only runtime inventory. No remount, nvp writes, reboot or service changes.
set -u
export PATH=/system/bin:/system/xbin:/bin:/sbin:/usr/bin:/usr/sbin:$PATH
section() { printf '\n=== %s ===\n' "$1"; }
section identity
id
uname -a
for prop in ro.sony.version ro.product.model sys.sony.config sys.usb.config persist.sys.sony.icx.adb; do
    printf '%s=' "$prop"
    getprop "$prop"
done
nvpflag -x mid
nvpstr fpi
for path in /proc/cmdline /proc/cpuinfo /proc/version /proc/mounts /proc/partitions /proc/dumchar_info /proc/bus/input/devices /proc/asound/cards /proc/asound/pcm; do
    section "$path"
    cat "$path"
done
for base in /sys/class/graphics/fb*; do
    for attr in name bits_per_pixel virtual_size stride modes; do
        section "$base/$attr"
        cat "$base/$attr"
    done
done
section devices
ls -l /dev/graphics /dev/input /dev/snd /emmc@boot /emmc@bootimg /emmc@android
section userspace
ls -l /lib/ld-linux* /lib/libc* /system/vendor/sony/bin/HgrmMediaPlayerApp* /sbin/boot_complete.sh
section processes
ps
section mixer
if command -v amixer >/dev/null 2>&1; then amixer -c 0 contents; fi
section done
