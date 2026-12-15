"""Offline 1.0 release admission and equal-width path editing tests."""
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import portable_release_payload as release


def elf(name=b'file.c', ro_flags=0x32, load_flags=4, overlap=False):
    # Minimal ARM ELF32 with distinct read-only, executable and DWARF areas.
    names = b'\0.shstrtab\0.rodata\0.debug_str\0'
    root = b'/'.join((b'C:', b'Users', b'example', b'Documents/Codex/date/folder/work/'))
    ro = root + b'library/' + name + b'\0'
    debug = (root.replace(b'/', b'\\\\')+b'lib\0' +
             b'C:\\Users\\example\\AppData\\Local\\zig\\b\\'+b'f'*32 + b'\0')
    content = bytearray(1024)
    struct.pack_into('<16sHHIIIIIHHHHHH', content, 0, b'\x7fELF\x01\x01\x01',
                     2, 40, 1, 512, 52, 128, 0, 52, 32, 2, 40, 4, 1)
    struct.pack_into('<8I', content, 52, 1, 0, 0, 0, 512, 512, load_flags, 1)
    struct.pack_into('<8I', content, 84, 1, 512, 512, 0, 256 if overlap else 64, 256, 5, 1)
    for i, (label, offset, raw, flags) in enumerate([
            (b'.shstrtab', 304, names, 0), (b'.rodata', 384, ro, ro_flags),
            (b'.debug_str', 640, debug, 0x30)], 1):
        struct.pack_into('<10I', content, 128+40*i, names.index(label), 1, flags,
                         0, offset, len(raw), 0, 0, 1, 0)
        content[offset:offset+len(raw)] = raw
    content[512:576] = b'\x03'*64
    return bytes(content)


class ReleasePayload(unittest.TestCase):
    def test_network_overlay_requires_all_three_reviewed_builds(self):
        self.assertEqual(set(release.NETWORK),
                         {'network/client','network/client-audio','network/cloud-music'})
        with tempfile.TemporaryDirectory() as td:
            for name in release.NETWORK:
                with self.assertRaisesRegex(ValueError, 'Missing regular ARM input'):
                    release.network_input(Path(td), name)
                (Path(td)/Path(name).name).write_bytes(b'old build')
                with self.assertRaisesRegex(ValueError, 'Wrong ARM build'):
                    release.network_input(Path(td), name)

    def scrub(self, raw, count=3):
        with patch.dict(release.BINARIES, {'demo':(count, {'file.c'})}):
            return release.scrub(raw, 'demo')

    def test_offsets_code_and_source_names_retained(self):
        raw = elf()
        result, report, users = self.scrub(raw)
        self.assertEqual(users, {b'example'})
        self.assertEqual(len(result), len(raw))
        self.assertEqual(result[:384], raw[:384])
        self.assertEqual(result[512:576], raw[512:576])
        self.assertEqual(result.index(b'library/file.c\0'), raw.index(b'library/file.c\0'))
        self.assertEqual(result.count(b'\0'), raw.count(b'\0'))
        self.assertEqual(report['paths'], 3)
        self.assertEqual(report['diagnostic_names'], 1)
        for marker in [b'Users', b'AppData', b'example', b'folder', b'f'*32]:
            self.assertNotIn(marker, result)
        self.assertEqual(result, self.scrub(raw)[0])

    def test_refuse_code_or_unexpected_sections(self):
        for raw in (elf(ro_flags=0x37), elf(load_flags=5), elf(overlap=True),
                    elf(name=b'other.c'), elf()[:200]):
            with self.subTest(length=len(raw)), self.assertRaises(ValueError):
                self.scrub(raw)
        with self.assertRaises(ValueError):
            self.scrub(elf(), 2)

    def test_nested_zip_scan(self):
        for denied, target in [(b'bad', b'bad'), (b'bad', b'bad'.decode().encode('utf-16le'))]:
            out = io.BytesIO()
            with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
                z.writestr('file', target)
            with self.assertRaisesRegex(ValueError, 'Non-public'):
                release.inspect_bytes('sample', out.getvalue(),
                                      [denied, denied.decode().encode('utf-16le')], [0]*4)

    def test_runtime_exception_requires_matching_digest(self):
        blob = b' '.join((b'-----BEGIN', b'PRIVATE', b'KEY-----\n')) + b'X'*33
        with self.assertRaisesRegex(ValueError, 'key data'):
            release.inspect_bytes(release.TLS, blob, [], [0]*4)

    def test_unknown_input_or_existing_output_refused(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)/'source.zip'
            dest = Path(td)/'new'
            src.write_bytes(b'unknown')
            with self.assertRaisesRegex(ValueError, 'input ZIP'):
                release.build(src, dest)
            self.assertFalse(dest.exists())
            dest.mkdir()
            with self.assertRaises(FileExistsError):
                release.build(src, dest)


if __name__ == '__main__':
    unittest.main()
