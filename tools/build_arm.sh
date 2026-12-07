#!/bin/sh
# Linux container only. Produces local experimental binaries; never installs.
set -eu
project=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
stage=${ZX300_TOOLCHAIN_DIR:-/opt/zx300-toolchain}
source=${ZX300_SOURCE_DIR:-$project/sources/rockbox-nwa30}
output=${ZX300_BUILD_DIR:-$project/build/arm-rockbox}
test -x "$stage/bin/zx300-gcc"
test -f "$stage/alsa/usr/lib/libasound.a"
mkdir -p "$output"
# Source-tree generators may have been built for macOS by the simulator.
make -C "$source/tools" clean
cd "$output"
RB_HAGOROMO_PREFIX="$stage/bin/zx300-" RB_HAGOROMO_ALSA="$stage/alsa/usr" \
    "$source/tools/configure" --target=sonynwzx300 --type=n
make -j4 VERSION=c476628bafM-zx300-experimental
