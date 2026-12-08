"""Quiesce the pinned bootstrap before replacing its executable inode.

Called inside the device transaction lock, after compatibility/input checks and
before remount,rw. Never kill a PID by name or restart against partial payloads.
"""
from .layout import WAMPY, WAMPY_SHA256


def stop_wampy_script():
    return f'''# Release the old executable before replacement (otherwise remount,ro can fail).
test "$($B grep -c '^service wampy ' /init.wampy.rc)" = 1
$B grep -Eq '^service wampy /bin/logwrapper /{WAMPY}[[:space:]]*$' /init.wampy.rc
wampy_holders() {{
 holders=0
 for exe in /proc/[0-9]*/exe; do
  test -e "$exe" || continue
  target=$($B readlink "$exe") || {{ test ! -e "$exe" && continue; return 1; }}
  case "$target" in
   /{WAMPY}|'/{WAMPY} (deleted)'|/{WAMPY}.zx300-original|'/{WAMPY}.zx300-original (deleted)')
    digest=$($B sha256sum "$exe") || {{ test ! -e "$exe" && continue; return 1; }}
    test "${{digest%% *}}" = {WAMPY_SHA256} || return 1
    holders=1 ;;
  esac
 done
}}
service=$(getprop init.svc.wampy)
case "$service" in running|stopped) ;; *) echo 'Unknown Wampy service state; keep transaction and stop.' >&2; exit 1;; esac
wampy_holders
if test "$service" = stopped; then
 test "$holders" = 0
else
 stop wampy
 n=0
 while :; do
  service=$(getprop init.svc.wampy)
  case "$service" in running|stopping|stopped) ;; *) exit 1;; esac
  wampy_holders
  if test "$service" = stopped && test "$holders" = 0; then break; fi
  n=$((n+1)); test "$n" -lt 60
  $B usleep 100000
 done
fi
'''
