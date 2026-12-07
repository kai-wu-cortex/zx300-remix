#!/bin/sh
# Build in zx300-build-env from the pinned release archives documented in r22.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
out="$root/build/pan-r22"
prefix="$out/https-arm"
export PATH=/opt/zx300-toolchain/bin:$PATH
export CC=zx300-gcc AR=zx300-ar RANLIB=zx300-ranlib STRIP=zx300-strip
export CFLAGS='-Os -mcpu=cortex-a7 -mfpu=vfpv3-d16 -mfloat-abi=hard'
make -C "$out/mbedtls-3.6.8" -j4 lib
mkdir -p "$prefix/include" "$prefix/lib"
cp -R "$out/mbedtls-3.6.8/include/mbedtls" "$out/mbedtls-3.6.8/include/psa" "$prefix/include/"
cp "$out/mbedtls-3.6.8/library/"*.a "$prefix/lib/"
cd "$out/curl-8.23.0"
./configure --host=arm-linux-gnueabihf --prefix="$prefix" \
    --with-mbedtls="$prefix" --disable-shared --enable-static \
    --with-ca-bundle=/tmp/zx300-pan-r22/ca.pem --without-ca-path \
    --without-zlib --without-brotli --without-zstd --without-libpsl \
    --without-libidn2 --without-libssh2 --without-librtmp --without-nghttp2 \
    --without-nghttp3 --without-ngtcp2 --disable-ldap --disable-ldaps \
    --disable-ftp --disable-rtsp --disable-dict --disable-telnet --disable-tftp \
    --disable-pop3 --disable-imap --disable-smtp --disable-gopher --disable-mqtt \
    --disable-manual --disable-libcurl-option --disable-docs
make -j4
make install
"$STRIP" "$prefix/bin/curl"
