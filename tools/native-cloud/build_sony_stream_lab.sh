#!/bin/sh
# SPDX-License-Identifier: MIT
# Standalone development artifacts. Never start, deploy or package the tools.
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cc=$1
out=$2
mkdir -p "$out"
rustc --edition=2021 --test -Dwarnings "$src/rust-lite/policy.rs" -o "$out/test-policy"
"$out/test-policy"
sh "$src/rust-lite/build_arm.sh" "$cc" "$out"
build() {
    program=$1
    source=$2
    shift 2
    case "$source" in
        *.cpp) set -- -std=c++11 -fno-exceptions -fno-rtti "$@" ;;
        *) set -- -std=c11 "$@" ;;
    esac
    "$cc" -Os -Wall -Wextra -Wno-misleading-indentation \
        -ffunction-sections -fdata-sections "$@" "$src/$source" \
        -Wl,--gc-sections "$out/eh_abort.o" "$out/libpolicy.a" \
        -static-libgcc -ldl -lpthread -lm -lrt -o "$out/$program"
}
build sony-stream-reader sony_stream_reader.c
build sony-stream-drain-test test_sony_stream_drain.c
build sony-stream-parent-test test_sony_stream_parent.c
build sony-stream-catalog-parent-test test_sony_stream_parent.c -DZX_SONY_CATALOG_LAB
build sony-stream-catalog-reader sony_stream_reader.c -DZX_SONY_CATALOG_LAB
if [ -n "${ZX_CATALOG_CJSON_DIR:-}" ]; then
    build sony-clock-test test_sony_online_clock.c -DZX_SONY_CATALOG_LAB \
        "-I$ZX_CATALOG_CJSON_DIR" "$ZX_CATALOG_CJSON_DIR/cJSON.c"
    build sony-catalog-handoff-test test_sony_stream_parent.c -DZX_SONY_CATALOG_LAB \
        -DZX_SONY_CATALOG_HANDOFF_TEST "-I$ZX_CATALOG_CJSON_DIR" "$ZX_CATALOG_CJSON_DIR/cJSON.c"
fi
if [ "${ZX_BUILD_CATALOG_FIXTURE:-0}" = 1 ]; then
    build sony-catalog-partial-test test_sony_catalog_fs.c
fi
"$cc" -std=c11 -Os -Wall -Wextra -Wno-misleading-indentation -c "$src/sony_stream_parent.c" -o "$out/sony-stream-parent.o"
build sony-track-sequence-test test_sony_track_sequence.cpp "$out/sony-stream-parent.o"
suffix=$(od -An -N6 -tx1 /dev/urandom | tr -d ' \n')
test "${#suffix}" -eq 12
build sony-stream-probe test_sony_stream_fs.c "-DSS_PROBE_SUFFIX=\"$suffix\""
printf '%s\n' "/tmp/zx-ss-probe-$suffix" > "$out/probe-path.txt"
sha256sum "$out/sony-stream-catalog-parent-test" "$out/sony-stream-catalog-reader" \
          "$out/sony-stream-reader" "$out/sony-stream-probe" "$out/sony-stream-drain-test" \
          "$out/sony-stream-parent-test" "$out/sony-stream-parent.o" "$out/sony-track-sequence-test"
