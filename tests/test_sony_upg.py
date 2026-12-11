"""Exercise UPG corruption checks using independently constructed wire records."""
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import unittest

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import sony_upg


def crypt(data, key, mode, decrypt=False):
    cipher = Cipher(algorithms.AES(key), mode)
    ctx = cipher.decryptor() if decrypt else cipher.encryptor()
    return ctx.update(data) + ctx.finalize()


def fixture(*, signature=None, count=2, records=None, reserved=bytes(12), trailing=b''):
    # Literal on-wire layout: 16 MD5 + 32 header + 2*16 table = 80.
    # No production pack/unpack helpers are used to construct malformed inputs.
    iv = b'6063ce1efa1d543a'
    kas = bytes.fromhex('3ab5bbcb999463c50aaa957496b066c6b76a25f4505bf5b42c0bc4815cbe3db6')
    keysig = crypt(kas, b'9cc4419c8bef488c', modes.CBC(iv), True)
    header = (signature or keysig[16:]) + struct.pack('<I', count) + reserved
    records = records if records is not None else [(80, 4096, 0, 0), (4176, 4096, 0, 0)]
    table = b''.join(struct.pack('<4I', *r) for r in records)
    first = b'#!/bin/sh\nexit 1\n'.ljust(4096, b'\0')
    second = bytes(4096)
    encrypted = crypt(header + table, keysig[:16], modes.ECB())
    encrypted += crypt(first, keysig[:16], modes.CBC(iv))
    encrypted += crypt(second, keysig[:16], modes.CBC(iv)) + trailing
    return hashlib.md5(encrypted).digest() + encrypted


class UpgTests(unittest.TestCase):
    def test_reads_valid_stock_wire_layout(self):
        self.assertEqual(sony_upg.unpack(fixture()),
                         [b'#!/bin/sh\nexit 1\n'.ljust(4096, b'\0'), bytes(4096)])

    def test_writer_matches_independent_wire_layout(self):
        self.assertEqual(sony_upg.pack([b'#!/bin/sh\nexit 1\n', bytes(4096)]), fixture())

    def test_empty_md5_entry_is_present_without_inventing_bytes(self):
        # Rockbox's v2 writer rounds zero length to zero; entry count still two.
        raw = sony_upg.pack([b'#!/bin/sh\nexit 1\n', b''])
        self.assertEqual(len(raw), 4176)
        self.assertEqual(sony_upg.unpack(raw)[1], b'')

    def test_payload_bit_flip_rejected(self):
        raw = bytearray(fixture()); raw[90] ^= 1
        with self.assertRaisesRegex(ValueError, 'checksum'):
            sony_upg.unpack(bytes(raw))

    def test_wrong_model_signature_even_with_valid_checksum_rejected(self):
        with self.assertRaisesRegex(ValueError, 'signature'):
            sony_upg.unpack(fixture(signature=b'x' * 16))

    def test_header_and_entry_reserved_fields_rejected(self):
        for raw in [fixture(reserved=b'\1' + bytes(11)),
                    fixture(records=[(80, 4096, 1, 0), (4176, 4096, 0, 0)])]:
            with self.subTest(), self.assertRaisesRegex(ValueError, 'reserved'):
                sony_upg.unpack(raw)

    def test_overlaps_gaps_out_of_range_and_unaligned_entries_rejected(self):
        for records in [
            [(64, 4096, 0, 0), (4176, 4096, 0, 0)],
            [(80, 4096, 0, 0), (80, 4096, 0, 0)],
            [(80, 4096, 0, 0), (4192, 4096, 0, 0)],
            [(80, 4096, 0, 0), (4176, 8192, 0, 0)],
            [(80, 4095, 0, 0), (4175, 4096, 0, 0)],
        ]:
            with self.subTest(records=records), self.assertRaises(ValueError):
                sony_upg.unpack(fixture(records=records))

    def test_invalid_count_and_truncation_rejected(self):
        for raw in [b'', fixture()[:47], fixture(count=0), fixture(count=1),
                    fixture(count=65), fixture()[:-1]]:
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                sony_upg.unpack(raw)

    def test_unindexed_trailing_data_rejected_even_with_valid_checksum(self):
        with self.assertRaisesRegex(ValueError, 'trailing'):
            sony_upg.unpack(fixture(trailing=bytes(16)))

    def test_invalid_writer_inputs_rejected(self):
        for entries in [[], [b'x'], [b'x'] * 65, [b'x', 'text']]:
            with self.subTest(), self.assertRaises(ValueError):
                sony_upg.pack(entries)

    def test_resource_limits_apply_before_crypto(self):
        with self.assertRaisesRegex(ValueError, 'size'):
            sony_upg.unpack(fixture(), max_size=8000)
        with self.assertRaisesRegex(ValueError, 'size'):
            sony_upg.pack([b'x', b'y'], max_size=8000)

    def test_larger_limit_is_explicit_and_still_bounded(self):
        self.assertEqual(sony_upg.MAX_SIZE, 256 * 1024 * 1024)
        self.assertEqual(sony_upg.pack([b'x', b'y'], max_size=512 * 1024 * 1024),
                         sony_upg.pack([b'x', b'y']))
        for limit in (512 * 1024 * 1024 + 1, True, -1):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                sony_upg.pack([b'x', b'y'], max_size=limit)

    def test_cli_reports_format_only_and_does_not_modify_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'sample.upg'
            data = fixture(); path.write_bytes(data)
            proc = subprocess.run([sys.executable, sony_upg.__file__, str(path)],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(proc.stdout.strip(), 'Expected JSON inspection report')
            report = json.loads(proc.stdout)
            self.assertTrue(report['repacked_byte_for_byte_identical'])
            self.assertFalse(report['flash_ready'])
            self.assertEqual(report['input_sha256'], hashlib.sha256(data).hexdigest())
            self.assertEqual(len(report['entries']), 2)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_cli_rejects_corruption_with_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bad.upg'; path.write_bytes(b'not a firmware file')
            proc = subprocess.run([sys.executable, sony_upg.__file__, str(path)],
                                  capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(proc.stdout.strip())


if __name__ == '__main__':
    unittest.main()
