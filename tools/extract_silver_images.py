#!/usr/bin/env python3
"""Export original nano SilverDB bitmaps for local UI research (requires Pillow).

Format reference: https://github.com/spotlightishere/silverutil
Resource IDs are retained; filenames do not imply verified UI semantics.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import struct

from PIL import Image, ImageDraw


def records(data):
    version, header, sections = struct.unpack_from('<3I', data)
    if version != 3 or not 12 + sections * 16 <= header <= len(data):
        raise ValueError('invalid SilverDB header')
    for i in range(sections):
        magic, count, sequential, table = struct.unpack_from('<4s3I', data, 12 + i * 16)
        if table < 12 + sections * 16 or table + count * 12 > header:
            raise ValueError('resource table outside header')
        for j in range(count):
            ident, offset, size = struct.unpack_from('<3I', data, table + j * 12)
            start = header + offset
            if start + size > len(data):
                raise ValueError('resource outside database')
            yield magic[::-1].decode('ascii'), ident, data[start:start + size]


def bitmap(raw):
    kind, external, stride, depth, pad1, pad2, height, width = struct.unpack_from('<4H4I', raw)
    marker, = struct.unpack_from('<I', raw, 24)
    pos = 28 if marker < 0x0dad0000 and marker != 0 else 32
    size, = struct.unpack_from('<I', raw, pos - 4)
    pixels = raw[pos:]
    if size != len(pixels) or not 0 < width * height <= 16_000_000:
        raise ValueError('invalid bitmap size')
    if kind in (2, 4, 8):
        # Grayscale headers specify byte stride, including right-side padding.
        storage_width = stride * (8 // kind)
        if len(pixels) != stride * height or width > storage_width:
            raise ValueError('invalid grayscale stride')
        mask = (1 << kind) - 1
        expanded = bytes(((v >> shift) & mask) * 255 // mask
                         for v in pixels for shift in range(8 - kind, -1, -kind))
        return kind, Image.frombytes('L', (storage_width, height), expanded).crop((0, 0, width, height))
    if kind in (0x64, 0x65):
        count, = struct.unpack_from('<I', pixels)
        end = 4 + count * 4
        if end > len(pixels):
            raise ValueError('truncated palette')
        palette = [bytes((r, g, b, a)) for b, g, r, a in struct.iter_unpack('4B', pixels[4:end])]
        indexes = pixels[end:]
        step = 1 if kind == 0x64 else 2
        if len(indexes) != width * height * step:
            raise ValueError('invalid palette index length')
        values = indexes if step == 1 else (v[0] for v in struct.iter_unpack('<H', indexes))
        rgba = b''.join(palette[v] for v in values)
        return kind, Image.frombytes('RGBA', (width, height), rgba)
    if kind == 0x1888:
        if len(pixels) != width * height * 4:
            raise ValueError('invalid ARGB8888 length')
        return kind, Image.frombytes('RGBA', (width, height), pixels, 'raw', 'BGRA')
    if kind in (0x565, 0x1444):
        row_bytes = stride or width * 2
        if row_bytes < width * 2 or row_bytes % 2 or len(pixels) != row_bytes * height:
            raise ValueError('invalid 16-bit length')
        # Nano 7 includes 57px RGB565 images padded to 116 bytes per row.
        # Padding must not become a pixel or shift the next row.
        pixels = b''.join(pixels[y * row_bytes:y * row_bytes + width * 2]
                          for y in range(height))
        values = [v[0] for v in struct.iter_unpack('<H', pixels)]
        if kind == 0x565:
            rgb = bytes(c for v in values for c in
                        (((v >> 11) & 31) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31))
            return kind, Image.frombytes('RGB', (width, height), rgb)
        rgba = bytes(c for v in values for c in
                     (((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17, ((v >> 12) & 15) * 17))
        return kind, Image.frombytes('RGBA', (width, height), rgba)
    raise ValueError(f'unsupported bitmap type {kind:#x}')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('database', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--reference', type=Path, help='Optional AstraPod stock PNG directory for exact RGBA cross references')
    args = ap.parse_args()
    data = args.database.read_bytes()
    args.output.mkdir(parents=True, exist_ok=True)
    entries = []
    sheets = []
    for section, ident, raw in records(data):
        entry = {'section': section, 'id': f'{ident:08x}', 'raw_sha256': hashlib.sha256(raw).hexdigest()}
        if section not in ('BMap', 'StBM') or not raw:
            entry['status'] = 'not a bitmap or empty'
        else:
            try:
                kind, img = bitmap(raw)
                name = f'{section}-{ident:08x}.png'
                img.save(args.output / name)
                entry.update(file=name, format=f'{kind:04x}', width=img.width, height=img.height, status='decoded')
                thumb = img.convert('RGBA')
                thumb.thumbnail((112, 84))
                sheets.append((entry['id'], thumb, img.size))
            except (ValueError, IndexError, struct.error) as exc:
                entry['status'] = str(exc)
        entries.append(entry)
    # Paginated contact sheets keep the original image ID next to each preview.
    for page in range((len(sheets) + 79) // 80):
        sheet = Image.new('RGB', (8 * 128, 10 * 112), '#dadada')
        draw = ImageDraw.Draw(sheet)
        for i, (ident, thumb, size) in enumerate(sheets[page * 80:(page + 1) * 80]):
            x, y = i % 8 * 128, i // 8 * 112
            sheet.paste(thumb, (x + (128 - thumb.width) // 2, y), thumb)
            draw.text((x + 3, y + 86), ident, fill='black')
            draw.text((x + 3, y + 98), f'{size[0]}x{size[1]}', fill='black')
        sheet.save(args.output / f'contact-{page + 1:02d}.png')
    manifest = {'source': str(args.database), 'source_sha256': hashlib.sha256(data).hexdigest(),
                'format_reference': 'https://github.com/spotlightishere/silverutil',
                'counts': dict(Counter(e['status'] for e in entries)), 'entries': entries}
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    if args.reference:
        def pixel_key(path):
            img = Image.open(path).convert('RGBA')
            return img.size, hashlib.sha256(img.tobytes()).hexdigest()
        reference = defaultdict(list)
        for path in sorted(args.reference.glob('*.png')):
            reference[pixel_key(path)].append(path.name)
        matches = []
        for entry in entries:
            if entry['status'] != 'decoded':
                continue
            names = reference.get(pixel_key(args.output / entry['file']), [])
            if names:
                matches.append({'nano5': entry['file'], 'astrapod_exact_rgba_matches': names})
        cross_reference = {'comparison': 'Dimensions and every decoded RGBA byte must match. Names inherited from AstraPod are cross references, not recovered Nano5 symbol names.',
                           'matched_nano5_images': len(matches), 'total_nano5_images': len(sheets), 'matches': matches}
        (args.output / 'astrapod-cross-reference.json').write_text(json.dumps(cross_reference, indent=2) + '\n')
    print(json.dumps(manifest['counts']))


if __name__ == '__main__':
    main()
