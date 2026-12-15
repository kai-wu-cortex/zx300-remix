#!/bin/sh
# Application staging only. A bare nw-installer invocation is not a verified
# Wampy base, and its working directory may be removed on failure.
set -eu
umask 077
die() { printf '%s\n' "$1" >&2; exit 1; }
test "${RX_CONTEXT:-}" = 'offline-image-v1' || die missing-offline-context
test -n "${RX_ROOT:-}" && test "$RX_ROOT" != / || die invalid-root
test "$(pwd -P)" = "$RX_ROOT/contents/userdata" || die wrong-stage
test -d "$RX_ROOT/base" && test -f "$RX_ROOT/plan" || die missing-plan
test ! -L "$RX_ROOT/base" && test ! -L "$RX_ROOT/plan" || die unsafe-plan
test "$(cat "$RX_ROOT/plan")" = '@PLAN@' || die unmatched-transaction
test ! -e "$RX_ROOT/result" && test ! -L "$RX_ROOT/result" || die prior-result
test ! -e "$RX_ROOT/transaction" && test ! -L "$RX_ROOT/transaction" || die prior-transaction
test "$(cat "$RX_ROOT/base/model")" = '@MODEL@' || die wrong-model
test "$(cat "$RX_ROOT/base/version")" = '2.02' || die wrong-firmware
test "$(cat "$RX_ROOT/base/status")" = 'fresh-prepared' || die not-fresh
# Check the ABI before creating anything. This needs the Wampy-adapted
# display library, not the unmodified Sony plugin.
here=$(pwd -P)
(cd "$RX_ROOT/base" && sha256sum -c "$here/base.sha256" >/dev/null) || die incompatible-base
(cd "$RX_ROOT/base" && md5sum -c "$here/radio.md5" >/dev/null) || die incompatible-radio
(cd files && sha256sum -c ../payload.sha256 >/dev/null) || die damaged-application
tx="$RX_ROOT/transaction"
mkdir "$tx" || die transaction-in-use
state() { printf '%s\n' "$1" >"$tx/state.new" && mv "$tx/state.new" "$tx/state"; }
state preparing
mkdir "$tx/originals" "$tx/tree"
cp "$RX_ROOT/base/@WAMPY@" "$tx/originals/wampy"
cp "$RX_ROOT/base/@CONFIG@" "$tx/originals/appcfg"
(cd "$tx/originals" && sha256sum -c "$here/originals.sha256" >/dev/null) || die backup-mismatch
test "$(grep -c '^command: HgrmMediaPlayerApp$' "$tx/originals/appcfg")" = 1 || die unsupported-entry
state originals-verified
# All changes are inside the new tree. No service, partition or live path is touched.
mv files/system files/contents "$tx/tree/"
(cd "$tx/tree" && sha256sum -c "$here/payload.sha256" >/dev/null) || die copy-mismatch
cp "$tx/originals/wampy" "$tx/tree/@WAMPY@.zx300-original"
sed 's/^command: HgrmMediaPlayerApp$/command: ZX300NativeUI/' "$tx/originals/appcfg" >"$tx/tree/@CONFIG@"
test "$(grep -c '^command: ZX300NativeUI$' "$tx/tree/@CONFIG@")" = 1 || die invalid-entry
mkdir "$tx/tree/data"
mkdir "$tx/tree/data/rockbox-zx300"
: >"$tx/tree/data/rockbox-zx300/enabled"
state staged
# This is an intermediate result. Only the outer verifier may accept it.
printf '%s\n' '@PLAN@' > "$tx/ready"
