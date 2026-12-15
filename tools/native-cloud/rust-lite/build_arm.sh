#!/bin/sh
# SPDX-License-Identifier: MIT
# Build the same hard-float policy and C ABI probe for the target and CI.
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cc=$1
obj=$2
mkdir -p "$obj"
rustc --edition=2021 --target armv7-unknown-linux-gnueabihf --crate-type staticlib \
    -C opt-level=s -C panic=abort -C codegen-units=1 -C target-cpu=cortex-a7 \
    -C relocation-model=pic "$src/policy.rs" -o "$obj/libpolicy.a"
"$cc" -std=c11 -Os -c "$src/eh_abort.c" -o "$obj/eh_abort.o"
"$cc" -std=c11 -Os "$src/smoke.c" -static-libgcc -Wl,--gc-sections \
    "$obj/eh_abort.o" "$obj/libpolicy.a" -ldl -lpthread -lm -o "$obj/smoke"
