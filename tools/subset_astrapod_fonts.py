#!/usr/bin/env python3
"""Subset PBF1 fonts for a RAM-only bring-up package; keep glyphs unchanged.

Uses the font reader's supported sorted-directory format (without FIX1).
Menu characters for English and Simplified Chinese plus Latin punctuation
are retained. This is a test resource, not complete music-title coverage.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import zipfile

HEADER = struct.Struct('<4s6H5I')
INDEX = struct.Struct('<IIHHBB')
REPLACEMENT = 0xfffd

def subset(data, wanted):
    h = list(HEADER.unpack_from(data))
    assert h[0] == b'PBF1' and h[11] == len(data), 'invalid PBF1 header'
    count, index_at, bitmap_at = h[7], h[9], h[10]
    assert bitmap_at == index_at + count * INDEX.size
    entries = [INDEX.unpack_from(data, index_at + n * INDEX.size) for n in range(count)]
    assert all(entries[n][0] < entries[n + 1][0] for n in range(count - 1))
    selected = [e for e in entries if e[0] in wanted or e[0] == REPLACEMENT]
    assert any(e[0] == REPLACEMENT for e in selected)
    kern = data[HEADER.size + h[5] * 4:index_at]
    anchors = b''.join(struct.pack('<I', e[0]) for e in selected[::64])
    records = bytearray()
    index = bytearray()
    for cp, offset, size, advance, row, col in selected:
        assert size <= h[4] and bitmap_at + offset + size <= len(data)
        index += INDEX.pack(cp, len(records), size, advance, row, col)
        records += data[bitmap_at + offset:bitmap_at + offset + size]
    # Pixel decoders may read a few bytes ahead of their packed alpha data.
    records += b'\xff' * 16
    bounds = data[-6:] if data[-6:-2] == b'INK1' else b''
    h[5] = len(anchors) // 4
    h[6] = next(i for i, e in enumerate(selected) if e[0] == REPLACEMENT)
    h[7] = len(selected)
    h[9] = HEADER.size + len(anchors) + len(kern)
    h[10] = h[9] + len(index)
    h[11] = h[10] + len(records) + len(bounds)
    result = HEADER.pack(*h) + anchors + kern + index + records + bounds
    assert len(result) == h[11]
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('release', type=Path)
    p.add_argument('source', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    expected = Path(str(a.release) + '.sha256').read_text().split()[0]
    assert hashlib.sha256(a.release.read_bytes()).hexdigest() == expected
    wanted = set(range(32, 0x250)) | set(range(0x2000, 0x2070))
    for name in ('english.lang', 'chinese-simp.lang'):
        wanted.update(map(ord, (a.source / 'apps-ipod/lang' / name).read_text()))
    # Device-specific screens contain bilingual labels outside upstream .lang.
    wanted.update(map(ord, (a.source / 'apps-ipod/screens/sony_features.c').read_text()))
    a.output.mkdir(parents=True, exist_ok=True)
    total = 0
    with zipfile.ZipFile(a.release) as z:
        for name in z.namelist():
            if not name.startswith('.rockbox/fonts/') or name.endswith('/'):
                continue
            base = Path(name).name
            if base.endswith('.pbf'):
                out = subset(z.read(name), wanted)
            elif base.endswith('.txt') or base in ('24x24-icons.fnt', '24-spun-badges.fnt'):
                out = z.read(name)
            else:
                continue
            (a.output / base).write_bytes(out)
            total += len(out)
    print(f'Test fonts: {total} bytes; {len(wanted)} requested codepoints')

if __name__ == '__main__':
    main()
