"""Check pixel ordering, full-range color expansion and malformed DB bounds."""
import importlib.util
from pathlib import Path
import struct
import unittest


class SilverImagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import PIL
        except ImportError:
            raise unittest.SkipTest('Pillow is required for image extraction tests')
        spec = importlib.util.spec_from_file_location('silver_images', Path(__file__).resolve().parents[1] / 'tools/extract_silver_images.py')
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def raw(self, kind, width, height, pixels, stride=0):
        return struct.pack('<4H6I', kind, 1, stride, 0, 0, 0, height, width,
                           0x0dad0141, len(pixels)) + pixels

    def test_rgb565_primaries_and_white(self):
        _, img = self.m.bitmap(self.raw(0x565, 4, 1, struct.pack('<4H', 0xf800, 0x07e0, 0x001f, 0xffff)))
        self.assertEqual(list(img.getdata()), [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)])

    def test_palette_bgra_and_alpha(self):
        pixels = struct.pack('<I', 2) + bytes([0, 0, 255, 128, 255, 0, 0, 255, 1, 0])
        _, img = self.m.bitmap(self.raw(0x64, 2, 1, pixels))
        self.assertEqual(list(img.getdata()), [(0, 0, 255, 255), (255, 0, 0, 128)])

    def test_rgb565_padded_rows(self):
        raw = self.raw(0x565, 1, 2, struct.pack('<4H', 0xf800, 0x1234, 0x07e0, 0xabcd), stride=4)
        _, img = self.m.bitmap(raw)
        self.assertEqual(list(img.getdata()), [(255, 0, 0), (0, 255, 0)])
        with self.assertRaises(ValueError):
            self.m.bitmap(self.raw(0x565, 2, 2, bytes(4), stride=2))

    def test_grayscale_stride_crops_padding(self):
        _, img = self.m.bitmap(self.raw(4, 3, 2, bytes([0x0f, 0x80, 0xf0, 0x80]), stride=2))
        self.assertEqual(img.size, (3, 2))
        self.assertEqual(list(img.getdata()), [0, 255, 136, 255, 0, 136])

    def test_rejects_outside_database_and_truncated_pixels(self):
        data = struct.pack('<3I4s6I', 3, 40, 1, b'paMB', 1, 1, 28, 1, 100, 1)
        with self.assertRaises(ValueError):
            list(self.m.records(data))
        with self.assertRaises(ValueError):
            self.m.bitmap(self.raw(0x1888, 2, 1, bytes(4)))


if __name__ == '__main__':
    unittest.main()
