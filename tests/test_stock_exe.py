import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'installer'))
MODULE = ROOT / 'installer/firmware/stock_host.py'


class StockEXE(unittest.TestCase):
    def setUp(self):
        self.assertTrue(MODULE.is_file(), 'Dedicated stock-first EXE coordinator is missing')
        spec = importlib.util.spec_from_file_location('stock_host', MODULE)
        self.h = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.h)

    def test_bootstrap_trigger_written_before_transport_and_never_repeated(self):
        for failure in ('bootstrap', 'activation'):
            state = {'phase': 'prepared'}
            saved = []
            calls = []
            def persist(): saved.append(state.copy())
            class Ops:
                def stage(self): calls.append('stage')
                def trigger_bootstrap(self):
                    calls.append('bootstrap')
                    self_check('bootstrap-requested')
                    if failure == 'bootstrap': raise OSError('USB closed')
                def wait_bootstrap(self): calls.append('wait')
                def install(self, resume=False): calls.append('resume' if resume else 'install')
                def verify_install(self): calls.append('verify')
                def activate(self):
                    calls.append('activation')
                    self_check('activation-requested')
                    if failure == 'activation': raise OSError('USB closed')
                def verify_boot(self): calls.append('boot')
            def self_check(phase): self.assertEqual(saved[-1]['phase'], phase)
            ops = Ops()
            with self.assertRaises(OSError): self.h.advance(state, persist, ops)
            self.h.advance(state, persist, ops)
            self.assertEqual(calls.count('bootstrap'), 1)
            self.assertEqual(calls.count('activation'), 1)
            self.assertEqual(state['phase'], 'verified')

    def test_partial_install_resumes_and_never_starts_a_new_install(self):
        state = {'phase': 'installing'}
        calls = []
        class Ops:
            def install(self, resume=False): calls.append(resume); raise ValueError('partial, stop')
        with self.assertRaises(ValueError): self.h.advance(state, lambda: None, Ops())
        self.assertEqual(calls, [True])
        self.assertEqual(state['phase'], 'installing')

    def test_unknown_phase_rejected_without_operations(self):
        with self.assertRaises(ValueError): self.h.advance({'phase': 'failed-force'}, lambda: None, object())

    def test_staging_resumes_exact_owned_files_and_refuses_changed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'source'; source.write_bytes(b'new')
            target = root/'device'; target.mkdir()
            self.h.stage_one(source, target/'package')
            self.h.stage_one(source, target/'package')
            (target/'package').write_bytes(b'foreign')
            with self.assertRaises(ValueError): self.h.stage_one(source, target/'package')
            self.assertEqual((target/'package').read_bytes(), b'foreign')

    def test_foreign_partial_file_is_preserved_and_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root/'src'; source.write_bytes(b'new')
            (root/'dest.part').write_bytes(b'foreign')
            with self.assertRaises(ValueError): self.h.stage_one(source, root/'dest')
            self.assertEqual((root/'dest.part').read_bytes(), b'foreign')

    def test_bundle_does_not_accept_unknown_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'package.json').write_text(json.dumps({'schema':1,'route':'stock-first-bootstrap','files':{'../backup': 'a'*64}}))
            with self.assertRaises(ValueError): self.h.load_package(root)

    def test_history_inventory_refuses_extra_files_and_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); tx=root/('ZX300-FW-'+'a'*16); tx.mkdir()
            (tx/'state').write_bytes(b'committed')
            expected={tx.name+'/state':self.h.sha(b'committed')}
            self.h.check_history(root, expected)
            (tx/'new-event').write_bytes(b'unreconciled')
            with self.assertRaises(ValueError): self.h.check_history(root, expected)
            self.assertTrue((tx/'new-event').is_file())


if __name__ == '__main__': unittest.main()
