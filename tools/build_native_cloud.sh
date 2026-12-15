#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
out="${NATIVE_CLOUD_OUT:-$root/build/sony-cloud-r31}"
cc=/opt/zx300-toolchain/bin/zx300-gcc
mkdir -p "$out"
# Optional launcher policy. The normal build has no Rust dependency.
set --
if [ "${ZX300_RUST_LITE:-0}" = 1 ]; then
    src="$root/tools/native-cloud/rust-lite"
    obj="$out/rust-lite"
    mkdir -p "$obj"
    rustc --edition=2021 --test "$src/policy.rs" -o "$obj/policy-test"
    "$obj/policy-test"
    rustc --edition=2021 --target armv7-unknown-linux-gnueabihf --crate-type staticlib \
        -C opt-level=s -C panic=abort -C codegen-units=1 -C target-cpu=cortex-a7 \
        -C relocation-model=pic "$src/policy.rs" -o "$obj/libpolicy.a"
    "$cc" -std=c11 -Os -c "$src/eh_abort.c" -o "$obj/eh_abort.o"
    set -- -DZX300_RUST_LITE -ffunction-sections -fdata-sections -static-libgcc \
        -Wl,--gc-sections "$obj/eh_abort.o" "$obj/libpolicy.a" -ldl \
        -Wl,--no-as-needed -lpthread -Wl,--as-needed
    "$cc" -std=c11 -Os "$src/smoke.c" "$@" -o "$obj/smoke"
fi
"$cc" -std=c11 -O2 -Wall -Wextra -Wno-misleading-indentation -I"$root/build/pan-r22/cjson-1.7.19" -I"$root/sources/astrapod/apps-ipod/ui" "$root/tools/zx300_launcher.c" "$root/build/pan-r22/cjson-1.7.19/cJSON.c" "$root/sources/astrapod/apps-ipod/ui/qrcodegen.c" "$@" -lm -lrt -o "$out/launcher"
if [ "${ZX300_RUST_LITE:-0}" = 1 ]; then
    LC_ALL=C python3 "$src/check_abi.py" "$out/launcher" "$obj/smoke"
fi
"$cc" -std=c11 -O2 -Wall -Wextra -Wno-misleading-indentation -I/opt/zx300-toolchain/alsa/usr/include "$root/tools/native-cloud/player.c" -L/opt/zx300-toolchain/alsa/usr/lib -lasound -ldl -lm -lpthread -lrt -o "$out/cloud-player"
python3 "$root/tools/build_sony_cloud_script.py" --output "$out/sony-cloud-body.js"
