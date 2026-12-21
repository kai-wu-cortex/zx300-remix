#!/bin/sh
# SPDX-License-Identifier: MIT
# Both the standalone player and the first-install core use this launcher.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cc=$1
out=$2
json=$3
qr=$4
rel=$out/relink
mkdir -p "$rel"
src=$root/tools/native-cloud/rust-lite
obj=$out/rust-lite
flags="-std=c11 -O2 -Wall -Wextra -Wno-misleading-indentation"
set --
policy=${ZX300_RUST_LITE:-1}
case "$policy" in
    0) ;;
    1)
        mkdir -p "$obj"
        rustc --edition=2021 --test "$src/policy.rs" -o "$obj/policy-test"
        "$obj/policy-test"
        # Check the standalone validator too. Automatic queue control is off.
        rustc --edition=2021 --test "$src/sony_session.rs" -o "$obj/sony-session-test"
        "$obj/sony-session-test"
        sh "$src/build_arm.sh" "$cc" "$obj"
        flags="$flags -DZX300_RUST_LITE -ffunction-sections -fdata-sections"
        set -- -static-libgcc -Wl,--gc-sections "$obj/eh_abort.o" "$obj/libpolicy.a" \
            -ldl -Wl,--no-as-needed -lpthread -Wl,--as-needed
        ;;
    *) echo "ZX300_RUST_LITE must be 0 or 1" >&2; exit 2 ;;
esac
# The Rust launcher provisions its own file at idle. The old lab switch
# remains accepted so an existing explicit zero still disables file swap.
case "${ZX300_VAR_SWAP:-${ZX300_LAB_VAR_SWAP:-$policy}}" in
    0) flags="$flags -DZX300_VAR_SWAP=0" ;;
    1)
        test "$policy" = 1 || { echo "Disk swap requires Rust" >&2; exit 2; }
        flags="$flags -DZX300_VAR_SWAP=1"
        ;;
    *) echo "ZX300_VAR_SWAP must be 0 or 1" >&2; exit 2 ;;
esac
"$cc" $flags -I"$json" -I"$qr" -c "$root/tools/zx300_launcher.c" -o "$rel/launcher.o"
"$cc" $flags -I"$json" -c "$json/cJSON.c" -o "$rel/cJSON.o"
"$cc" $flags -c "$qr/qrcodegen.c" -o "$rel/qrcodegen.o"
"$cc" "$rel/launcher.o" "$rel/cJSON.o" "$rel/qrcodegen.o" "$@" -lm -lrt -o "$out/launcher"
if [ "$policy" = 1 ]; then
    LC_ALL=C python3 "$src/check_abi.py" "$out/launcher" "$obj/smoke"
fi
