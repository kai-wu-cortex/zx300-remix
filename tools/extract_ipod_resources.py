#!/usr/bin/env python3
"""Read an Apple iPod firmware directory and extract its plaintext FAT16 resources.

Does not decrypt the encrypted OSOS/AUPD images or communicate with a device.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct


def extract(source, output):
    data = source.read_bytes()
    assert data[0x100:0x104] == b']ih[', 'not an iPod firmware directory'
    offset = struct.unpack_from('<I', data, 0x104)[0]
    sectors = [n for n in (512, 2048, 4096) if data[offset+n:offset+n+4] in (b'!ATA', b'DNAN')]
    assert len(sectors) == 1, 'ambiguous firmware sector size'
    sector = sectors[0]
    entries = []
    for at in range(offset + sector, offset + sector + 16 * 40, 40):
        e = struct.unpack_from('<4s4s8I', data, at)
        if e[0] not in (b'!ATA', b'DNAN'):
            break
        name = e[1][::-1].decode('ascii')
        start = e[3] + (sector if name == 'rsrc' else 0)
        assert start + e[4] <= len(data), name
        entry = dict(name=name, directory_offset=e[3], length=e[4], entry_offset=e[6], checksum=e[7])
        # Only resolve the resource body here. Other images may have model-
        # specific prefix headers; their offsets above are raw directory data.
        if name == 'rsrc':
            entry.update(offset=start, sha256=hashlib.sha256(data[start:start+e[4]]).hexdigest())
        entries.append(entry)
    resource = next(e for e in entries if e['name'] == 'rsrc')
    raw = data[resource['offset']:resource['offset']+resource['length']]
    checksum_valid = None
    if resource['checksum']:
        checksum_valid = sum(raw) & 0xffffffff == resource['checksum']
        assert checksum_valid, 'resource checksum mismatch'
    else:
        body_offsets = {b'87202.0': 0x600, b'87302.0': 0x600,
                        b'87232.0': 0x400, b'87402.0': 0x400}
        assert raw[:7] in body_offsets and raw[7] == 4, 'expected signed plaintext Nano IMG1'
        assert resource['entry_offset'] == body_offsets[raw[:7]]
        body_size = struct.unpack_from('<I', raw, 12)[0]
        assert resource['entry_offset'] + body_size <= len(raw)

    base = resource['entry_offset']
    boot = raw[base:base+512]
    assert boot[510:512] == b'\x55\xaa' and boot[54:62] == b'FAT16   ', 'expected FAT16 resources'
    bps, spc, reserved, fats, roots, total16, media, spf = struct.unpack_from('<HBHBHHBH', boot, 11)
    assert bps == 512 and spc > 0 and fats in (1, 2)
    cluster_size = bps * spc
    fat_at = base + reserved * bps
    fat = raw[fat_at:fat_at+spf*bps]
    root_at = fat_at + fats * spf * bps
    data_at = root_at + ((roots * 32 + bps - 1) // bps) * bps
    manifest = []
    visited_directories = set()

    def chain(cluster):
        seen, chunks = set(), []
        while cluster < 0xfff8:
            assert cluster >= 2 and cluster not in seen and cluster*2+2 <= len(fat), 'invalid cluster chain'
            seen.add(cluster)
            at = data_at + (cluster - 2) * cluster_size
            assert at + cluster_size <= len(raw), 'cluster outside resource image'
            chunks.append(raw[at:at+cluster_size])
            cluster = struct.unpack_from('<H', fat, cluster*2)[0]
        return b''.join(chunks)

    def directory(contents, relative):
        lfn = {}
        for at in range(0, len(contents), 32):
            e = contents[at:at+32]
            if e[0] == 0:
                break
            if e[0] == 0xe5:
                lfn.clear()
                continue
            attr = e[11]
            if attr == 0x0f:
                lfn[e[0] & 31] = e[1:11] + e[14:26] + e[28:32]
                continue
            if lfn:
                name = b''.join(lfn[n] for n in sorted(lfn)).decode('utf-16le').split('\0',1)[0].rstrip('\uffff')
            else:
                stem, ext = e[:8].decode('ascii').rstrip(), e[8:11].decode('ascii').rstrip()
                name = stem + ('.' + ext if ext else '')
            lfn.clear()
            if attr & 8 or name in ('.', '..'):
                continue
            assert name and '/' not in name and '\\' not in name, 'unsafe resource path'
            path = relative / name
            cluster, size = struct.unpack_from('<H', e, 26)[0], struct.unpack_from('<I', e, 28)[0]
            if attr & 16:
                assert cluster not in visited_directories, 'directory cycle'
                visited_directories.add(cluster)
                directory(chain(cluster), path)
            else:
                content = chain(cluster) if size else b''
                assert size <= len(content), str(path)
                content = content[:size]
                dest = output / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(content)
                manifest.append(dict(path=str(path), size=size, sha256=hashlib.sha256(content).hexdigest()))
    output.mkdir(parents=True, exist_ok=True)
    directory(raw[root_at:root_at+roots*32], Path())
    result = dict(source=str(source), source_sha256=hashlib.sha256(data).hexdigest(),
                  sector_size=sector, images=entries, resource_checksum_valid=checksum_valid,
                  resource_encryption='plaintext FAT16; no AES decryption performed', files=manifest)
    (output / 'extraction-manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    print(f'{len(manifest)} resource files extracted to {output}')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('firmware',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    extract(a.firmware,a.output)
