#!/system/xbin/busybox sh
set -eu
B=/system/xbin/busybox
BASE=/system/vendor/rockbox-zx300
$B sha256sum -c files.sha256
$B grep -q 'icx_pm_helper.icx_modelid=0x23000004 ' /proc/cmdline
# A loaded shared object must never be replaced with different bytes.
lib=/system/vendor/sony/lib/libzx300_display_r5.so
if test -e "$lib"; then
 old=$($B sha256sum "$lib"); new=$($B sha256sum libzx300_display.so)
 test "${old%% *}" = "${new%% *}" || exit 4
fi
test ! -e /tmp/zx300-wiliwili/active
test -z "$($B pidof wiliwili)"
test -z "$($B pidof rockbox.sony)"
! $B grep -q ' /tmp/wiliwili-runtime ' /proc/mounts
test -x "$BASE/network/networkctl.sh"
test -r "$BASE/network/ca.pem"
test -f /contents/.wiliwili-zx300/wiliwili
for f in /proc/asound/card0/pcm*p/sub0/status;do test "$($B cat "$f")" = closed;done
for name in /tmp/zx300-launcher.pid /tmp/zx300-wiliwili/pid;do
 if test -s "$name";then read p < "$name";case "$p" in ''|*[!0-9]*)exit 2;;esac
  if test -e /proc/$p/comm;then c=$($B cat /proc/$p/comm);case "$c" in launcher|wiliwili-contro) ;; *)exit 2;;esac
   $B kill "$p";n=0;while $B kill -0 "$p" 2>/dev/null;do n=$((n+1));test "$n" -lt 60 || exit 3;$B usleep 100000;done
  fi
 fi
done
trap '$B mount -o remount,ro /system; "$BASE/launcher"' EXIT
$B mount -o remount,rw /system
$B mkdir -p "$BASE/before-media-r38";$B chmod 700 "$BASE/before-media-r38"
for pair in "launcher:$BASE/launcher" "cloud-player:$BASE/network/cloud-player" "ZX300NativeUI:/system/vendor/sony/bin/ZX300NativeUI" "wiliwili-controller:$BASE/wiliwili-controller" "sony-cloud-entry.sh:$BASE/sony-cloud-entry.sh" "sony-cloud-body.js:$BASE/sony-cloud-body.js" "wiliwili-network-probe:$BASE/wiliwili-network-probe";do
 name=${pair%%:*};dest=${pair#*:};if test -f "$dest" && test ! -f "$BASE/before-media-r38/$name";then $B cp -p "$dest" "$BASE/before-media-r38/$name";fi
 $B cp "$name" "$dest.next";$B chmod 755 "$dest.next";$B mv "$dest.next" "$dest"
done
$B cp libzx300_display.so /system/vendor/sony/lib/libzx300_display_r5.so.next
$B chmod 755 /system/vendor/sony/lib/libzx300_display_r5.so.next
$B mv /system/vendor/sony/lib/libzx300_display_r5.so.next /system/vendor/sony/lib/libzx300_display_r5.so
# Update only this app's executable and two portrait resources. Preserve config.
store=/contents/.wiliwili-zx300
backup=/contents/.wiliwili-before-media-r38
$B mkdir -p "$backup"
for pair in "wiliwili:wiliwili" "player_activity_zx300.xml:resources/xml/activity/player_activity_zx300.xml" "video_view_zx300.xml:resources/xml/views/video_view_zx300.xml";do
 name=${pair%%:*};rel=${pair#*:}
 if test -f "$store/$rel" && test ! -f "$backup/$name";then $B cp -p "$store/$rel" "$backup/$name";fi
 $B cp "$name" "$store/$rel.next";$B chmod 644 "$store/$rel.next";$B mv "$store/$rel.next" "$store/$rel"
done
$B sync;$B mount -o remount,ro /system
trap - EXIT

# Native display wrapper is applied on the next normal restart.
$B echo "Installed media r38; normal restart required. User data was preserved."
