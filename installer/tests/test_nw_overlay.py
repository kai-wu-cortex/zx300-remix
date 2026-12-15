"""Run isolated application-layer tests. No drive discovery or hardware."""
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'installer'), str(ROOT / 'tools')]
from nw_remix import payload as pkg, stage, upstream, wampy


def fixture(work, model=None):
    base = work / 'base'
    base.mkdir(parents=True)
    for n, s in [('model', model or pkg.contract.MODEL), ('version', '2.02'), ('status', 'fresh-prepared')]:
        (base/n).write_bytes((s + '\n').encode())
    ref = {}
    for k in [*pkg.BASE, *pkg.RADIO]:
        path = base / k
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'name: test\ncommand: HgrmMediaPlayerApp\n' if k == pkg.CONFIG else ('fake/' + k).encode())
        ref[k] = stage.reference_digest(path, k)
    return ref


def small_bundle(work):
    files = {'contents/.wiliwili-zx300/' + 'test/' * 15 + 'font.pbf': b'font',
             'system/vendor/rockbox-zx300/content': b'music',
             'system/vendor/sony/bin/ZX300NativeUI': b'native',
             pkg.WAMPY: b'new-entry'}
    path = work/'demo.zip'
    with zipfile.ZipFile(path, 'x') as z:
        for name, value in files.items():
            z.writestr('payload/' + name, value)
    return path, {'files': {n: dict(mode=0o644, size=len(v), sha256=pkg.digest(v)) for n, v in files.items()}}


class Basic(unittest.TestCase):
    def test_unknown_stock_image_stops_before_reader(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'fake.img'
            path.write_bytes(b'wrong')
            with mock.patch.object(stage.subprocess, 'check_output') as reader:
                with self.assertRaisesRegex(ValueError, 'Sony 2.02 reference image'):
                    stage.compose_reference(path, path, path, path.parent/'base')
                reader.assert_not_called()

    def test_untrusted_upstream_asset(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'fake.exe'
            path.write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError, 'unknown Wampy release'):
                wampy.read_asset(path)

    @unittest.skipUnless(all(os.getenv(n) for n in ('NW_141', 'NW_146', 'NW_BUNDLE')),
                         'set NW_141, NW_146 and NW_BUNDLE to the two release assets and local full.zip')
    def test_pairings(self):
        bundle = Path(os.environ['NW_BUNDLE'])
        old = wampy.inspect_asset(Path(os.environ['NW_141']), bundle)
        new = wampy.inspect_asset(Path(os.environ['NW_146']), bundle)
        self.assertTrue(old['reference_matches'])
        self.assertFalse(new['reference_matches'])
        self.assertFalse(old['flashable'] or new['flashable'])
        self.assertTrue(new['checks']['init.wampy.rc'])
        self.assertEqual({n for n, ok in new['checks'].items() if not ok},
                         {'wampy', 'libqeglfs.so', 'sony-cloud-entry.sh', 'sony-handoff.sh'})

    def test_only_pinned_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            path, _ = small_bundle(Path(d))
            with self.assertRaisesRegex(ValueError, '应用包校验失败'):
                pkg.review_bundle(path)

    def test_no_unverified_source(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p/'README.md').write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                upstream.check_source(p)

    def test_ustar_corruption_and_unexpected_entries(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            z, m = small_bundle(root)
            _, data = pkg.material(m, {'commit': upstream.COMMIT})
            archive = root/'stage.tar'
            with archive.open('xb') as out:
                pkg.write_stage(z, out, m, data)
            self.assertGreater(pkg.verify_stage(archive, m, data)['long_names'], 0)
            original = archive.read_bytes()
            for i in (0, 621, len(original) - 1, len(original)):
                archive.write_bytes(original[:i] + b'X' + original[i+1:])
                with self.assertRaises(ValueError):
                    pkg.verify_stage(archive, m, data)

    def test_fixture_not_deliverable(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _, m = small_bundle(root)
            source = {'commit': upstream.COMMIT}
            test = pkg.material(m, source, fixture=fixture(root))
            real = pkg.material(m, source)
            self.assertNotEqual(real[0], test[0])
            self.assertEqual(json.loads(test[1]['profile.json'])['profile'], pkg.FIXTURE)
            self.assertEqual(json.loads(real[1]['profile.json'])['profile'], pkg.PRODUCTION)


@unittest.skipUnless(os.getenv('NW_SOURCE'), 'Set NW_SOURCE to the verified external source directory')
class Integration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='remix nw ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.nw = Path(os.environ['NW_SOURCE'])
        self.source = upstream.check_source(self.nw)
        self.ref = fixture(self.root)
        self.z, self.m = small_bundle(self.root)
        self.contents = self.root / 'contents'
        self.contents.mkdir()

    def pack(self, use_real_pins=False):
        self.plan, data = pkg.material(self.m, self.source, fixture=None if use_real_pins else self.ref)
        (self.root / 'plan').write_bytes(self.plan.encode())
        tar = self.contents / 'userdata.tar.gz'
        with tar.open('xb') as out:
            pkg.write_stage(self.z, out, self.m, data)
        pkg.verify_stage(tar, self.m, data)

    def run_stage(self):
        return stage._apply(self.nw, self.root, self.m, self.plan, self.ref, pkg.FIXTURE)

    def test_application_overlay(self):
        self.pack()
        r = self.run_stage()
        self.assertEqual(r['files'], 7)
        self.assertFalse(r['flashable'])
        self.assertFalse(r['boot_verified'])
        self.assertEqual((self.root / 'result/tree' / pkg.WAMPY).read_bytes(), b'new-entry')
        self.assertTrue((self.root / 'result/originals/appcfg').read_bytes().endswith(b'HgrmMediaPlayerApp\n'))

    def test_incompatible_base(self):
        self.pack(use_real_pins=True)
        with self.assertRaisesRegex(ValueError, 'incompatible-base'):
            stage._apply(self.nw, self.root, self.m, self.plan, {**pkg.BASE, **pkg.RADIO}, pkg.PRODUCTION)
        self.assertFalse((self.root/'transaction').exists())

    def test_bad_radio(self):
        self.pack()
        (self.root/'base'/next(iter(pkg.RADIO))).write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'incompatible-radio'):
            self.run_stage()
        self.assertFalse((self.root/'transaction').exists())

    def test_no_wrong_model_or_firmware(self):
        self.pack()
        model = self.root / 'base/model'
        model.write_bytes(b'0x23000006')
        with self.assertRaisesRegex(ValueError, 'wrong-model'):
            self.run_stage()
        self.assertFalse((self.root/'result').exists())

    def test_wrong_firmware(self):
        self.pack()
        (self.root/'base/version').write_bytes(b'1.00')
        with self.assertRaisesRegex(ValueError, 'wrong-firmware'):
            self.run_stage()

    def test_old_transaction_preserved(self):
        self.pack()
        tx = self.root/'transaction'
        tx.mkdir()
        (tx/'state').write_bytes(b'pending')
        with self.assertRaisesRegex(ValueError, 'prior-transaction'):
            self.run_stage()
        self.assertEqual((tx/'state').read_bytes(), b'pending')

    def test_wrong_plan(self):
        self.pack()
        (self.root/'plan').write_bytes(b'not-our-plan')
        with self.assertRaisesRegex(ValueError, 'unmatched-transaction'):
            self.run_stage()

    def test_unverified_after_interruption(self):
        self.pack()
        with mock.patch.object(stage, 'verify_image', side_effect=OSError('interrupted')):
            with self.assertRaisesRegex(OSError, 'interrupted'):
                self.run_stage()
        self.assertFalse((self.root/'result').exists())
        self.assertTrue((self.root/'transaction/originals/wampy').is_file())
        (self.root/'transaction/tree'/pkg.WAMPY).write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError, 'image mismatch'):
            stage.verify_image(self.root, self.m, self.plan, self.ref)

    def test_no_foreign_userdata_dir(self):
        self.pack()
        path = self.contents/'userdata'
        path.mkdir()
        (path/'mine').write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError, 'staging stopped'):
            self.run_stage()
        self.assertEqual((path/'mine').read_bytes(), b'keep')

    @unittest.skipUnless(os.getenv('NW_BUNDLE'), 'Set NW_BUNDLE to the audited local full.zip')
    def test_full_offline(self):
        self.z = Path(os.environ['NW_BUNDLE'])
        self.m = pkg.review_bundle(self.z)
        if os.getenv('NW_141'):
            _, _, assets = wampy.read_asset(Path(os.environ['NW_141']))
            for rel, name in [(pkg.WAMPY, 'wampy'), (pkg.PLUGIN, 'libqeglfs.so')]:
                data = assets[name]
                self.assertEqual(pkg.digest(data), pkg.BASE[rel])
                (self.root / 'base' / rel).write_bytes(data)
                self.ref[rel] = pkg.BASE[rel]
        self.pack()
        report = self.run_stage()
        self.assertEqual(report['files'], 902)
        self.assertEqual(report['profile'], pkg.FIXTURE)
        self.assertEqual(report['original_files'], 2)
        self.assertFalse(report['device_access'])
        print(json.dumps(report))


if __name__ == '__main__':
    unittest.main()
