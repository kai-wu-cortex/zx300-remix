"""Build isolated ARM test programs. Never connect to, deploy to or scan a device."""
import argparse
import hashlib
from pathlib import Path
import subprocess


def pinned(path, expected):
    resolved = path.resolve(strict=True)
    if hashlib.sha256(resolved.read_bytes()).hexdigest() != expected:
        raise ValueError("Sony 2.02 binary mismatch in " + path.name)
    return str(resolved)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("zig", "client", "core", "libcxx", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--mode", choices=("probe", "lookup", "scan", "partial", "indexer"), default="probe")
    args = parser.parse_args()
    libs = [
        pinned(args.client, "3a923618964d2894aced9d382e951e903141f00630591a4737ac04e2bd19608f"),
        pinned(args.core, "07f97cc50b71fbc99317d459c14b54216541d0ca8b5f85585060fb3c0ad460cf"),
        pinned(args.libcxx, "9fadee972dd7b59eb9f8d12d74c8376c8c52b7e0a71fc8236fbe4d3fdcf5df5b"),
    ]
    exe = str(args.zig.resolve(strict=True))
    source = Path(__file__).resolve().parent / "native-cloud" / "sony_catalog_probe.cpp"
    args.out.mkdir(parents=True, exist_ok=True)
    output = args.out / ("sony-catalog-" + args.mode)
    obj = output.with_suffix(".o")
    for dest in (output, obj):
        if dest.is_symlink() or dest.exists():
            raise FileExistsError("Use a fresh destination for " + dest.name)
    target = ["-target", "arm-linux-gnueabihf.2.23", "-mcpu=cortex_a7",
              "-mfpu=vfpv3-d16", "-mfloat-abi=hard"]
    flags = [] if args.mode == "probe" else ["-DZX_CATALOG_TEST_" + args.mode.upper(),
                                             "-fno-sized-deallocation"]
    if args.mode == "partial":
        flags.append("-DZX_CATALOG_TEST_SCAN")
    subprocess.run([exe, "c++", *target, "-std=c++11", "-Oz", "-fno-exceptions", "-fno-rtti",
                    "-Wall", "-Wextra", "-Werror", *flags, "-c", str(source), "-o", str(obj)], check=True)
    # Use the system libc++ for runtime ownership. The C++ driver would add
    # the toolchain runtime as well, which changes shared_ptr destruction.
    subprocess.run([exe, "cc", *target, str(obj), *libs, "-lpthread", "-o", str(output)], check=True)
    data = output.read_bytes()
    if data[:6] != b"\x7fELF\x01\x01" or data[18:20] != b"\x28\x00":
        raise ValueError("Expected a little-endian ARM32 executable")
    if (b"MediaScanner8ScanFileE" in data) != (args.mode in ("scan", "partial", "indexer")):
        raise ValueError("Unexpected scan capability")
    print(hashlib.sha256(data).hexdigest(), output.name)


if __name__ == "__main__":
    main()
