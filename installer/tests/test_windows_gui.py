from pathlib import Path
import io
import json
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'installer'))
import windows_backend as w


class WindowsGUI(unittest.TestCase):
    def test_firmware_evidence_not_folder_guess(self):
        self.assertEqual(w.classify(), 'unknown')
        self.assertEqual(w.classify(revision='1.02'), 'unknown')
        self.assertEqual(w.classify(revision='2.02'), 'stock-candidate')
        self.assertEqual(w.classify(cfw=True, revision='2.02'), 'walkman-one-markers')
        self.assertEqual(w.classify(player_md5=next(iter(w.W1_PLAYER))), 'walkman-one')
        self.assertEqual(w.classify(stock_marker=True, player_md5=next(iter(w.STOCK_PLAYER))), 'walkman-one')
        self.assertEqual(w.classify(player_md5=next(iter(w.STOCK_PLAYER)),wampy=True), 'wampy-ready')
        self.assertEqual(w.classify(remix=True,stock_marker=True),'installed')

    def test_candidate_requires_confirmation_and_w1_cannot_override(self):
        for kind in ('unknown','walkman-one','walkman-one-markers','installed','disconnected'):
            with self.assertRaises(ValueError):w.ensure_stock({'kind':kind},True)
        with self.assertRaises(ValueError):w.ensure_stock({'kind':'stock-candidate'},False)
        w.ensure_stock({'kind':'stock-candidate'},True)
        w.ensure_stock({'kind':'stock'},False)

    def test_event_protocol_preserves_firmware_class(self):
        stream=io.StringIO()
        with patch.object(w,'STREAM',stream):w.show_device({'kind':'stock','model':'ZX300'})
        d=json.loads(stream.getvalue());self.assertEqual(d['kind'],'device');self.assertEqual(d['firmware'],'stock')

    def test_multiple_adb_devices_never_read_or_write(self):
        with patch.object(w,'cmd',return_value='List of devices attached\na\tdevice\nb\tdevice\n'),patch.object(w,'volumes') as volumes,patch.object(w,'read_adb') as adb:
            with self.assertRaises(ValueError):w.detect()
            volumes.assert_not_called();adb.assert_not_called()

    def test_ambiguous_storage_and_adb_never_selected(self):
        with patch.object(w,'cmd',return_value='List of devices attached\na\tdevice\n'),patch.object(w,'volumes',return_value=[Path('E:')]),patch.object(w,'read_adb') as adb:
            with self.assertRaises(ValueError):w.detect()
            adb.assert_not_called()

    def test_backup_command_only_reads(self):
        args=w.backup_command({'flash_tool.exe':Path('flash_tool.exe'),'DA.bin':Path('DA.bin')},Path('中文 & backup.bin'))
        self.assertIn('-D',args);self.assertNotIn('-F',args);self.assertEqual(args[-1],'中文 & backup.bin')
        self.assertEqual(args[args.index('-l')+1],str(w.BACKUP_BYTES))

    def test_backup_receipt_binds_identity_length_and_digest(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(w,'phase'):
            root=Path(tmp);p=root/'image';p.write_bytes(b'fixture')
            d={'identity':'same','model_id':'0x23000004'}
            r={'stage':'verified','device':d,'path':str(p),'sha256':w.file_sha(p)};w.save(root/'system-backup.json',r)
            with patch.object(w,'BACKUP_BYTES',7):
                self.assertEqual(w.validate_backup(root,d),root)
                with self.assertRaises(ValueError):w.validate_backup(root,dict(d,identity='other'))
                p.write_bytes(b'changed')
                with self.assertRaises(ValueError):w.validate_backup(root,d)
            with self.assertRaises(ValueError):w.validate_backup(root,d)

    def test_backup_failure_prevents_any_bootstrap_write(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(w,'detect',return_value={'kind':'stock'}),patch.object(w,'show_device'),patch.object(w,'backup',side_effect=ValueError('failed')),patch.object(w.shared,'run') as run:
            with self.assertRaises(ValueError):w.install(Path(tmp),{'confirmed':True,'driver_consent':True})
            run.assert_not_called()

    def test_completed_backup_reconnect_does_not_read_again(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(w,'phase'),patch.object(w,'BACKUP_BYTES',7),patch.object(w,'backup_tools') as tools:
            root=Path(tmp);p=root/'image';p.write_bytes(b'fixture')
            d={'kind':'stock','identity':'same','model_id':'0x23000004'}
            w.save(root/'system-backup.json',{'stage':'awaiting-device','device':d,'path':str(p),'sha256':w.file_sha(p)})
            self.assertEqual(w.backup(root,d,True),d)
            tools.assert_not_called();self.assertEqual(w.backup_receipt(root)['stage'],'verified')

    def test_adb_driver_targets_only_adb_id(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(w,'phase'),patch.object(w,'backup_tools',return_value={'wdi-simple.exe':Path('wdi.exe')}),patch.object(w,'cmd',return_value=''),patch.object(w.subprocess,'run') as run:
            run.return_value.returncode=0
            w.prepare_adb_driver(Path(tmp))
            args=run.call_args.args[0]
            self.assertEqual(args[args.index('--vid')+1],'0x054C')
            self.assertEqual(args[args.index('--pid')+1],'0x0B8B')
            self.assertNotIn('--iid',args)

    def test_old_w1_transaction_cannot_be_reused_for_stock(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(w.shared,'run') as run:
            root=Path(tmp);w.save(root/'setup-state.json',{'schema':1,'stage':'waiting-adb','token':'a'*64,'model':'0x23000004'})
            with self.assertRaises(ValueError):w.install(root,{'confirmed':True},True)
            run.assert_not_called()

    def test_stock_overlay_uses_stock_guard_and_pinned_upg(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'userdata.tar.gz';w.shared.overlay(p,'stock')
            with tarfile.open(p) as t:
                script=t.extractfile('run.sh').read().decode()
                self.assertIn('test ! -f /opt2/stock/conf_bk',script)
                self.assertIn(w.shared.STOCK_UPG_SHA,script)
                self.assertNotIn(w.shared.UPG_SHA,script)
                self.assertLess(script.index('player_md5='),script.index('/bin/sh ./run.sh'))
                for digest in w.STOCK_PLAYER:self.assertEqual(len(digest),32);self.assertIn(digest,script)

    def test_driver_assets_locked_and_manifest_requires_admin(self):
        lock=json.loads((ROOT/'installer/windows/backup.lock.json').read_text())
        self.assertEqual(set(lock['members']),{'flash_tool.exe','DA.bin','wdi-simple.exe'})
        self.assertEqual(lock['scope_bytes'],w.BACKUP_BYTES)
        self.assertIn('requireAdministrator',(ROOT/'installer/windows/ZX300Installer.manifest').read_text())

if __name__=='__main__':unittest.main()
