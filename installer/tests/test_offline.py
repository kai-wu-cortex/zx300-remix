from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'installer'))
from first_install import archive, offline


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        (self.root / 'offline').mkdir(); (self.root / 'installer').mkdir()
        self.data = b'locked binary'; self.digest = archive.sha(self.data)
        (self.root / 'offline/tool').write_bytes(self.data)
        self.write_index({'tool': self.digest})
        self.root_patch = patch.object(offline, 'ROOT', self.root); self.root_patch.start()
        self.http = patch.object(archive.urllib.request, 'urlopen', side_effect=AssertionError('HTTP forbidden')); self.http.start()
    def tearDown(self):
        self.http.stop(); self.root_patch.stop(); self.tmp.cleanup()
    def write_index(self, files):
        (self.root / 'offline/manifest.json').write_text(json.dumps({'schema': 1, 'files': files}))
    def test_download_reads_bundle_without_cache_or_http(self):
        p = archive.download('https://unused.invalid/tool', self.digest, self.root / 'absent-cache')
        self.assertEqual(p.read_bytes(), self.data)
        self.assertFalse((self.root / 'absent-cache').exists())
    def test_missing_dependency_never_downloads(self):
        with self.assertRaisesRegex(ValueError, 'not bundled'): archive.download('https://unused.invalid', 'f'*64, self.root)
    def test_corrupt_dependency_never_uses_cache_or_http(self):
        (self.root / 'offline/tool').write_bytes(b'corrupt')
        (self.root / self.digest).write_bytes(self.data)
        with self.assertRaisesRegex(ValueError, 'corrupt'): archive.download('https://unused.invalid', self.digest, self.root)
    def test_missing_index_fails_closed(self):
        (self.root / 'offline/manifest.json').unlink()
        with self.assertRaisesRegex(ValueError, 'missing or damaged'): archive.download('https://unused.invalid', self.digest, self.root)
    def test_missing_directory_with_release_marker_fails_closed(self):
        import shutil
        shutil.rmtree(self.root / 'offline'); (self.root / 'installer/offline-required').touch()
        with self.assertRaisesRegex(ValueError, 'missing or damaged'): archive.download('https://unused.invalid', self.digest, self.root)
    def test_path_traversal_rejected(self):
        for name in ('../tool', '/tool', 'C:tool', 'x\\tool', 'x//tool'):
            self.write_index({name: self.digest})
            with self.assertRaisesRegex(ValueError, 'Unsafe'): offline.dependency(self.digest)
    def test_cached_full_must_match_and_old_zip_bytes_are_preserved(self):
        name = 'zx300-remix-full.zip'; (self.root / 'offline/tool').rename(self.root / 'offline' / name)
        self.write_index({name: self.digest})
        d = self.root / 'installer/first_install'; d.mkdir(); (d/'runtime.lock.json').write_text('{}')
        m = {'source_core_sha256': 'a'*64, 'runtime': {}, 'files': {'one': {}}}
        work = self.root / 'work'; work.mkdir(); target = work / ('zx300-remix-full-'+'a'*64+'.zip');target.write_bytes(b'old transaction bytes')
        with patch.object(archive, 'inspect', return_value=m):
            self.assertEqual(offline.prepare_full(work, 'a'*64), target)
            self.assertEqual(target.read_bytes(), b'old transaction bytes')
        with patch.object(archive, 'inspect', side_effect=[m, dict(m, files={})]):
            with self.assertRaisesRegex(ValueError, 'Existing complete'): offline.prepare_full(work, 'a'*64)
        with patch.object(archive, 'inspect', return_value=m):
            with self.assertRaisesRegex(ValueError, 'does not match'): offline.prepare_full(work, 'b'*64)

if __name__ == '__main__': unittest.main()
