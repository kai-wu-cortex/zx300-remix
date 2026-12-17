#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?Usage: build.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
out=$(cd "$out" && pwd)
for cmd in rustc wasm2js python3 node; do command -v "$cmd" >/dev/null || { echo "Missing: $cmd" >&2; exit 1; }; done
rustc --edition=2021 --test "$here/engine.rs" -o "$out/engine-test"
"$out/engine-test"
rustc --edition=2021 --crate-type=cdylib --target wasm32-unknown-unknown -C panic=abort -C opt-level=3 -C lto=fat -C target-cpu=mvp -C target-feature=-bulk-memory,-reference-types,-multivalue,-sign-ext,-nontrapping-fptoint -C link-arg=-zstack-size=65536 "$here/engine.rs" -o "$out/engine.wasm"
wasm2js "$out/engine.wasm" -o "$out/engine.raw.js"
python3 "$here/build.py" "$out/engine.raw.js" "$out"
node "$here/engine-test.js" "$out/engine.js"
python3 "$here/patch_entry.py" "$here/../../resources/astrapod/SonyWiliEntry.qml" "$out/SonyWiliEntry.qml"
printf 'Game hub build complete: %s\n' "$out"
