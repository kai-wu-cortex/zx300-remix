#!/bin/sh
# Read-only inventory. No pairing, radio enable, service restart or route writes.
# Push to /tmp and run with adb shell 'sh /tmp/collect_zx300_network.sh'.
# Avoid adb shell sh < file: the old adbd can remain interactive after EOF.
PATH=/system/bin:/system/xbin:/bin:/sbin:/usr/bin:/usr/sbin:$PATH
export PATH
printf '\n=== network interfaces ===\n'
cat /proc/net/dev 2>/dev/null
printf '\n=== kernel modules ===\n'
cat /proc/modules 2>/dev/null
printf '\n=== relevant kernel config (if exposed) ===\n'
if [ -r /proc/config.gz ]; then
    zcat /proc/config.gz 2>/dev/null | grep -E 'CONFIG_(BT|BNEP|TUN|PPP|INET|MODULES)(_|=| )'
fi
printf '\n=== available network tools ===\n'
for tool in bluetoothd bluetoothctl hcitool sdptool pand dbus-send ip ifconfig udhcpc curl wget; do
    command -v "$tool" 2>/dev/null || :
done
printf '\n=== BusyBox network applets ===\n'
if [ -x /system/xbin/busybox ]; then
    /system/xbin/busybox --list | grep -E '^(ip|ifconfig|udhcpc|wget|ping|nslookup)$'
fi
printf '\n=== transport nodes ===\n'
for path in /dev/stpbt /dev/tun /dev/net/tun /sys/class/bluetooth; do
    ls -ld "$path" 2>/dev/null || :
done
printf '\n=== Bluetooth service names ===\n'
ps 2>/dev/null | grep -E 'mtkbt|bluetoothd|btservice|blueangel' || :
printf '\n=== done: no configuration changed ===\n'
