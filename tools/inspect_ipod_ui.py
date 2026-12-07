#!/usr/bin/env python3
"""Inventory IMG1 encryption and export a plaintext SilverDB string table.

This does not decrypt OSOS. Container formats follow freemyipod/wInd3x;
SilverDB records follow spotlightishere/silverutil.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from extract_silver_images import records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--strings', type=Path)
    args = parser.parse_args()
    raw = args.firmware.read_bytes()
    if raw[0x100:0x104] != b']ih[':
        raise ValueError('not an iPod firmware directory')
    directory = struct.unpack_from('<I', raw, 0x104)[0]
    sectors = [n for n in (512, 2048, 4096) if raw[directory+n:directory+n+4] in (b'!ATA', b'DNAN')]
    if len(sectors) != 1:
        raise ValueError('ambiguous directory sector')
    images = []
    body_offsets = {b'8702': 0x800, b'8720': 0x600, b'8730': 0x600,
                    b'8723': 0x400, b'8740': 0x400}
    for at in range(directory + sectors[0], directory + sectors[0] + 16 * 40, 40):
        e = struct.unpack_from('<4s4s8I', raw, at)
        if e[0] not in (b'!ATA', b'DNAN'):
            break
        for offset in (e[3], e[3] + 4096):
            if raw[offset:offset+4] not in body_offsets:
                continue
            version = raw[offset+4:offset+7].decode('ascii')
            format_id = raw[offset+7]
            body_length = struct.unpack_from('<I', raw, offset+12)[0]
            header_size = body_offsets[raw[offset:offset+4]]
            body = raw[offset+header_size:offset+header_size+body_length]
            if len(body) != body_length:
                raise ValueError('truncated IMG1 body')
            images.append(dict(name=e[1][::-1].decode('ascii'), img1_offset=offset,
                               soc=raw[offset:offset+4].decode('ascii'), version=version,
                               format=format_id, encrypted=format_id in (1, 3),
                               body_length=body_length, body_sha256=hashlib.sha256(body).hexdigest()))
            break
    report = dict(source=str(args.firmware), source_sha256=hashlib.sha256(raw).hexdigest(),
                  images=images, decryption_performed=False)
    if args.strings:
        data = args.strings.read_bytes()
        strings = []
        for section, ident, value in records(data):
            if section == 'Str ':
                strings.append(dict(id=f'{ident:08x}', text=value.rstrip(b'\0').decode('utf-8')))
        report['strings'] = dict(source=str(args.strings), sha256=hashlib.sha256(data).hexdigest(),
                                 count=len(strings), entries=strings)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(f'{len(images)} IMG1 images; {len(report.get("strings", {}).get("entries", []))} plaintext strings; no decryption performed')


if __name__ == '__main__':
    main()
