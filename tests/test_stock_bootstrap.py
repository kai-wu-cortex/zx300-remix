import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / 'tools/stock_bootstrap.py'
BASH = Path('C:/Program Files/Git/bin/bash.exe')


class BootstrapExit(unittest.TestCase):
    def setUp(self):
        self.assertTrue(MODULE.exists(), 'Checked bootstrap builder is missing')
        sys.path.insert(0, str(ROOT/'tools'))
        spec=importlib.util.spec_from_file_location('stock_bootstrap', MODULE)
        self.m=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.m)

    def test_unexpected_upstream_call_refused(self):
        with self.assertRaises(ValueError): self.m.checked_userdata('log "different upstream"')

    def test_boot_writer_rejects_empty_md5_and_binds_recovery(self):
        source = '#!/bin/sh\n    if [ "$MD5_INFO" = "" ]; then\n        erase\n    fi\noptproc_for_updater\nexit 0\n'
        result = self.m.checked_boot_writer(source, '/contents/ZX300-FIRST-'+'a'*16,
                                            ['test identity = verified'])
        self.assertIn('test identity = verified', result)
        self.assertIn('stage2-started', result)
        self.assertIn('exit 51 # never erase', result)
        self.assertLess(result.index('stage2-started'), result.index('erase\n'))
        self.assertIn('boot-after.sha256', result)
        self.assertIn('stage2-committed', result)
        with self.assertRaises(ValueError): self.m.checked_boot_writer('unknown', '/tx', [])

    @unittest.skipUnless(BASH.exists(), 'Git Bash required')
    def test_stock_backup_guard_requires_correct_readback_and_preserves_prior_files(self):
        for mode in ('good', 'corrupt', 'existing'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix='stock-copy-') as tmp:
                root = Path(tmp)
                (root/'source').write_bytes(b'abcd')
                image = root/'system-before.img'
                if mode == 'existing':
                    image.write_bytes(b'old')
                lines = [line.replace('/emmc@android', 'source').replace('838860800', '4')
                         for line in self.m.stock_backup_guard()]
                prefix = 'B=bb\nTX=.\nbb() { "$@"; }\n'
                if mode == 'corrupt':
                    prefix += 'bb() { if test "$1" = dd; then printf xxxx > system-before.img; else "$@"; fi; }\n'
                result = subprocess.run([str(BASH), '-c', prefix+self.m.checked_guard(lines)+'\necho ALLOWED\n'],
                                        cwd=root, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode == 0, mode == 'good', result.stderr)
                self.assertEqual('ALLOWED' in result.stdout, mode == 'good')
                self.assertEqual((root/'system-before.sha256').exists(), mode == 'good')
                if mode == 'existing':
                    self.assertEqual(image.read_bytes(), b'old')

    @unittest.skipUnless(BASH.exists(), 'Git Bash required')
    def test_guard_stops_on_nonfinal_failure(self):
        for lines in (['false','true'], ['test -d /does-not-exist', 'true']):
            body=self.m.checked_guard(lines)+'\necho FLASH_ALLOWED\n'
            result=subprocess.run([str(BASH), '-c', body], capture_output=True, text=True, timeout=15)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn('FLASH_ALLOWED', result.stdout)

    @unittest.skipUnless(BASH.exists(), 'Git Bash required')
    def test_failed_userdata_does_not_continue_to_boot_pack(self):
        for exit_code in (0, 7):
            with tempfile.TemporaryDirectory(prefix='stock-exit-') as tmp:
                root=Path(tmp);(root/'run.sh').write_text('exit '+str(exit_code)+'\n')
                posix='/'+root.as_posix()[0].lower()+root.as_posix()[2:]
                body='log() { :; }\nUSERDATA_DIR="'+posix+'"\nLOG_FILE="'+posix+'/log"\nINITRD_UNPACKED="'+posix+'"\n'
                body += self.m.checked_userdata(self.m.USERDATA_CALL) + '\necho BOOT_PACK_ALLOWED\n'
                script=root/'test.sh';script.write_text(body, newline='\n')
                result=subprocess.run([str(BASH), script.as_posix()], capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, exit_code)
                self.assertEqual('BOOT_PACK_ALLOWED' in result.stdout, exit_code == 0)


if __name__=='__main__': unittest.main()
