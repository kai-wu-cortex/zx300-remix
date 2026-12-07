#!/usr/bin/env python3
"""Inspect/extract legacy Sony Android boot images, without executing firmware.

Handles the 512-byte MediaTek ramdisk header found in ZX300 boot images.
Does not unpack cpio paths or create an installable firmware package.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct


def parse_boot(data):
    if len(data) < 608 or data[:8] != b"ANDROID!":
        raise ValueError("not a complete legacy Android boot header")
    kernel_size, kernel_addr, ramdisk_size, ramdisk_addr, second_size, _, _, page = struct.unpack_from("<8I", data, 8)
    if page < 608 or page > 65536 or page & (page - 1):
        raise ValueError("invalid page size")
    if struct.unpack_from("<I", data, 40)[0] != 0:
        raise ValueError("only legacy v0 headers are supported")
    align = lambda n: (n + page - 1) // page * page
    ramdisk_offset = page + align(kernel_size)
    end = ramdisk_offset + ramdisk_size
    if not kernel_size or not ramdisk_size or end > len(data):
        raise ValueError("empty or truncated kernel/ramdisk")
    if second_size and ramdisk_offset + align(ramdisk_size) + second_size > len(data):
        raise ValueError("truncated second stage")
    ramdisk = data[ramdisk_offset:end]
    gzip_offset = 0
    if ramdisk[:4] == b"\x88\x16\x88\x58":
        gzip_offset = 512
        declared = struct.unpack_from("<I", ramdisk, 4)[0]
        if declared != len(ramdisk) - 512:
            raise ValueError("MediaTek ramdisk length mismatch")
    if ramdisk[gzip_offset:gzip_offset + 3] != b"\x1f\x8b\x08":
        raise ValueError("unsupported ramdisk compression")
    cpio = gzip.decompress(ramdisk[gzip_offset:])
    if cpio[:6] not in (b"070701", b"070702"):
        raise ValueError("ramdisk is not a newc cpio archive")
    metadata = dict(kernel_size=kernel_size, kernel_address=hex(kernel_addr),
                    ramdisk_size=ramdisk_size, ramdisk_address=hex(ramdisk_addr),
                    page_size=page, ramdisk_offset=ramdisk_offset,
                    gzip_offset_in_ramdisk=gzip_offset,
                    sha256=hashlib.sha256(data).hexdigest())
    return metadata, data[page:page + kernel_size], cpio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path, help="new output directory")
    args = parser.parse_args()
    metadata, kernel, cpio = parse_boot(args.image.read_bytes())
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    (args.output / "kernel.bin").write_bytes(kernel)
    (args.output / "ramdisk.cpio").write_bytes(cpio)
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
