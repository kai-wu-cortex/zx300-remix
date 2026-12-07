import gzip
import importlib.util
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location("unpack_boot", Path(__file__).resolve().parents[1] / "tools/unpack_boot.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def image(mtk=False):
    payload = gzip.compress(b"070701" + b"0" * 104)
    if mtk:
        header = bytearray(512)
        header[:4] = b"\x88\x16\x88\x58"
        struct.pack_into("<I", header, 4, len(payload))
        payload = bytes(header) + payload
    header = bytearray(2048)
    header[:8] = b"ANDROID!"
    struct.pack_into("<8I", header, 8, 4, 0x10008000, len(payload), 0x11000000, 0, 0, 0, 2048)
    return bytes(header) + b"KERN" + bytes(2044) + payload


class BootTests(unittest.TestCase):
    def test_standard_and_mtk(self):
        for mtk in (False, True):
            meta, kernel, cpio = module.parse_boot(image(mtk))
            self.assertEqual(kernel, b"KERN")
            self.assertEqual(cpio[:6], b"070701")
            self.assertEqual(meta["gzip_offset_in_ramdisk"], 512 if mtk else 0)

    def test_truncated(self):
        with self.assertRaises(ValueError):
            module.parse_boot(image()[:-1])

    def test_bad_mtk_length(self):
        data = bytearray(image(True))
        struct.pack_into("<I", data, 4100, 1)
        with self.assertRaises(ValueError):
            module.parse_boot(data)

    def test_invalid_page(self):
        data = bytearray(image())
        struct.pack_into("<I", data, 36, 2049)
        with self.assertRaises(ValueError):
            module.parse_boot(data)


if __name__ == "__main__":
    unittest.main()
