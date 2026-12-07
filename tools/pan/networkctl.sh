#!/system/xbin/busybox sh
set -eu
B=/system/xbin/busybox
BASE=/system/vendor/rockbox-zx300/network
STATE=/data/rockbox-zx300/network
ROOT=/tmp/zx300-pan-r22
umask 077
$B mkdir -p "$STATE" "$ROOT" /contents/.astrapod-zx300/cloud
$B chmod 700 "$STATE" "$ROOT"
$B ln -sf "$BASE/ca.pem" "$ROOT/ca.pem"
case "${1:-}" in
 init) exec "$BASE/state" init;;
 select)
    printf '%s\n' "${2:-}" | $B grep -Eq '^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$' || exit 2
    # Switching phones must release the existing owner before connect can start.
    if test -d "$ROOT/lock" && test "$(cat "$STATE/phone" 2>/dev/null)" != "$2"; then
        "$B" sh "$BASE/networkctl.sh" suspend || exit 3
    fi
    printf '%s\n' "$2" > "$STATE/phone.new"; $B mv "$STATE/phone.new" "$STATE/phone";;
 scan)
    # Inquiry needs the same radio as PAN. Gracefully pause our own service,
    # then restore the previously selected phone even if inquiry fails.
    scan_resume=0
    if test -d "$ROOT/lock"; then
        session=$($B cat "$ROOT/active")
        case "$session" in "$ROOT"/session-*) ;; *) exit 2;; esac
        test "$($B cat "$session/mode")" = connect || exit 2
        if test -f "$session/wake-owned"; then export ZX300_PAN_NATIVE_UI=1; fi
        if test -f "$STATE/autoconnect"; then scan_resume=1; fi
        "$B" sh "$BASE/networkctl.sh" suspend || exit 3
    fi
    scan_restore() {
        result=$?
        trap - EXIT HUP INT TERM
        if test "$scan_resume" = 1; then
            "$B" sh "$BASE/networkctl.sh" resume >/dev/null 2>&1 || true
        fi
        exit "$result"
    }
    trap scan_restore EXIT
    trap 'exit 143' HUP INT TERM
    "$B" sh "$BASE/service.sh" scan;;
 connect|resume)
    if test "$1" = resume && test ! -f "$STATE/autoconnect"; then exit 0; fi
    $B touch "$STATE/autoconnect"
    test -s "$STATE/phone" || { echo no_phone >&2; exit 2; }
    if test -d "$ROOT/lock"; then exit 0; fi
    "$BASE/state" init || exit 3
    trap '' HUP
    "$B" setsid "$B" sh "$BASE/service.sh" connect >"$ROOT/service.log" 2>&1 </dev/null &
    # Wait for the detached service's startup acknowledgement before the caller
    # exits (old adbd tears down a foreground terminal very quickly).
    n=0
    while test ! -f "$ROOT/active"; do n=$((n+1));test "$n" -le 50 || exit 4;$B usleep 100000;done
    ;;
 disconnect|suspend)
    if test "$1" = disconnect; then $B rm -f "$STATE/autoconnect"; fi
    if test -r "$ROOT/active"; then
        session=$($B cat "$ROOT/active")
        case "$session" in "$ROOT"/session-*) $B touch "$session/stop";; *) exit 2;; esac
        n=0
        while test -d "$ROOT/lock"; do
            n=$((n+1)); test "$n" -le 8 || exit 3; $B sleep 1
        done
    fi;;
 status)
    test ! -r "$ROOT/status" || $B cat "$ROOT/status"
    test ! -r "$STATE/phone" || $B cat "$STATE/phone";;
 *) exit 2;;
esac
