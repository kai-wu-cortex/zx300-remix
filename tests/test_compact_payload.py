"""Offline RAM-font mapping and integrity tests, without firmware or USB."""
import io
from pathlib import Path
import sys
import tarfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import compact_payload as cp


def original(extra=None):
    raw = io.BytesIO()
    with tarfile.open(mode='w:gz', fileobj=raw) as t:
        for path in ('root', 'root/.rockbox'):
            info = tarfile.TarInfo(path)
            info.type, info.mode = tarfile.DIRTYPE, 0o755
            t.addfile(info)
        content = tarfile.TarInfo('rockbox.sony')
        content.mode, content.size = 0o755, 3
        t.addfile(content, io.BytesIO(b'app'))
        for name, dest in [(cp.FONT_DIR, '/' + cp.STORE[:-1]), *cp.OTHER_LINKS.items()]:
            link = tarfile.TarInfo(name)
            link.type, link.linkname = tarfile.SYMTYPE, dest
            t.addfile(link)
        if extra:
            t.addfile(extra)
    return raw.getvalue()


class Compact(unittest.TestCase):
    def setUp(self):
        self.src = original()
        self.files = {cp.STORE + name: cp.pp.metadata(data, 0o644)
                      for name, data in [('25-helvetica-bold.pbf', b'font'),
                                         ('26-noto-sans-medium.pbf', b'font'),
                                         ('28-noto-serif.pbf', b'other'),
                                         ('LICENSE-Noto.txt', b'license'),
                                         ('NOTICE.txt', b'license')]}
        self.mapping = cp.font_map(self.files)
        self.compact = self.files.copy()
        del self.compact[cp.STORE + '25-helvetica-bold.pbf']

    def test_no_loss_of_font_names_notices_or_unrelated_links(self):
        new = cp.rewrite(self.src, self.mapping)
        self.assertEqual(cp.rewrite(self.src, self.mapping), new)
        inv = cp.tar_inventory(new)
        for name, dest in cp.OTHER_LINKS.items():
            self.assertEqual(inv[name][2], dest)
        self.assertEqual(inv['rockbox.sony'][1], 0o755)
        self.assertEqual(inv['rockbox.sony'][3], cp.pp.archive.sha(b'app'))
        for name in ('25-helvetica-bold.pbf', '26-noto-sans-medium.pbf'):
            self.assertEqual(inv[cp.FONT_DIR + '/' + name][2],
                             '/' + cp.STORE + '26-noto-sans-medium.pbf')
        for name in ('28-noto-serif.pbf', 'LICENSE-Noto.txt', 'NOTICE.txt'):
            self.assertEqual(inv[cp.FONT_DIR + '/' + name][2], '/' + cp.STORE + name)
        cp.check_links(self.src, new, self.files, self.compact)

    def test_wrong_link_target_or_missing_face_is_rejected(self):
        for wrong in ('28-noto-serif.pbf', 'other.pbf', '../private'):
            mapping = dict(self.mapping, **{'25-helvetica-bold.pbf': wrong})
            with self.assertRaisesRegex(ValueError, 'Invalid runtime font'):
                cp.check_links(self.src, cp.rewrite(self.src, mapping), self.files, self.compact)
        del self.compact[cp.STORE + '26-noto-sans-medium.pbf']
        with self.assertRaisesRegex(ValueError, 'Invalid runtime font'):
            cp.check_links(self.src, cp.rewrite(self.src, self.mapping), self.files, self.compact)

    def test_nested_collision_or_foreign_link_is_rejected(self):
        for name in (cp.FONT_DIR, cp.FONT_DIR + '/other.pbf', 'root/foreign'):
            entry = tarfile.TarInfo(name)
            entry.type, entry.linkname = tarfile.SYMTYPE, '/contents/foreign'
            with self.assertRaises(ValueError):
                cp.rewrite(original(entry), self.mapping)

    def test_no_path_traversal_or_mode_loss(self):
        for name in ('../other.pbf', 'dir/face.pbf', 'bad\\name.pbf'):
            with self.assertRaisesRegex(ValueError, 'Unsafe font'):
                cp.font_map({cp.STORE + name: cp.pp.metadata(b'font', 0o644)})
        self.files[cp.STORE + '25-helvetica-bold.pbf']['mode'] = 0o755
        with self.assertRaisesRegex(ValueError, 'Conflicting font'):
            cp.font_map(self.files)


if __name__ == '__main__':
    unittest.main()
