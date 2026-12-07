"""Check the PBF subset preserves exact glyph records and usable indexes."""
import importlib.util
from pathlib import Path
import struct
import re
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('subset', ROOT / 'tools/subset_astrapod_fonts.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class FontSubsetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'build/downloads/astrapod-beta-0.4.1.zip'
        if not path.exists():
            raise unittest.SkipTest('AstraPod reference release is not downloaded')
        with zipfile.ZipFile(path) as z:
            cls.original = z.read('.rockbox/fonts/18-noto-sans.pbf')

    def entries(self, data):
        h = m.HEADER.unpack_from(data)
        return h, [m.INDEX.unpack_from(data, h[9] + n*m.INDEX.size) for n in range(h[7])]

    def test_exact_glyphs_and_page_anchors(self):
        wanted = set(range(32, 255)) | set(map(ord, '设置音乐播放列表'))
        data = m.subset(self.original, wanted)
        h, entries = self.entries(data)
        old_h, old_entries = self.entries(self.original)
        old = {e[0]: e for e in old_entries}
        self.assertEqual(h[11], len(data))
        self.assertEqual(entries[h[6]][0], 0xfffd)
        self.assertEqual(h[5], (len(entries)+63)//64)
        for n, e in enumerate(entries):
            cp, offset, size, *metrics = e
            oe = old[cp]
            self.assertEqual(metrics, list(oe[3:]))
            self.assertEqual(data[h[10]+offset:h[10]+offset+size],
                             self.original[old_h[10]+oe[1]:old_h[10]+oe[1]+oe[2]])
            if n % 64 == 0:
                self.assertEqual(struct.unpack_from('<I', data, m.HEADER.size+n//64*4)[0], cp)
        self.assertEqual({e[0] for e in entries}, (wanted & old.keys()) | {0xfffd})
        self.assertLess(len(data), len(self.original)//10)
        self.assertEqual(data[-6:-2], b'INK1')

    def test_rejects_truncated_font(self):
        with self.assertRaises(AssertionError):
            m.subset(self.original[:-1], {65})

    def test_full_classic_faces_cover_real_album_metadata(self):
        # These valid library strings rendered replacement diamonds with the
        # menu-only bring-up subsets. Keep full release coverage for r14.
        required = set(map(ord, '涼宮ハルヒの弦奏東京フィルハーモニー交響楽団神仙翻唱康宁'))
        with zipfile.ZipFile(ROOT / 'build/downloads/astrapod-beta-0.4.1.zip') as z:
            for face in ('18-noto-sans', '22-noto-sans-medium', '26-noto-sans-medium'):
                _, entries = self.entries(z.read('.rockbox/fonts/' + face + '.pbf'))
                self.assertFalse(required - {e[0] for e in entries}, face)

    def test_zx300_theme_fonts_include_chinese_menu_characters(self):
        source = ROOT / 'sources/astrapod/apps-ipod/ui/native_theme.c'
        if not source.exists():
            self.skipTest('requires the AstraPod source checkout')
        block = source.read_text().split('#ifdef SONY_NWZX300', 1)[1].split('#endif', 1)[0]
        faces = re.findall(r'strcpy\(theme->font\[UI_FONT_\w+\], "([^"]+)"\)', block)
        self.assertGreaterEqual(len(faces), 6)
        required = set(map(ord, '设置音乐主题文件系统播放返回'))
        sony_screen = ROOT / 'sources/astrapod/apps-ipod/screens/sony_features.c'
        required.update(ord(c) for c in sony_screen.read_text() if '\u4e00' <= c <= '\u9fff')
        for name in set(faces):
            path = ROOT / 'build/astrapod-fonts' / (name + '.pbf')
            self.assertTrue(path.is_file(), name)
            _, entries = self.entries(path.read_bytes())
            self.assertFalse(required - {e[0] for e in entries}, name)

if __name__ == '__main__':
    unittest.main()
