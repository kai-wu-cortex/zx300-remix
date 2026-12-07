#!/system/bin/sh
# Isolated offscreen test; Sony UI and input ownership stay unchanged.
set -eu
bb=/system/xbin/busybox
runtime=/tmp/wiliwili-runtime
storage=/contents/.wiliwili-zx300
[ -f "$storage/wiliwili" ] || exit 2
mkdir -p "$runtime" /tmp/wiliwili-config
if ! $bb grep -q " $runtime " /proc/mounts; then
    $bb mount -o bind "$storage" "$runtime"
    $bb mount -o remount,bind,ro,exec "$runtime"
fi
ulimit -c 0
cd "$runtime"
export SDL_VIDEODRIVER=offscreen
export SDL_VIDEO_EGL_DRIVER=/system/lib/libMali_linux.so
export SDL_VIDEO_GL_DRIVER=/system/lib/libMali_linux.so
export XDG_CONFIG_HOME=/tmp/wiliwili-config
export SSL_CERT_FILE="$runtime/ca.pem"
export CURL_CA_BUNDLE="$runtime/ca.pem"
export ZX300_SMOKE_FRAMES=60
export ZX300_CAPTURE_RGBA=/tmp/wiliwili-settings.rgba
unset ZX300_FBDEV_WINDOW
# The proprietary driver dynamically reopens libMali_linux.so by basename.
exec $bb timeout -t 25 "$runtime/ld-linux-armhf.so.3" \
    --library-path "$runtime/lib:/system/lib" "$runtime/wiliwili"
