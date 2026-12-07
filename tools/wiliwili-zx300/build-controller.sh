#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cc=/opt/zx300-toolchain/bin/zx300-gcc
"$cc" -std=c11 -O2 -Wall -Wextra -Werror -Wno-misleading-indentation \
 -I"$root/build/pan-r22/cjson-1.7.19" "$root/build/pan-r22/cjson-1.7.19/cJSON.c" \
 -I/opt/zx300-toolchain/alsa/usr/include "$root/tools/wiliwili-zx300/controller.c" \
 -L/opt/zx300-toolchain/alsa/usr/lib -lasound -ldl -lm -lpthread -lrt \
 -o "$root/build/wiliwili-zx300/r2/wiliwili-controller"
