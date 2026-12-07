#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
out="${NATIVE_CLOUD_OUT:-$root/build/sony-cloud-r31}"
cc=/opt/zx300-toolchain/bin/zx300-gcc
mkdir -p "$out"
"$cc" -std=c11 -O2 -Wall -Wextra -Wno-misleading-indentation -I"$root/build/pan-r22/cjson-1.7.19" -I"$root/sources/astrapod/apps-ipod/ui" "$root/tools/zx300_launcher.c" "$root/build/pan-r22/cjson-1.7.19/cJSON.c" "$root/sources/astrapod/apps-ipod/ui/qrcodegen.c" -lm -lrt -o "$out/launcher"
"$cc" -std=c11 -O2 -Wall -Wextra -Wno-misleading-indentation -I/opt/zx300-toolchain/alsa/usr/include "$root/tools/native-cloud/player.c" -L/opt/zx300-toolchain/alsa/usr/lib -lasound -ldl -lm -lpthread -lrt -o "$out/cloud-player"
python3 "$root/tools/build_sony_cloud_script.py" --output "$out/sony-cloud-body.js"
