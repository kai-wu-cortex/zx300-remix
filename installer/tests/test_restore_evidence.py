"""Synthetic restoration records only. No player, real profile or private backups."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import restore_evidence as evidence


def digest(raw):
    return sha256(raw).hexdigest()


def lines(*values):
    return ('\n'.join(values) + '\n').encode('ascii')


def records(mode='explicit-skip'):
    ident, usb, nonce, upg, manifest, checks, boot = (
        'a' * 16, '1' * 64, '2' * 64, digest(b'local-upg'), '4' * 64,
        digest(b'application checksums'), digest(b'boot'))
    folder = '/contents/RX' + ident
    result = lines('RXR1', ident, nonce, 'verified', manifest)
    backups = lines(boot + '  ' + folder + '/boot-before.img',
                    '5' * 64 + '  ' + folder + '/backup/0',
                    '6' * 64 + '  ' + folder + '/backup/3')
    if mode == 'full':
        backups += lines('7' * 64 + '  ' + folder + '/system-before.img')
    return dict(ident=ident, usb_hash=usb, request=lines('RX1', ident, nonce, mode, usb, upg),
                result=result, confirmed=result, state=b'committed\n', policy=lines(mode),
                pending=lines('RXP1', ident, nonce, manifest, checks), backups=backups, boot=lines(boot))


class RXEvidence(unittest.TestCase):
    def test_precise_association_both_policies(self):
        for policy in ('full', 'explicit-skip'):
            rx = records(policy)
            self.assertEqual(evidence.verify_rx(**rx), dict(
                nonce='2' * 64, manifest='4' * 64, upg=digest(b'local-upg'),
                checks=digest(b'application checksums'), policy=policy, boot=digest(b'boot'),
                backups=digest(rx['backups'])))

    def test_incomplete_or_wrong_records(self):
        rx = records()
        for key, value in (
                ('usb_hash', 'f' * 64), ('ident', 'e' * 16),
                ('state', b'prepared\n'), ('state', b'committed\r\n'), ('policy', b'full\n'),
                ('pending', rx['pending'].replace(b'4' * 64, b'5' * 64)),
                ('request', rx['request'].replace(b'2' * 64, b'3' * 64)),
                ('request', rx['request'] + b'more\n'), ('result', b''), ('confirmed', b'\xff'),
                ('boot', b'2' * 64 + b'\n'), ('boot', rx['boot'][:-1])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                evidence.verify_rx(**dict(rx, **{key: value}))
        failed = rx['result'].replace(b'verified', b'rolled-back')
        with self.assertRaises(ValueError):
            evidence.verify_rx(**dict(rx, result=failed, confirmed=failed))

    def test_backup_scope_and_missing_system(self):
        rx = records()
        rows = rx['backups']
        for bad in (rows[:-1], rows.replace(b'/backup/3', b'/backup/0'),
                    rows.replace(b'/backup/0', b'/backup/../tmp'),
                    rows.replace(b'/RXa', b'/RXb'), rows.replace(b'boot-before', b'foreign'),
                    records('full')['backups']):
            with self.assertRaises(ValueError):
                evidence.verify_rx(**dict(rx, backups=bad))
        with self.assertRaises(ValueError):
            evidence.verify_rx(**dict(records('full'), backups=rows))


def snapshot(record):
    return json.dumps(record, indent=2, ensure_ascii=False).replace('\n', '\r\n').encode()


def fixture(root):
    rx = records()
    prior = dict(id=rx['ident'], nonce='2' * 64, manifest='4' * 64, upg=digest(b'local-upg'),
                 checks=digest(b'application checksums'), policy='explicit-skip', backups=digest(rx['backups']))
    tx = '/contents/RX' + rx['ident']
    nonce = '00000000-0000-4000-8000-000000000001'
    machine = '8' * 64
    first = '/data/zx300-remix-first/'
    backup = '/contents/ZX300-Remix-Backups/20000101-123456-0123abcd'
    receipt = dict(schema=2, transaction='20000101-123456-0123abcd', backup=backup,
                   device_sha256=machine, model_id='0x23000004')
    files = {name: b'library' for name in evidence.LINKS.values()}
    files.update({
        first + 'complete': b'', first + 'receipt.json': snapshot(receipt),
        first + 'backup': lines(backup), '/data/zx300-remix-native/boot.sha256': rx['boot'],
        '/data/zx300-remix-native/backups.sha256': rx['backups'],
        '/data/zx300-remix-native/pending': rx['pending'], evidence.CHECKS: b'application checksums',
    })
    for name, data in files.items():
        file = root / 'files' / name[1:]
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
    inventory = {name: digest(raw) for name, raw in files.items()}
    history = lines(*sorted([tx, first[:-1], 'directory', 'directory',
                             digest(rx['result']) + '  ' + tx + '/result.txt',
                             digest(rx['state']) + '  ' + tx + '/state',
                             inventory[first + 'complete'] + '  ' + first + 'complete',
                             inventory[first + 'receipt.json'] + '  ' + first + 'receipt.json']))
    normal = {key: 'c' * 64 for key in evidence.NORMAL}
    normal['/emmc@bootimg'] = digest(b'boot')
    profile = dict(history_schema=2, model_id=receipt['model_id'], device_sha256=machine,
                   usb_serial_sha256=rx['usb_hash'], id='e' * 16, release=dict(prior=prior),
                   installed_receipt_sha256=inventory[first + 'receipt.json'], system_bytes=838860800,
                   normal=normal, recovery={k: 'd' * 64 for k in evidence.RECOVERY}, history_sha256=digest(history))
    verified = dict(passed=True, stock_version='2.02', boot=nonce, stock_model='ZX300A',
                    official_upg=evidence.OFFICIAL, system_sha256=evidence.SYSTEM, system_bytes=838860800,
                    boot_image_sha256=evidence.IMAGE, boot_image_bytes=7168000,
                    boot_partition_sha256=evidence.BOOT, boot_partition_bytes=evidence.BOOT_BYTES,
                    interfaces=8, sony_log='COMPLETE', system_mount='read-only', new_remix_installed=False,
                    stock_first_test=False, music_filename_size_inventory='unchanged', private_files=6,
                    old_transactions='retained at original paths; receipt history unchanged',
                    private_data='retained and hash verified; not privacy-erased',
                    full_system_backup='explicit-skip')
    ident = '2' * 17
    journal = dict(schema=1, id=ident, remote='/contents/ZX300-RESTORE-' + ident, prior=rx['ident'],
                   prior_upg=prior['upg'], official_upg=evidence.OFFICIAL, history_sha256=digest(history),
                   before_boot='00000000-0000-4000-8000-000000000002', system_backup='explicit-skip',
                   activation_count=0, stock_first_test=False, format=False, boot_backup_sha256=digest(b'boot'),
                   backup_inventory_sha256=digest(snapshot(inventory)), backup_files=len(files),
                   retired_public_assets={}, symlinks_sha256=digest(snapshot(evidence.LINKS)),
                   music_catalog_sha256=digest(b'music'), events=[])
    for i, phase in enumerate(('preflight-verified', 'backing-up', 'backups-verified',
                               'retiring-public-assets', 'staging-official', 'official-prepared',
                               'official-staged', 'official-activation-requested', 'stock-verified')):
        journal.update(phase=phase)
        journal['events'].append(dict(phase=phase, time=i))
        if phase == 'official-prepared':
            journal['prepared_sha256'] = digest(snapshot(journal))
        if phase == 'official-activation-requested':
            journal['activation_count'] = 1
            activation_sha = digest(snapshot(journal))
    journal['stock_boot'] = nonce
    log = lines('------ START FW UPDATE ------', 'PARTITION=android ORDER=6',
                'MD5_INFO=838860800 d147aabde49e1b4de3dc34ff0c54d3cb system.img',
                '------ UPDATED!! ------', 'COMPLETE')
    for name, raw in {
        'journal.json': snapshot(journal), 'profile.json': snapshot(profile),
        'stock-verification.json': snapshot(verified), 'history-before.txt': history,
        'backup-inventory.json': snapshot(inventory), 'backup-symlinks.json': snapshot(evidence.LINKS),
        'boot-before.img': b'boot', 'prior-remix.UPG': b'local-upg', 'music-before.txt': b'music',
        'sony-update.log': log, 'sony-update-before.log': b'prior log',
    }.items():
        (root / name).write_bytes(raw)
    return activation_sha


class RestoreEvidence(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        size = patch.object(evidence, 'BOOT_BYTES', 4)
        size.start()
        self.addCleanup(size.stop)
        self.activation = fixture(self.folder)

    def test_check_restore_and_snapshot(self):
        result = evidence.load_restore(self.folder)
        self.assertEqual(result['activation_sha256'], self.activation)
        self.assertEqual(result['verification_sha256'], digest((self.folder / 'stock-verification.json').read_bytes()))

    def test_tampering_invalidates_the_restore(self):
        for name in ('backup-inventory.json', 'backup-symlinks.json', 'boot-before.img',
                     'prior-remix.UPG', 'music-before.txt', 'sony-update.log', 'history-before.txt',
                     'files/data/zx300-remix-native/pending', 'files/data/zx300-remix-first/complete'):
            path = self.folder / name
            original = path.read_bytes()
            path.write_bytes(original + b'\nFAIL\n')
            with self.subTest(name=name), self.assertRaises(ValueError):
                evidence.load_restore(self.folder)
            path.write_bytes(original)

    def test_inconsistent_metadata(self):
        for name, key, bad in (('journal', 'activation_count', 2),
                               ('journal', 'phase', 'official-activation-requested'),
                               ('journal', 'prepared_sha256', '7' * 64),
                               ('profile', 'recovery', {}), ('profile', 'device_sha256', '0' * 64),
                               ('stock-verification', 'system_sha256', '0' * 64),
                               ('stock-verification', 'passed', False)):
            path = self.folder / (name + '.json')
            original = path.read_bytes()
            path.write_bytes(snapshot(dict(json.loads(original), **{key: bad})))
            with self.subTest(key=key), self.assertRaises(ValueError):
                evidence.load_restore(self.folder)
            path.write_bytes(original)

    def test_extra_backup_file_fails_without_disclosing_name(self):
        (self.folder / 'files/local-user-info').write_bytes(b'private-value')
        with self.assertRaises(ValueError) as caught:
            evidence.load_restore(self.folder)
        self.assertNotIn('local-user-info', str(caught.exception))
        self.assertNotIn('private-value', str(caught.exception))

    def test_orphan_or_incomplete_history(self):
        prior = 'a' * 16
        history = (self.folder / 'history-before.txt').read_text(encoding='ascii').splitlines()
        earlier = 'e' * 16
        tx = '/contents/RX' + earlier
        saved = '/data/zx300-remix-verified-' + earlier
        request = '/contents/ZX300-Remix.request.' + prior
        rows = history + [tx, saved, request, 'directory', 'directory', 'regular file',
                          digest(b'committed\n') + '  ' + tx + '/state',
                          digest(b'prior') + '  ' + tx + '/result.txt',
                          digest(b'pending') + '  ' + saved + '/pending',
                          digest(b'request') + '  ' + request]
        evidence._history(lines(*sorted(rows)), prior)
        for bad in [rows[:-1], rows[:-2], rows + ['/contents/ZX300-FIRST-' + earlier, 'directory'],
                    rows + ['/data/zx300-remix-verified-' + prior, 'directory'],
                    rows + [digest(b'failed') + '  ' + tx + '/state']]:
            with self.assertRaises(ValueError):
                evidence._history(lines(*sorted(bad)), prior)

    def test_parse_for_legacy_runtime(self):
        ast.parse(Path(evidence.__file__).read_text(encoding='utf-8'), feature_version=(3, 8))


if __name__ == '__main__':
    unittest.main()
