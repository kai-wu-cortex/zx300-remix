#!/bin/sh
# Runs on normal Sony boot, invoked by the installed Wampy wrapper.
# Recovery owns /data/.../pending; USB storage cannot edit that trust record.
set -eu
umask 077
B=/system/xbin/busybox
STATE=/data/zx300-remix-native
PENDING=$STATE/pending
CHECKS=/system/vendor/rockbox-zx300/firmware-checksums.sha256
if test ! -e "$PENDING"; then exit 0; fi
test ! -L "$STATE"
test -f "$PENDING"
test ! -L "$PENDING"
test "$($B stat -c %s "$PENDING")" = 217
test "$($B wc -l < "$PENDING")" = 5
exec 3< "$PENDING"
IFS= read -r format <&3
IFS= read -r package <&3
IFS= read -r nonce <&3
IFS= read -r manifest <&3
IFS= read -r checks_hash <&3
exec 3<&-
test "$format" = RXP1
test "${#package}" = 16
test "${#nonce}" = 64
test "${#manifest}" = 64
test "${#checks_hash}" = 64
case "$package$nonce$manifest$checks_hash" in *[!0-9a-f]*) exit 31;; esac
TX=/contents/RX$package
test -d "$TX"
test ! -L "$TX"
test -f "$TX/state"
test ! -L "$TX/state"
test "$($B cat "$TX/state")" = committed
test -f "$TX/recovery-boot-id"
test ! -L "$TX/recovery-boot-id"
before=$($B cat "$TX/recovery-boot-id")
now=$($B cat /proc/sys/kernel/random/boot_id)
test -n "$before"
test -n "$now"
test "$before" != "$now"
test "$(/bin/nvpflag -x fup)" = 0xFFFFFFFF
test "$(/bin/nvpflag -x fur)" = 0x4C504D43
test "$($B awk '$2 == "/system" {n++; if ($4 ~ /(^|,)ro(,|$)/) ro++} END {print n ":" ro}' /proc/mounts)" = 1:1
test -f "$STATE/boot.sha256"
test ! -L "$STATE/boot.sha256"
test "$($B stat -c %s "$STATE/boot.sha256")" = 65
boot_hash=$($B cat "$STATE/boot.sha256")
test "${#boot_hash}" = 64
case "$boot_hash" in *[!0-9a-f]*) exit 32;; esac
test "$($B sha256sum /emmc@bootimg | $B cut -d ' ' -f1)" = "$boot_hash"
test -d "$TX/backup"
test ! -L "$TX/backup"
test -f "$STATE/backups.sha256"
test ! -L "$STATE/backups.sha256"
test -s "$STATE/backups.sha256"
while read -r original_hash original_path; do
    test -f "$original_path"
    test ! -L "$original_path"
done < "$STATE/backups.sha256"
test -f "$CHECKS"
test ! -L "$CHECKS"
test "$($B sha256sum "$CHECKS" | $B cut -d ' ' -f1)" = "$checks_hash"
test ! -L "$TX/normal-verify.log"
$B sha256sum -c "$STATE/backups.sha256" >> "$TX/normal-verify.log" 2>&1
$B sha256sum -c "$CHECKS" >> "$TX/normal-verify.log" 2>&1
n=0
while test -z "$($B pidof HgrmMediaPlayerApp || true)"; do
    n=$((n+1))
    test "$n" -lt 30
    $B sleep 1
done
expected=$($B printf 'RXR1\n%s\n%s\nverified\n%s\n' "$package" "$nonce" "$manifest")
test ! -L "$TX/result.txt"
if test -e "$TX/result.txt"; then
    test -f "$TX/result.txt"
    $B printf '%s\n' "$expected" | $B cmp - "$TX/result.txt"
else
    test ! -L "$TX/result.part"
    if test -e "$TX/result.part"; then
        test -f "$TX/result.part"
        n=0
        while test -e "$TX/result.interrupted.$n" || test -L "$TX/result.interrupted.$n"; do n=$((n+1)); done
        $B mv "$TX/result.part" "$TX/result.interrupted.$n"
        $B sync
    fi
    (set -C; $B printf '%s\n' "$expected" > "$TX/result.part")
    $B sync
    $B mv "$TX/result.part" "$TX/result.txt"
    $B sync
fi
# The host writes this exact acknowledgement only after reading the receipt.
# A completed handoff must not force USB storage on every later normal boot.
test ! -L "$TX/host-confirmed.txt"
if test -e "$TX/host-confirmed.txt"; then
    test -f "$TX/host-confirmed.txt"
    if $B printf '%s\n' "$expected" | $B cmp - "$TX/host-confirmed.txt" >/dev/null 2>&1; then exit 0; fi
    # An interrupted/foreign acknowledgement is retained. It cannot suppress
    # USB export or prevent the host from completing the verified handoff.
fi
# Sony init handles unmounting/exporting internal storage. No reboot here.
/bin/setprop sys.sony.config msc
