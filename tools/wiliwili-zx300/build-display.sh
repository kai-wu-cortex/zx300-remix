#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
out="${ZX300_DISPLAY_OUT:-$root/build/wiliwili-zx300/r3}"
headers=/tmp/zx-egl-headers
mkdir -p "$out" "$headers"
cp -r /opt/wiliwili-sysroot/usr/include/EGL /opt/wiliwili-sysroot/usr/include/KHR "$headers/"
cc=/opt/zx300-toolchain/bin/zx300-gcc
"$cc" -O2 -Wall -Wextra -Werror -shared -fPIC -DEGL_NO_X11 -I"$headers" "$root/tools/wiliwili-zx300/sony-display.c" -ldl -lpthread -o "$out/libzx300_display.so"
"$cc" -O2 -Wall -Wextra -Werror -DZX300_DISPLAY_LIBRARY='"/system/vendor/sony/lib/libzx300_display_r7.so"' "$root/tools/zx300_native_ui.c" -o "$out/ZX300NativeUI"
sh "$root/tools/wiliwili-zx300/build-controller.sh"
cp "$root/build/wiliwili-zx300/r2/wiliwili-controller" "$out/wiliwili-controller"
