#!/bin/sh
# Version-gated transient dispatch. The original plugin file is never changed.
set -eu
B=/system/xbin/busybox
BASE=/system/vendor/rockbox-zx300
case "${1:-}" in ''|*[!0-9]*) exit 2;; esac
test "$1" -le 35 || exit 2
$B mkdir /tmp/zx300-sony-dispatch.lock 2>/dev/null || exit 2
pid=
patched=0
cleanup() {
    if test "$patched" -eq 1; then "$BASE/sony-qt-probe-patch" "$pid" restore || true; fi
    $B rm -f /tmp/js
    $B rmdir /tmp/zx300-sony-dispatch.lock
}
# Do not overwrite a diagnostic file owned by another session.
if test -e /tmp/js; then $B rmdir /tmp/zx300-sony-dispatch.lock; exit 2; fi
trap cleanup EXIT
trap 'exit 1' 1 2 15
expected=d7aab403c763b7e90e137c4eef31087853bbe00464c0308b4aa8a8fe03cc83e6
actual=$($B sha256sum /system/vendor/sony/plugins/platforms/libqeglfs.so)
test "${actual%% *}" = "$expected" || exit 2
pid=$($B pidof HgrmMediaPlayerApp)
case "$pid" in ''|*[!0-9]*) exit 2;; esac
test -z "$($B pidof rockbox.sony)" || exit 2
tag=$($B date +%s)-$$
umask 077
# Fixed source generated from our QML; route is a checked numeric identifier.
printf '(function(){var route=%s;var tag="%s";\n' "$1" "$tag" > /tmp/js
cat "$BASE/sony-classic-body.js" >> /tmp/js
printf '\n})()\n' >> /tmp/js
$B chmod 644 /tmp/js
"$BASE/sony-qt-probe-patch" "$pid" apply
patched=1
# Independent watchdog also restores the code if this shell is killed.
( $B sleep 6; "$BASE/sony-qt-probe-patch" "$pid" restore >/dev/null 2>&1 || true ) &
watchdog=$!
"$BASE/sony-probe-send"
"$BASE/sony-qt-probe-patch" "$pid" restore
patched=0
kill "$watchdog" 2>/dev/null || true
logcat -d -v brief | $B tail -n 100 | $B grep -q "ZX300_SONY_STARTED_$tag"
