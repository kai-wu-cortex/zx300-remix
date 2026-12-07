#!/bin/sh
# Apple Silicon desktop simulator only, NOT an ARM32 Walkman executable.
set -eu
project=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
build=$(mktemp -d /tmp/zx300-sim.XXXXXX)
ln -s "$project/sources/rockbox-nwa30" "$build/source"
ln -s "$project/tools" "$build/host-tools"
mkdir "$build/output"
cd "$build/output"
printf 'Simulator build directory: %s\n' "$build"
RB_SIM_CC="$build/host-tools/clang_simulator.py" \
RB_SIM_AR=ar RB_SIM_CPP=cpp \
    ../source/tools/configure --target=sonynwzx300 --type=s
# Core/UI build only. Some optional codecs (e.g. cRSID) use GCC nested
# functions, which Apple Clang cannot compile. They are not UI prerequisites.
make -j4 "$(pwd)/rockboxui"
printf 'Desktop simulator: %s/output/rockboxui\n' "$build"
