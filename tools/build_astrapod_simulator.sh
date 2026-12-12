#!/bin/sh
# Native macOS UI build; device binaries are kept separate.
set -eu
project=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cp "$project/resources/astrapod/zx300_output_route.h" "$project/sources/astrapod/firmware/export/zx300_output_route.h"
mkdir -p "$project/build/astrapod-simulator"
# Rockbox's make rules require paths without spaces.
for pair in source:sources/astrapod sim:build/astrapod-simulator host-tools:tools; do
    alias=/tmp/zx300-astrapod-${pair%%:*}
    target=$project/${pair#*:}
    if test ! -e "$alias"; then ln -s "$target" "$alias"; fi
    test "$(CDPATH= cd -- "$alias" && pwd -P)" = "$(CDPATH= cd -- "$target" && pwd -P)"
done
cd /tmp/zx300-astrapod-sim
RB_SIM_CC=/tmp/zx300-astrapod-host-tools/clang_simulator.py RB_SIM_AR=ar RB_SIM_CPP=cpp \
    /tmp/zx300-astrapod-source/tools/configure --target=sonynwzx300 --type=s --appsdir=apps-ipod
cp "$project/resources/astrapod/about_art.h" about_art.h
make -j8 CODECS='/tmp/zx300-astrapod-sim/lib/rbcodec/codecs/flac.codec /tmp/zx300-astrapod-sim/lib/rbcodec/codecs/wav.codec' \
    ROCKS= VERSION=0.4.1-zx300-c3b1be7-r11-sim
mkdir -p simdisk/.rockbox/codecs
cp lib/rbcodec/codecs/flac.codec lib/rbcodec/codecs/wav.codec simdisk/.rockbox/codecs/
