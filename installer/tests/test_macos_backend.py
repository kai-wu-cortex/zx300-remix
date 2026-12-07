from pathlib import Path
import argparse, hashlib, importlib.util, json, sys, tempfile, unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'installer'))
if sys.platform != 'win32':
    import macos_backend as mac


@unittest.skipIf(sys.platform == 'win32', 'Mac backend uses POSIX advisory locking')
class MacBackend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.work = Path(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def state(self, stage):
        return {'schema': 1, 'stage': stage, 'device_sha256': hashlib.sha256(b'fixture').hexdigest()}
    def args(self, action, confirmed=False):
        return argparse.Namespace(action=action, work=self.work, serial='fixture', adb='adb', stock_backup=None, confirmed=confirmed)
    def test_no_adb_never_stages_or_flashes(self):
        with patch.object(mac.subprocess, 'check_output', return_value='List of devices attached\n'), patch.object(mac, 'event') as event, patch.object(mac, 'device') as device:
            mac.probe('adb', self.work)
            device.assert_not_called()
            self.assertTrue(any(c.kwargs.get('state') == 'bootstrap-required' for c in event.call_args_list))
    def test_multiple_devices_rejected(self):
        with patch.object(mac.subprocess, 'check_output', return_value='List of devices attached\none\tdevice\ntwo\tdevice\n'):
            with self.assertRaises(ValueError): mac.probe('adb', self.work)
    def test_install_needs_confirmation_and_existing_stock_backup(self):
        with patch.object(mac, 'device') as device:
            for confirmed in (False, True):
                with self.assertRaises(ValueError): mac.install(self.args('install', confirmed))
            device.assert_not_called()
    def test_wrong_device_and_invalid_journal_rejected(self):
        with self.assertRaises(ValueError): mac.same_device(self.state('installed'), 'other')
        (self.work / 'mac-session.json').write_text('{"schema":1,"stage":"unknown"}')
        with self.assertRaises(ValueError): mac.read_state(self.work)
    def test_resume_never_retries_reboot_after_uncertain_return(self):
        d = Mock(); d.prefix = ['adb', '-s', 'fixture']
        state = self.state('installed'); mac.write_state(self.work, state)
        def lost_reply(*args, **kwargs):
            self.assertEqual(mac.read_state(self.work)['stage'], 'activation-requested')
            raise mac.subprocess.TimeoutExpired('adb', 30)
        with patch.object(mac.subprocess, 'run', side_effect=lost_reply):
            with self.assertRaises(mac.subprocess.TimeoutExpired): mac.finish(d, self.work, state)
        with patch.object(mac.subprocess, 'run') as reboot, patch.object(mac, 'verify') as verify:
            mac.finish(d, self.work, mac.read_state(self.work))
            reboot.assert_not_called(); verify.assert_called_once()
            self.assertEqual(mac.read_state(self.work)['stage'], 'verified')
    def test_interrupted_install_cannot_be_resumed_as_new_install(self):
        mac.write_state(self.work, self.state('installing'))
        with patch.object(mac, 'device') as device:
            with self.assertRaises(ValueError): mac.install(self.args('install', True))
            device.assert_not_called()
        with patch.object(mac, 'device'):
            with self.assertRaises(ValueError): mac.recover(self.args('resume'))
    def test_install_sequence_saves_state_before_mutation(self):
        stock = self.work / 'stock'; stock.mkdir(); (stock / 'original').write_bytes(b'original')
        a = self.args('install', True); a.stock_backup = stock
        bundle = self.work / 'bundle'; bundle.write_bytes(b'fixture')
        calls = []
        def install(device, target, backup, apply):
            if apply: self.assertEqual(mac.read_state(self.work)['stage'], 'installing')
            calls.append(apply)
        with patch.object(mac, 'device'), patch.object(mac.full, 'check'), patch.object(mac.full, 'idle'), patch.object(mac, 'prepare', return_value=bundle), patch.object(mac.full, 'install', side_effect=install), patch.object(mac, 'finish') as finish:
            mac.install(a)
            self.assertEqual(calls, [False, True])
            self.assertEqual(mac.read_state(self.work)['stage'], 'installed')
            finish.assert_called_once()
    def test_same_workspace_lock_excludes_concurrent_writers(self):
        with mac.lock(self.work):
            with self.assertRaises(ValueError):
                with mac.lock(self.work): pass


if __name__ == '__main__': unittest.main()
