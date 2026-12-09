"""Old failed transactions remain immutable and must match exactly."""
import hashlib, importlib.util, json, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'installer/firmware'))
SPEC=importlib.util.find_spec('reconcile')
if SPEC: import reconcile
BASH=Path('C:/Program Files/Git/bin/bash.exe')
def sha(b): return hashlib.sha256(b).hexdigest()
def fixture():
    files={'engine.sh':sha(b'engine'), 'rollback.sh':sha(b'rollback'),
           'manifest.json':sha(b'manifest'), 'package.bin':sha(b'package'),
           'admission':sha(b'admission'), 'host-backup-complete':sha(b''),
           'host-backup/0':sha(b'original')}
    return {'id':'0123456789abcdef','files':files,'host_journal_sha256':sha(b'journal')}
class Reconcile(unittest.TestCase):
    def test_reconciler_exists(self):
        self.assertIsNotNone(SPEC, 'missing preservation-based failed-transaction reconciliation')
    @unittest.skipUnless(SPEC and BASH.exists(), 'reconciler and Git Bash required')
    def test_exact_old_tree_only_and_no_mutation(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);tx=root/'ZX300-FW-0123456789abcdef';tx.mkdir()
            for d in ('new','new/network','host-backup'): (tx/d).mkdir()
            content={'engine.sh':b'engine','rollback.sh':b'rollback','manifest.json':b'manifest',
                     'package.bin':b'package','admission':b'admission','host-backup-complete':b'',
                     'host-backup/0':b'original'}
            for p,b in content.items(): (tx/p).write_bytes(b)
            def run():
                s=reconcile.device_checks(fixture())
                def unix(p):
                    p=p.resolve().as_posix();return '/'+p[0].lower()+p[2:]
                s=s.replace('/contents',unix(root))
                check=root/'check.sh';check.write_text('set -eu\nexport PATH=/usr/bin:/bin LC_ALL=C\nB=command\n'+s,newline='\n')
                return subprocess.run([str(BASH),unix(check)],capture_output=True,timeout=30).returncode
            self.assertEqual(run(),0)
            for name in ('state','engine.log','new/launcher','backup'):
                (tx/name).write_bytes(b'unexpected')
                self.assertNotEqual(run(),0,name);(tx/name).unlink()
            (tx/'host-backup/0').write_bytes(b'changed')
            self.assertNotEqual(run(),0)
            (tx/'host-backup/0').write_bytes(b'original')
            self.assertEqual(run(),0)
            for p,b in content.items(): self.assertEqual((tx/p).read_bytes(),b)
    @unittest.skipUnless(SPEC,'reconciler required')
    def test_unknown_marker_cannot_be_whitelisted(self):
        p=fixture();p['files']['state']=sha(b'writing')
        with self.assertRaises(ValueError):reconcile.validate(p)
    @unittest.skipUnless(SPEC,'reconciler required')
    def test_corrupt_host_backup_blocks_successor(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);old=root/'transaction-0123456789abcdef';old.mkdir();(old/'originals').mkdir()
            journal=json.dumps({'phase':'activation-requested','intent':'apply','package':sha(b'package'),'manifest':sha(b'manifest')}).encode()
            (old/'journal.json').write_bytes(journal);(old/'originals/0').write_bytes(b'original')
            p=fixture();p['host_journal_sha256']=sha(journal)
            reconcile.host_checks(p,root)
            (old/'originals/0').write_bytes(b'corrupt')
            with self.assertRaises(RuntimeError):reconcile.host_checks(p,root)
            self.assertEqual((old/'journal.json').read_bytes(),journal)
if __name__=='__main__':unittest.main()
