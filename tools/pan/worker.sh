#!/system/xbin/busybox sh
set -eu
BASE=/system/vendor/rockbox-zx300/network
if test "${1:-}" = ui-logout; then exec "$BASE/cloud-music" "$@"; fi
"$BASE/state" init >/dev/null
/system/xbin/busybox ln -sf "$BASE/ca.pem" /tmp/zx300-pan-r22/ca.pem
exec "$BASE/cloud-music" "$@"
