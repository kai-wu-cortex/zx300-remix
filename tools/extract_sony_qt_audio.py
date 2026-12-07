#!/usr/bin/env python3
"""Read ARM32 Qt5 metaobjects from a supplied Sony application; never execute it."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

CLASSES = ('LibraryTopViewModel', 'DACViewModel', 'BtReceiverViewModel',
           'BtReceiverRegisteredManagementViewModel', 'BtConnectViewModel',
           'AudioConnectSettingViewModel', 'OutputSettingViewModel',
           'BluetoothViewModelList', 'BluetoothViewData', 'UsbHostDevice',
           'OutputDevice', 'FunctionMgr', 'AudioSourceMgr', 'SettingTopViewModel')
BUILTINS = {0: 'unknown', 1: 'bool', 2: 'int', 3: 'uint', 4: 'qlonglong',
            5: 'qulonglong', 6: 'double', 10: 'QString', 12: 'QByteArray',
            39: 'QObject*', 41: 'QVariant', 43: 'void'}

def extract_class(data, name):
    raw = name.encode()
    prefix = struct.pack('<iII', -1, len(raw), 0)
    search = 0
    while True:
        table = data.find(prefix, search)
        if table < 0:
            return None
        search = table + 4
        if table + 16 > len(data):
            continue
        start = table + struct.unpack_from('<i', data, table + 12)[0]
        if data[start:start + len(raw) + 1] != raw + b'\0':
            continue
        if start <= table or (start - table) % 16:
            continue
        strings = []
        for p in range(table, start, 16):
            ref, length, alloc, offset = struct.unpack_from('<iIIi', data, p)
            pos = p + offset
            if ref != -1 or alloc or length > 65536 or pos < start or pos + length >= len(data):
                break
            if data[pos + length] != 0:
                break
            strings.append(data[pos:pos + length].decode('utf-8'))
        else:
            # Metadata immediately precedes the string table (plus alignment).
            for meta in range(table - 56, max(0, table - 32768), -4):
                h = struct.unpack_from('<14I', data, meta)
                rev, class_idx, ci_n, ci_at, n, at, pn, pa = h[:8]
                if rev not in (6, 7) or class_idx or ci_n or n > 512 or pn > 512 or at != 14:
                    continue
                try:
                    def words(offset, count):
                        p = meta + offset * 4
                        if p < meta or p + count * 4 > table:
                            raise ValueError('metadata bounds')
                        return struct.unpack_from('<' + 'I' * count, data, p)
                    def typename(t):
                        return strings[t & 0x7fffffff] if t & 0x80000000 else BUILTINS.get(t, 'QtType:%d' % t)
                    methods = []
                    for i in range(n):
                        ni, argc, params, tag, flags = words(at + i * 5, 5)
                        if argc > 16 or flags > 0xff or tag >= len(strings):
                            raise ValueError('invalid method')
                        pp = words(params, 1 + argc * 2)
                        methods.append({'name': strings[ni], 'return_type': typename(pp[0]),
                            'arguments': [{'type': typename(pp[1+j]), 'name': strings[pp[1+argc+j]]} for j in range(argc)],
                            'kind': {0: 'method', 4: 'signal', 8: 'slot'}.get(flags & 12, 'constructor'),
                            'flags': flags})
                    props = []
                    for i in range(pn):
                        ni, typ, flags = words(pa + i * 3, 3)
                        props.append({'name': strings[ni], 'type': typename(typ), 'flags': flags})
                    return {'class': name, 'metadata_offset': hex(meta), 'strings_offset': hex(table),
                            'methods': methods, 'properties': props}
                except (ValueError, IndexError, struct.error):
                    continue
            raise ValueError('valid string table without supported metadata: ' + name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('binary', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    data = args.binary.read_bytes()
    if data[:6] != b'\x7fELF\x01\x01' or struct.unpack_from('<H', data, 18)[0] != 40:
        p.error('expected a little-endian ARM32 ELF')
    result = {'sha256': hashlib.sha256(data).hexdigest(), 'source': args.binary.name,
        'note': 'Qt signatures verified from metadata; method semantics and runtime object availability still require validation.',
        'classes': [], 'absent': []}
    for short in CLASSES:
        item = extract_class(data, 'dmpapp::' + short)
        if item: result['classes'].append(item)
        else: result['absent'].append(short)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print('%d classes, %d methods, %d properties' % (len(result['classes']),
        sum(len(c['methods']) for c in result['classes']), sum(len(c['properties']) for c in result['classes'])))

if __name__ == '__main__': main()
