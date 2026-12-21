#!/bin/sh
# SPDX-License-Identifier: MIT. Reuse the launcher's Rust panic shim and
# preserve all link inputs in relink/ for the first-install source kit.
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cc=$1
out=$2
alsa=$3
rel=$out/relink
mkdir -p "$rel"
flags="-std=c11 -O2 -Wall -Wextra -Wno-misleading-indentation"
set --
case "${ZX300_RUST_LITE:-1}" in
  1)
    flags="$flags -DZX300_RUST_LITE"
    rustc --edition=2021 --test -O "$src/rust-lite/remix_dsp.rs" -o "$out/rust-lite/dsp-test"
    "$out/rust-lite/dsp-test"
    rustc --edition=2021 --target armv7-unknown-linux-gnueabihf --crate-type staticlib \
      -C opt-level=3 -C panic=abort -C codegen-units=1 -C target-cpu=cortex-a7 \
      -C relocation-model=pic "$src/rust-lite/remix_dsp.rs" -o "$rel/libremix_dsp.a"
    cp "$out/rust-lite/eh_abort.o" "$rel/dsp_abort.o"
    set -- -static-libgcc -Wl,--gc-sections "$rel/dsp_abort.o" "$rel/libremix_dsp.a"
    ;;
  0) ;;
  *) echo "ZX300_RUST_LITE must be 0 or 1" >&2; exit 2 ;;
esac
"$cc" $flags -I"$alsa/include" -c "$src/player.c" -o "$rel/cloud-player.o"
"$cc" "$rel/cloud-player.o" "$@" -L"$alsa/lib" -lasound -ldl -lm -lpthread -lrt -o "$out/cloud-player"
if [ "${ZX300_RUST_LITE:-1}" = 1 ]; then
    LC_ALL=C python3 "$src/rust-lite/check_abi.py" "$out/cloud-player"
fi
