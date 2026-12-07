#!/bin/sh
# Run inside the project's Linux build container. No device access.
# Requires GCC/binutils arm-linux-gnueabihf, make, perl, dpkg-deb and automake.
set -eu
project=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
stage=${ZX300_TOOLCHAIN_DIR:-/opt/zx300-toolchain}
mkdir -p "$stage/sysroot" "$stage/bin"
for package in libc6-armhf-cross libc6-dev-armhf-cross; do
    dpkg-deb -x "$project/build/downloads/${package}_2.23.deb" "$stage/sysroot"
done
# Kernel UAPI headers are supplied separately from glibc's userspace headers.
for dir in asm asm-generic linux; do
    cp -a "/usr/arm-linux-gnueabihf/include/$dir" "$stage/sysroot/usr/arm-linux-gnueabihf/include/"
done
cat > "$stage/bin/zx300-gcc" <<'EOF'
#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../sysroot" && pwd)
exec arm-linux-gnueabihf-gcc --sysroot="$root" -nostdinc \
    -isystem "$(arm-linux-gnueabihf-gcc -print-file-name=include)" \
    -isystem "$root/usr/arm-linux-gnueabihf/include" \
    -B"$root/usr/arm-linux-gnueabihf/lib/" \
    -L"$root/usr/arm-linux-gnueabihf/lib" "$@"
EOF
chmod +x "$stage/bin/zx300-gcc"
cat > "$stage/bin/zx300-cpp" <<'EOF'
#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../sysroot" && pwd)
exec arm-linux-gnueabihf-cpp --sysroot="$root" -nostdinc \
    -isystem "$(arm-linux-gnueabihf-gcc -print-file-name=include)" \
    -isystem "$root/usr/arm-linux-gnueabihf/include" "$@"
EOF
chmod +x "$stage/bin/zx300-cpp"
for tool in ar as ld nm objcopy objdump ranlib readelf size strip gcc-ar gcc-ranlib; do
    ln -sf "$(command -v arm-linux-gnueabihf-$tool)" "$stage/bin/zx300-$tool"
done
mkdir -p "$stage/alsa-source" "$stage/alsa-build"
tar xf "$project/build/downloads/alsa-lib-1.0.19.tar.bz2" -C "$stage/alsa-source" --strip-components=1
cp /usr/share/misc/config.guess /usr/share/misc/config.sub "$stage/alsa-source/"
cd "$stage/alsa-build"
CC="$stage/bin/zx300-gcc" CFLAGS='-O2 -mcpu=cortex-a7 -mfpu=vfpv3-d16 -mfloat-abi=hard' \
    ../alsa-source/configure --host=arm-linux-gnueabihf \
    --prefix=/usr --disable-python --disable-shared --enable-static
make -j4
make install DESTDIR="$stage/alsa"
mkdir -p "$project/build/probe"
"$stage/bin/zx300-gcc" -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror \
    -mcpu=cortex-a7 -mfpu=vfpv3-d16 -mfloat-abi=hard \
    "$project/tools/zx300_probe.c" -o "$project/build/probe/zx300-probe-armhf"
"$stage/bin/zx300-gcc" -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror \
    -mcpu=cortex-a7 -mfpu=vfpv3-d16 -mfloat-abi=hard \
    "$project/tools/zx300_codec_check.c" -ldl -o "$project/build/probe/zx300-codec-check-armhf"
