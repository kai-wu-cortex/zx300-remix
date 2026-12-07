#!/bin/sh
# Run in the Linux build container. Uses fake EGL, never opens real graphics/input.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
testdir=$(mktemp -d /tmp/zx-display-test.XXXXXX)
trap 'rm -rf "$testdir"' EXIT
chmod 755 "$testdir"
cc -DEGL_NO_X11 -DFAKE_EGL -fPIC -shared "$root/tools/wiliwili-zx300/test-display-egl.c" -o "$testdir/libfakeegl.so"
cc -DEGL_NO_X11 -fPIC -shared "$root/tools/wiliwili-zx300/sony-display.c" -ldl -lpthread -o "$testdir/libdisplay.so"
cc -DEGL_NO_X11 "$root/tools/wiliwili-zx300/test-display-egl.c" -L"$testdir" -Wl,-rpath,"$testdir" -lfakeegl -o "$testdir/test"
LD_PRELOAD="$testdir/libdisplay.so" "$testdir/test"
setpriv --reuid=100 --regid=100 --clear-groups env LD_PRELOAD="$testdir/libdisplay.so" "$testdir/test"
if test "${1:-}" = before;then
 cc -DEGL_NO_X11 -I"$root/tools/wiliwili-zx300" -fPIC -shared "$root/build/wiliwili-zx300/r5/sony-display-before.c" -ldl -lpthread -o "$testdir/libbefore.so"
 ulimit -c 0
 if LD_PRELOAD="$testdir/libbefore.so" "$testdir/test";then echo 'ERROR: regression did not reproduce';exit 1;else echo 'Old display lifecycle regression reproduced (expected failure)';fi
fi
