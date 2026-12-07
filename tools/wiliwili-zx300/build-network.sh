#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
out="$root/build/wiliwili-zx300/r4"
prefix="$root/build/pan-r22/https-arm"
mkdir -p "$out"
/opt/zx300-toolchain/bin/zx300-gcc -std=c11 -Os -Wall -Wextra -Werror \
 -I"$prefix/include" "$root/tools/wiliwili-zx300/network-probe.c" \
 -L"$prefix/lib" -lcurl -lmbedtls -lmbedx509 -lmbedcrypto -pthread -lm \
 -o "$out/wiliwili-network-probe"
