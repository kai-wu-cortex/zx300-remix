#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
out="${NATIVE_CLOUD_OUT:-$root/build/sony-cloud-r31}"
cc=/opt/zx300-toolchain/bin/zx300-gcc
mkdir -p "$out"
sh "$root/tools/native-cloud/build_launcher.sh" "$cc" "$out" \
    "$root/build/pan-r22/cjson-1.7.19" "$root/tools/native-cloud/qr"
sh "$root/tools/native-cloud/build_player.sh" "$cc" "$out" /opt/zx300-toolchain/alsa/usr
python3 "$root/tools/build_sony_cloud_script.py" --output "$out/sony-cloud-body.js"
