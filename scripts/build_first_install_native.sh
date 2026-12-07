#!/bin/sh
# Linux only. Rebuild native programs and retain LGPL relink inputs.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
out=${FIRST_NATIVE_OUT:-$root/build/first-install/native}
deps=${ZX300_DEPS:-/work/build/pan-r22}
cc=/opt/zx300-toolchain/bin/zx300-gcc
alsa=/opt/zx300-toolchain/alsa/usr
mkdir -p "$out" "$out/relink"
CFLAGS="-std=c11 -O2 -Wall -Wextra -Wno-misleading-indentation"
for name in launcher cloud-player wiliwili-controller; do
 case "$name" in
 launcher) source="$root/tools/zx300_launcher.c";;
 cloud-player) source="$root/tools/native-cloud/player.c";;
 wiliwili-controller) source="$root/tools/wiliwili-zx300/controller.c";;
 esac
 "$cc" $CFLAGS -I"$deps/cjson-1.7.19" -I"$root/sources/astrapod/apps-ipod/ui" -I"$alsa/include" -c "$source" -o "$out/relink/$name.o"
done
"$cc" $CFLAGS -I"$deps/cjson-1.7.19" -c "$deps/cjson-1.7.19/cJSON.c" -o "$out/relink/cJSON.o"
"$cc" $CFLAGS -c "$root/sources/astrapod/apps-ipod/ui/qrcodegen.c" -o "$out/relink/qrcodegen.o"
"$cc" "$out/relink/launcher.o" "$out/relink/cJSON.o" "$out/relink/qrcodegen.o" -lm -lrt -o "$out/launcher"
"$cc" "$out/relink/cloud-player.o" -L"$alsa/lib" -lasound -ldl -lm -lpthread -lrt -o "$out/cloud-player"
"$cc" "$out/relink/wiliwili-controller.o" "$out/relink/cJSON.o" -L"$alsa/lib" -lasound -ldl -lm -lpthread -lrt -o "$out/wiliwili-controller"
for pair in 'zx300_ui_supervisor:supervisor' 'sony_qt_probe_patch:sony-qt-probe-patch' 'sony_probe_send:sony-probe-send'; do
 "$cc" $CFLAGS "$root/tools/${pair%:*}.c" -lm -lrt -o "$out/${pair#*:}"
done
"$cc" $CFLAGS "$root/tools/pan/btmw-handoff.c" -o "$out/btmw-handoff"
"$cc" $CFLAGS "$root/tools/pan/network_state.c" -o "$out/state"
"$cc" $CFLAGS -DZX300_DISPLAY_LIBRARY='"/system/vendor/sony/lib/libzx300_display_r7.so"' "$root/tools/zx300_native_ui.c" -o "$out/ZX300NativeUI"
"$cc" $CFLAGS -fPIC -shared "$root/tools/zx300_native_pacing.c" -ldl -lpthread -o "$out/libzx300_pacing.so"
mkdir -p "$out/egl-headers"
cp -R /opt/wiliwili-sysroot/usr/include/EGL /opt/wiliwili-sysroot/usr/include/KHR "$out/egl-headers/"
"$cc" $CFLAGS -fPIC -shared -DEGL_NO_X11 -I"$out/egl-headers" "$root/tools/wiliwili-zx300/sony-display.c" -ldl -lpthread -o "$out/libzx300_display_r7.so"
cp "$alsa/lib/libasound.a" "$out/relink/"
echo 'Native programs and relink objects built.'

"$cc" -std=c11 -Os -Wall -Wextra -Werror -I"$deps/https-arm/include" -I"$deps/cjson-1.7.19" "$root/tools/pan/cloud_music.c" "$deps/cjson-1.7.19/cJSON.c" -L"$deps/https-arm/lib" -lcurl -lmbedtls -lmbedx509 -lmbedcrypto -pthread -lm -o "$out/cloud-music"
"$cc" -std=c11 -Os -Wall -Wextra -Werror -I"$deps/https-arm/include" "$root/tools/wiliwili-zx300/network-probe.c" -L"$deps/https-arm/lib" -lcurl -lmbedtls -lmbedx509 -lmbedcrypto -pthread -lm -o "$out/wiliwili-network-probe"
