# SPDX-License-Identifier: MIT
"""Offline codec for the contiguous, 4 KiB-padded ZX300 stock UPG v2 format.

Wire format reference: Rockbox upgtools/upg.h and unknown321/nw-installer
a032942e622f0d61b026e21c2379fcb618dcdbea, tools/upgtool/upgtools/upg.c.
The public stock-model KAS is format metadata, not a user pairing secret.

Only the container is handled: entries are not executed, decompressed, mounted,
or sent to a device. Valid encryption/checksums do NOT imply a safe update,
Sony publisher signature, or compatible installed firmware. This codec cannot
approve release or flashing. No Walkman One key, model override or force mode.
An entry's original unpadded length is not stored; unpack returns padded bytes.
Requires cryptography (build-time only; tested with 50.0.2).
"""
import hashlib
import hmac
import struct

MAX_SIZE = 256 * 1024 * 1024
HARD_MAX_SIZE = 512 * 1024 * 1024  # Build-time opt-in for complete application payloads.
MAX_ENTRIES = 64
_IV = b'6063ce1efa1d543a'
_KAS = bytes.fromhex('3ab5bbcb999463c50aaa957496b066c6b76a25f4505bf5b42c0bc4815cbe3db6')


def _crypt(data, key, *, cbc=False, decrypt=False):
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ModuleNotFoundError as error:
        if error.name != 'cryptography':
            raise
        from sony_cng import crypt
        return crypt(data, key, cbc=cbc, decrypt=decrypt)
    cipher = Cipher(algorithms.AES(key), modes.CBC(_IV) if cbc else modes.ECB())
    ctx = cipher.decryptor() if decrypt else cipher.encryptor()
    return ctx.update(data) + ctx.finalize()


def _keysig():
    raw = _crypt(_KAS, b'9cc4419c8bef488c', cbc=True, decrypt=True)
    return raw[:16], raw[16:]


def _limit(max_size):
    if type(max_size) is not int or not 80 <= max_size <= HARD_MAX_SIZE:
        raise ValueError('Invalid UPG size limit')


def unpack(data, *, max_size=MAX_SIZE):
    """Strictly validate the entire container before decrypting any payload."""
    _limit(max_size)
    if not isinstance(data, bytes) or not 80 <= len(data) <= max_size or len(data) % 16:
        raise ValueError('Invalid UPG size or input type')
    if not hmac.compare_digest(hashlib.md5(data[16:]).digest(), data[:16]):
        raise ValueError('UPG checksum mismatch')
    key, sig = _keysig()
    header = _crypt(data[16:48], key, decrypt=True)
    if not hmac.compare_digest(header[:16], sig):
        raise ValueError('Not a stock ZX300 UPG signature')
    count = struct.unpack_from('<I', header, 16)[0]
    if not 2 <= count <= MAX_ENTRIES:
        raise ValueError('Invalid UPG entry count')
    if header[20:] != bytes(12):
        raise ValueError('Nonzero UPG header reserved fields')
    end = 48 + count * 16
    if end > len(data):
        raise ValueError('Truncated UPG table')
    table = _crypt(data[48:end], key, decrypt=True)
    records = []
    for pos in range(0, len(table), 16):
        offset, size, reserved1, reserved2 = struct.unpack_from('<4I', table, pos)
        if reserved1 or reserved2:
            raise ValueError('Nonzero UPG entry reserved fields')
        if offset != end or size % 4096 or offset + size > len(data):
            raise ValueError('Invalid UPG entry bounds, order or alignment')
        records.append((offset, size))
        end = offset + size
    if end != len(data):
        raise ValueError('Unindexed trailing UPG data')
    return [_crypt(data[o:o+s], key, cbc=True, decrypt=True) for o, s in records]


def pack(entries, *, max_size=MAX_SIZE):
    """Build bytes in memory; this never writes an update file or admits it.

    Both the update script entry and MD5 entry must be supplied by the caller.
    Their semantics are intentionally not inferred from a valid container.
    """
    _limit(max_size)
    if not isinstance(entries, (list, tuple)) or not 2 <= len(entries) <= MAX_ENTRIES:
        raise ValueError('UPG requires 2..64 entries')
    if any(not isinstance(b, bytes) for b in entries):
        raise ValueError('UPG entries must be bytes')
    sizes = [(len(b) + 4095) & ~4095 for b in entries]
    offset = 48 + 16 * len(entries)
    if offset + sum(sizes) > max_size:
        raise ValueError('UPG size limit exceeded')
    key, sig = _keysig()
    header = sig + struct.pack('<4I', len(entries), 0, 0, 0)
    table = bytearray()
    for size in sizes:
        table.extend(struct.pack('<4I', offset, size, 0, 0))
        offset += size
    encrypted = bytearray(_crypt(header + table, key))
    for payload, size in zip(entries, sizes):
        encrypted.extend(_crypt(payload.ljust(size, b'\0'), key, cbc=True))
    return hashlib.md5(encrypted).digest() + encrypted


def main():
    import argparse
    import json
    from pathlib import Path
    import stat
    import sys
    parser = argparse.ArgumentParser(description='Read-only stock ZX300 UPG container inspection; never authorizes flashing.')
    parser.add_argument('input', type=Path)
    args = parser.parse_args()
    try:
        info = args.input.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SIZE:
            raise ValueError('Expected a regular UPG file within the size limit')
        with args.input.open('rb') as stream:
            data = stream.read(MAX_SIZE + 1)
        entries = unpack(data)
        identical = pack(entries) == data
        if not identical:
            raise ValueError('Repacking changed the UPG bytes')
        report = {'schema': 1, 'container_family': 'stock-zx300-v2',
                  'input_bytes': len(data), 'input_sha256': hashlib.sha256(data).hexdigest(),
                  'repacked_byte_for_byte_identical': identical,
                  'format_only': True, 'flash_ready': False,
                  'device_tested': False, 'payload_semantics_validated': False,
                  'entries': [{'index': i, 'padded_bytes': len(b),
                               'sha256': hashlib.sha256(b).hexdigest()}
                              for i, b in enumerate(entries)]}
        print(json.dumps(report, indent=2))
        return 0
    except (ValueError, OSError, ImportError) as exc:
        print('UPG inspection failed: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
