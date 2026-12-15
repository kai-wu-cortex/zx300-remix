"""Offline portable upgrade tests. All identities and release inputs are synthetic."""
import ast
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'installer'), str(ROOT / 'tools')]
import portable_upgrade as upgrade
from portable_contract import canonical, sha


contract = upgrade.contract
LAUNCHER = 'system/vendor/rockbox-zx300/launcher'
VERIFIER = 'system/vendor/rockbox-zx300/firmware-verify.sh'
EXTRA = 'system/vendor/rockbox-zx300/extra.txt'
IDENT = 'a' * 16
HISTORY = '2' * 64


def fixture(path, version, launcher, extra=False):
    names = set(upgrade.layout.REQUIRED + upgrade.archive.RUNTIME_REQUIRED)
    content = {name: name.encode() for name in names}
    content[LAUNCHER] = launcher
    content[VERIFIER] = (ROOT / 'installer/native/device-verify.sh').read_bytes().replace(b'\r\n', b'\n')
    if extra:
        content[EXTRA] = b'added'
    content[contract.CHECKS] = ''.join(sha(data) + '  /' + name + '\n'
                                      for name, data in sorted(content.items())).encode()
    files = {name: dict(sha256=sha(raw), size=len(raw),
                        mode=0o644 if name == contract.CHECKS else 0o755)
             for name, raw in content.items()}
    manifest = dict(version=version, schema=2, kind='first-install-complete', files=files,
                    runtime=dict(files={n: files[n] for n in upgrade.archive.RUNTIME_REQUIRED}))
    with zipfile.ZipFile(path, 'x') as z:
        z.writestr('manifest.json', canonical(manifest))
        for name, raw in content.items():
            z.writestr('payload/' + name, raw)
    return files


def source(files):
    profile = dict(id='b' * 16, device_sha256='b' * 64, usb_serial_sha256='c' * 64,
                   model_id=contract.MODEL, installed_receipt_sha256='d' * 64,
                   normal=contract.normal('1' * 64), recovery=contract.RECOVERY.copy(),
                   history_schema=2, history_sha256=HISTORY, system_bytes=838860800)
    prior = dict(id=profile['id'], nonce='3' * 64, upg='4' * 64, manifest='5' * 64,
                 checks=files[contract.CHECKS]['sha256'], policy='explicit-skip', backups='6' * 64)
    return dict(profile=profile, prior=prior, files=files, version='0.5.8', verified=True)


class PortableUpgrade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.old = self.root / 'old.zip'
        self.bundle = self.root / 'new.zip'
        self.out = self.root / 'upgrade'
        self.source = source(fixture(self.old, '0.5.8', b'original'))
        self.target = fixture(self.bundle, '0.5.9', b'new launcher', True)
        source_table = patch.dict(upgrade.TRUSTED_SOURCES, {'0.5.8': sha(canonical(self.source['files']))})
        source_table.start()
        self.addCleanup(source_table.stop)
        target = self.pin(self.bundle, '0.5.9', self.target)
        target.start()
        self.addCleanup(target.stop)

    def pin(self, path, version, files):
        return patch.multiple(contract, TARGET=version, BUNDLE=sha(path.read_bytes()), INVENTORY=sha(canonical(files)))

    def build(self, **changes):
        args = dict(previous=self.source, bundle=self.bundle, directory=self.out,
                    ident=IDENT, history_sha256=HISTORY, target='0.5.9')
        return upgrade.build_upgrade(**dict(args, **changes))

    def test_build_verified_native_delta(self):
        old = deepcopy(self.source)
        result = self.build()
        self.assertEqual(self.source, old)
        self.assertEqual(upgrade.native_recovery.verify_built_package(self.out), result)
        raw = (self.out/'manifest.json').read_bytes()
        self.assertEqual(sha(raw), result['manifest_sha256'])
        spec = json.loads(raw)
        self.assertEqual(spec['profile']['release'], {'from': '0.5.8', 'to': '0.5.9', 'prior': old['prior']})
        self.assertEqual(spec['profile']['history_sha256'], HISTORY)
        active = {row['path']: row for row in upgrade.native_recovery.install_files(spec['files'])}
        self.assertEqual(set(active), {EXTRA, LAUNCHER, VERIFIER, contract.CHECKS})
        self.assertEqual(active[LAUNCHER]['before'], sha(b'original'))
        self.assertEqual(active[LAUNCHER]['before_size'], len(b'original'))
        self.assertIsNone(active[EXTRA]['before'])
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual((self.out/'manifest.json').read_bytes(), raw)

    def test_same_version_verifies_both_inputs_without_creating_package(self):
        with self.pin(self.old, '0.5.8', self.source['files']):
            self.assertIsNone(self.build(bundle=self.old, target='0.5.8'))
            with self.assertRaises(ValueError):
                self.build(target='0.5.8')
            with self.assertRaises(ValueError):
                self.build(bundle=self.old, target='0.5.8', history_sha256='9'*64)
        self.assertFalse(self.out.exists())

    def test_standard_64gb_upgrade_binds_same_model_through_native_package(self):
        self.source['profile']['model_id']='0x23000006'
        original=deepcopy(self.source)
        result=self.build()
        self.assertEqual(upgrade.native_recovery.verify_built_package(self.out),result)
        spec=json.loads((self.out/'manifest.json').read_bytes())
        self.assertEqual(spec['profile']['model_id'],'0x23000006')
        self.assertEqual(spec['profile']['normal'],original['profile']['normal'])
        self.assertEqual(spec['profile']['recovery'],original['profile']['recovery'])
        self.assertIn('icx_modelid=0x23000006', (self.out/'update.sh').read_text(encoding='utf-8'))
        self.assertEqual(self.source,original)
        for change in ({'model_id':'0x23000007'},{'recovery':{}},{'system_bytes':0}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                upgrade.verify_previous(dict(self.source,profile=dict(original['profile'],**change)))

    def test_explicit_same_version_repair_roundtrips_and_retains_predecessor(self):
        current = dict(source(self.target), version='0.5.9')
        old = deepcopy(current)
        self.assertIsNone(self.build(previous=current))
        self.assertFalse(self.out.exists())
        result = self.build(previous=current, repair=True)
        self.assertEqual(current, old)
        self.assertEqual(upgrade.native_recovery.verify_built_package(self.out), result)
        raw = (self.out/'manifest.json').read_bytes()
        self.assertEqual(result['manifest_sha256'], sha(raw))
        self.assertEqual(result['superseded_upg_sha256'], old['prior']['upg'])
        spec = json.loads(raw)
        profile = spec['profile']
        self.assertEqual(upgrade.transition(profile), 'repair')
        self.assertEqual(profile['id'], IDENT)
        self.assertEqual(profile['history_sha256'], HISTORY)
        self.assertEqual(profile['release'], {'from': '0.5.9', 'to': '0.5.9', 'prior': old['prior']})
        self.assertEqual({row['path'] for row in spec['files']}, set(self.target))
        self.assertTrue(all(row['before'] == row['after'] for row in spec['files']))
        active = upgrade.native_recovery.install_files(spec['files'])
        self.assertEqual({row['path'] for row in active}, {VERIFIER, contract.CHECKS})
        script = (self.out/'update.sh').read_text(encoding='utf-8')
        self.assertIn('REQUEST=/contents/ZX300-Remix.request.' + IDENT, script)
        self.assertIn('old=/contents/RX' + old['prior']['id'], script)
        self.assertIn('archive=/data/zx300-remix-verified-' + old['prior']['id'], script)
        with self.assertRaises(ValueError):
            self.build(previous=current, repair=True)
        self.assertEqual((self.out/'manifest.json').read_bytes(), raw)

    def test_repair_fails_closed_for_unmatched_version_history_or_identity(self):
        current = dict(source(self.target), version='0.5.9')
        for change in ({'previous': self.source}, {'previous': dict(current, verified=False)},
                       {'previous': dict(current, files=self.source['files'])},
                       {'ident': current['prior']['id']}, {'history_sha256': '9'*64},
                       {'target': '0.5.8'}, {'bundle': self.old},
                       {'repair': 1}, {'repair': 'yes'}, {'repair': None}):
            with self.subTest(change=next(iter(change))), self.assertRaises(ValueError):
                self.build(**dict({'previous': current, 'repair': True}, **change))
            self.assertFalse(self.out.exists())

    def test_untrusted_source_or_missing_proof(self):
        for scope, key, value in (
            ('', 'verified', 1), ('', 'version', '0.5.7'), ('', 'version', '0.6.0'),
            ('profile', 'model_id', '0x23000007'), ('profile', 'device_sha256', ''),
            ('profile', 'release', {}), ('profile', 'history_schema', 1),
            ('profile', 'normal', contract.normal(contract.BOOT)), ('profile', 'recovery', {}),
            ('prior', 'id', IDENT), ('prior', 'checks', '9'*64), ('prior', 'policy', 'skip'),
            ('prior', 'nonce', 'x'*64), ('prior', 'manifest', ''), ('prior', 'backups', None),
        ):
            bad = deepcopy(self.source)
            (bad[scope] if scope else bad)[key] = value
            with self.subTest(scope=scope, key=key), self.assertRaises(ValueError):
                upgrade.verify_previous(bad)
        for name in ('normal', 'recovery'):
            for key in self.source['profile'][name]:
                if key == '/emmc@bootimg':
                    continue
                bad = deepcopy(self.source)
                bad['profile'][name][key] = 'e' * 64
                with self.subTest(interface=key), self.assertRaises(ValueError):
                    upgrade.verify_previous(bad)
        bad = deepcopy(self.source)
        bad['files'][LAUNCHER]['mode'] = 0o644
        with self.assertRaises(ValueError):
            upgrade.verify_previous(bad)
        self.assertFalse(self.out.exists())

    def test_runtime_history_id_and_target_guards(self):
        for change in ({'ident': self.source['prior']['id']}, {'history_sha256': '9'*64},
                       {'target': '0.5.8'}, {'bundle': self.old}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.build(**change)
        with patch.object(contract, 'INVENTORY', '9'*64), self.assertRaises(ValueError):
            self.build()
        with self.pin(self.bundle, '0.5.9', self.target):
            with self.bundle.open('ab') as f:
                f.write(b'changed')
            with self.assertRaises(ValueError):
                self.build()
        self.assertFalse(self.out.exists())

    def test_omission_and_noncanonical_checks_refused_even_in_a_reviewed_inventory(self):
        old = self.source['files']
        new = dict(self.target)
        del new[LAUNCHER]
        with self.assertRaises(ValueError):
            upgrade._changes(old, new)
        old[contract.CHECKS]['sha256'] = 'a' * 64
        self.source['prior']['checks'] = 'a' * 64
        with patch.dict(upgrade.TRUSTED_SOURCES, {'0.5.8': sha(canonical(old))}), self.assertRaises(ValueError):
            upgrade.verify_previous(self.source)

    def test_legacy_runtime_syntax(self):
        ast.parse(Path(upgrade.__file__).read_text(encoding='utf-8'), feature_version=(3, 8))


if __name__ == '__main__':
    unittest.main()
