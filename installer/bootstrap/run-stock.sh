#!/bin/sh
# Executed by the hash-pinned Wampy recovery installer as external userdata.
# We do not distribute, modify or replace its UPG / boot-packing algorithms.
set -eu
B=/xbin/busybox
HERE=$PWD
TOKEN=/contents/.zx300-remix-setup-token
UPG=/contents/NW_WM_FW.UPG
token=$($B cat "$TOKEN")
case "$token" in ''|*[!0-9a-f]*) exit 1;; esac
test "${#token}" -eq 64
BACKUP=/contents/ZX300-Remix-Bootstrap-Backup/$token
test ! -e "$BACKUP"
test ! -f /opt2/stock/conf_bk
$B grep -Eq '(^| )icx_pm_helper.icx_modelid=0x2300000[467]( |$)' /proc/cmdline
mount -t ext4 -o ro /emmc@android /system
if test -e /system/vendor/rockbox-zx300 || test -e /system/vendor/sony/bin/ZX300NativeUI; then
    umount /system
    exit 1
fi
# Stock 2.02 player executable, before or after the pinned Wampy CUE patch.
# Reject custom Sony builds before invoking upstream installation.
player_md5=$($B md5sum /system/vendor/sony/bin/HgrmMediaPlayerApp | $B cut -d ' ' -f1)
case "$player_md5" in 609961954aed9d7e9fbbd9924be8018c|f96c52d789ba078d797f417921fa7412|bc91510ff924d28288986289182dedc2) ;; *) umount /system; exit 1 ;; esac
if test "$player_md5" = bc91510ff924d28288986289182dedc2; then
    player_sha=$($B sha256sum /system/vendor/sony/bin/HgrmMediaPlayerApp | $B cut -d ' ' -f1)
    if test "$player_sha" != b3809b0ed65abe9060fa9f661eeae3b8460efca1bd108427b9aec32a64d5f0a4; then umount /system; exit 1; fi
fi
umount /system
test "$($B sha256sum "$UPG" | $B cut -d ' ' -f1)" = 563184a7d667af9e90ac707b614c3c826a73f8c838179c078d092367f0181391
test -n "${INITRD_UNPACKED:-}" && test -f "$INITRD_UNPACKED/init.rc"
test "$($B head -c 8 /opt2/workdir/boot)" = 'ANDROID!'
test "$($B stat -c %s /opt2/workdir/boot)" -le 67108864
$B mkdir -p "$BACKUP"
$B cp /opt2/workdir/boot "$BACKUP/boot-before.img"
$B cmp /opt2/workdir/boot "$BACKUP/boot-before.img"
(cd "$BACKUP"; $B sha256sum boot-before.img > SHA256SUMS)
$B sync
ORIGINAL=$HERE/original
$B mkdir "$ORIGINAL"
fwpchk -f "$UPG" -9 "$HERE/original.tar"
test "$($B sha256sum "$HERE/original.tar" | $B cut -d ' ' -f1)" = e1c58c2393fed8748d456074af7b1f12b529187ee697ffadfe503d0f7352ad57
$B tar xf "$HERE/original.tar" -C "$ORIGINAL"
cd "$ORIGINAL"
test "$($B sha256sum run.sh | $B cut -d ' ' -f1)" = 18cf0d80861eae743e3c47ba95d4f0f5855115bdb678ce3405bf355da2f53387
test "$($B sha256sum init.wampy.rc | $B cut -d ' ' -f1)" = 4213d9e65418416b547aa04e83451756a5f38d2a2731d7cbdf979048edac8e27
cat >> init.wampy.rc <<'RC'

on boot
    start zxremix_adb_setup

service zxremix_adb_setup /bin/sh /system/vendor/unknown321/bin/zxremix-enable-adb.sh
    user root
    group root
    oneshot
RC
# Upstream run.sh installs Wampy and closes its /system mount before returning.
/bin/sh ./run.sh
mount -t ext4 -o rw /emmc@android /system
trap 'umount /system' EXIT
test "$($B sha256sum /system/vendor/unknown321/bin/wampy | $B cut -d ' ' -f1)" = d9837960e1c17adb9b205c80f36f8513f3c402abae99f598202e3aa6ec61c22d
test "$($B sha256sum /system/vendor/sony/plugins/platforms/libqeglfs.so | $B cut -d ' ' -f1)" = d7aab403c763b7e90e137c4eef31087853bbe00464c0308b4aa8a8fe03cc83e6
$B cp "$HERE/enable-adb.sh" /system/vendor/unknown321/bin/zxremix-enable-adb.sh
$B chmod 755 /system/vendor/unknown321/bin/zxremix-enable-adb.sh
$B touch "$BACKUP/wampy-installed"
$B sync
