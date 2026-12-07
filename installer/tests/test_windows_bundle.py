from pathlib import Path
import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'installer'))
import bundled_entry
spec = importlib.util.spec_from_file_location('package_windows', ROOT / 'scripts/package_windows.py')
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


class PortableBundle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def manifest(self, names):
        (self.root / 'runtime-manifest.json').write_text(json.dumps({'schema': 1, 'files': names}))

    def test_corrupt_and_missing_runtime_stop_before_launch(self):
        p = self.root / 'python.exe'
        p.write_bytes(b'fixture')
        self.manifest({'python.exe': hashlib.sha256(p.read_bytes()).hexdigest()})
        bundled_entry.verify(self.root)
        p.write_bytes(b'changed')
        with self.assertRaises(ValueError): bundled_entry.verify(self.root)
        p.unlink()
        with self.assertRaises(ValueError): bundled_entry.verify(self.root)

    def test_manifest_paths_cannot_escape_package(self):
        for name in ('../python.exe', '/python.exe', 'C:/python.exe', 'a\\b', 'a//b'):
            self.manifest({name: '0' * 64})
            with self.assertRaises(ValueError): bundled_entry.verify(self.root)

    def test_archive_traversal_and_links_rejected(self):
        for name, mode in [('../escape', 0o100644), ('python.exe', 0o120777)]:
            path = self.root / 'archive.zip'
            with zipfile.ZipFile(path, 'w') as z:
                m = zipfile.ZipInfo(name); m.external_attr = mode << 16
                z.writestr(m, b'fixture')
            with self.assertRaises(ValueError): package.extract_runtime(path, self.root / 'runtime')

    def test_adb_subset_excludes_other_sdk_tools(self):
        path = self.root / 'archive.zip'
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('platform-tools/adb.exe', b'adb')
            z.writestr('platform-tools/fastboot.exe', b'fastboot')
        dest = self.root / 'runtime'
        package.extract_runtime(path, dest, {'platform-tools/adb.exe': 'adb.exe'})
        self.assertEqual([p.name for p in dest.iterdir()], ['adb.exe'])


if __name__ == '__main__': unittest.main()
