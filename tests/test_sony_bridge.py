"""Native official-shell bridge tests; never enumerate or write real USB."""
import os
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

def fixture_bridge(tmp,extra=''):
    source=ROOT/'installer/native/sony_bridge.c'
    compiler=os.environ.get('ZX300_TEST_CC')
    if not compiler:raise AssertionError('Set ZX300_TEST_CC')
    header=tmp/'bridge-package.h';exe=tmp/'bridge.exe'
    protected=tmp/'protected.bin';protected.write_bytes(b'Sony exclusive read fixture')
    header.write_text('''#define RX_PACKAGE_READY 1
#define RX_PACKAGE_ID "0000000000000000"
#define RX_PACKAGE_SHA "'''+('0'*64)+'''"
#define RX_MANIFEST_SHA RX_PACKAGE_SHA
#define RX_SUPERSEDED_SHA ""
#define RX_USB_SHA ""
#define RX_MODEL "0x23000004"
#define RX_NEED_SKIP (110ULL*1024*1024)
#define RX_NEED_FULL (910ULL*1024*1024)
#define RX_SONY_SKIP 0
#define RX_SONY_FILES {L"protected.bin", "'''+hashlib.sha256(protected.read_bytes()).hexdigest()+'''"}
'''+extra,encoding='ascii')
    args=[compiler,'cc','-target','x86-windows.win7-gnu','-Os','-Wall','-Wextra','-Werror',
                  '-DUNICODE','-D_UNICODE','-DRX_ENABLE_FIXTURE_TESTS',
                  '-DRX_PACKAGE_HEADER="'+header.as_posix()+'"',
                  '-isystem',str(Path(compiler).parent/'lib/libc/include/any-windows-any'),
                  str(source),'-nostdlib','-ffreestanding','-fno-builtin','-ffunction-sections','-fdata-sections',
                  '-Wl,--gc-sections','-Wl,--entry,rx_entry','-Wl,--subsystem,windows',
                  '-Wl,--major-subsystem-version,6','-Wl,--minor-subsystem-version,1',
                  '-luser32','-lgdi32','-lcomctl32','-lshell32','-ladvapi32','-lkernel32','-o',str(exe)]
    subprocess.run(args,check=True,timeout=180)
    return exe

class SonyBridge(unittest.TestCase):
    def test_headless_bridge_selftest_and_no_direct_activation(self):
        with tempfile.TemporaryDirectory(prefix='rx-sony-bridge-') as tmp:
            tmp=Path(tmp);exe=fixture_bridge(tmp)
            subprocess.run([str(exe),'--self-test'],check=True,timeout=20)
            subprocess.run([str(exe),'--ack-self-test'],check=True,timeout=20)
            subprocess.run([str(exe),'--bridge-self-test'],check=True,timeout=20)
            lifetime=subprocess.run([str(exe),'--lifetime-self-test'],timeout=20)
            self.assertEqual(lifetime.returncode,0,'Bridge must retain package ownership until Sony child exits')
            sharing=subprocess.run([str(exe),'--sharing-self-test'],timeout=20)
            self.assertEqual(sharing.returncode,0,'Sony exclusive reads must work while writes/deletes remain blocked')
            self.assertNotIn('do_fw_upgrade'.encode('utf-16le'),exe.read_bytes())
            self.assertNotIn('安装 ZX300 Remix'.encode('utf-16le'),exe.read_bytes())
            usb=tmp/'isolated-root';usb.mkdir()
            upg=usb/'NW_WM_FW.UPG';upg.write_bytes(b'unknown old UPG')
            self.assertEqual(subprocess.run([str(exe),'--handoff-fixture',str(usb)],timeout=20).returncode,90)
            self.assertEqual(upg.read_bytes(),b'unknown old UPG')
            upg.unlink() # Local fixture only: never a device or transaction.
            self.assertEqual(subprocess.run([str(exe),'--handoff-fixture',str(usb)],timeout=20).returncode,0)

class SonyPreviousHandoff(unittest.TestCase):
    package='0'*16
    previous='1'*16
    upg=b'exact previously verified firmware bytes'
    proofs={'request.txt':b'bound predecessor request\n','result.txt':b'bound verified receipt\n',
            'host-confirmed.txt':b'bound verified receipt\n','state':b'committed\n','system-backup-policy':b'full\n'}

    @classmethod
    def setUpClass(cls):
        cls.build=tempfile.TemporaryDirectory(prefix='rx-sony-handoff-build-')
        cls.addClassCleanup(cls.build.cleanup)
        defines={'RX_PREVIOUS':'L"RX'+cls.previous+'"',
                 'RX_PREVIOUS_ARCHIVE':'L"RemixDev-'+cls.package+'"',
                 'RX_REQUEST_FILE':'L"ZX300-Remix.request.'+cls.package+'"',
                 'RX_SUPERSEDED_SHA':json.dumps(hashlib.sha256(cls.upg).hexdigest())}
        for macro,name in [('RX_PREV_REQUEST','request.txt'),('RX_PREV_RESULT','result.txt'),('RX_PREV_STATE','state'),('RX_PREV_POLICY','system-backup-policy')]:
            defines[macro]=json.dumps(hashlib.sha256(cls.proofs[name]).hexdigest())
        cls.exe=fixture_bridge(Path(cls.build.name),'#undef RX_SUPERSEDED_SHA\n'+''.join('#define '+k+' '+v+'\n' for k,v in defines.items()))

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='rx-sony-handoff-data-')
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'USB 本机夹具';self.root.mkdir()
        self.old=self.root/('RX'+self.previous);self.old.mkdir()
        for name,data in self.proofs.items():(self.old/name).write_bytes(data)
        (self.old/'backup').mkdir()
        self.original=self.root/'NW_WM_FW.UPG';self.original.write_bytes(self.upg)
        self.archive=self.root/('RemixDev-'+self.package)
        self.saved=self.archive/'superseded.bin'
        self.duplicate=self.archive/'superseded-root.bin'

    def run_handoff(self,ok=True,flush_failure=False):
        result=subprocess.run([str(self.exe),'--handoff-flush-failure' if flush_failure else '--handoff-fixture',str(self.root)],timeout=20)
        self.assertEqual(result.returncode,0 if ok else 90)

    def snapshot(self):
        return {p.relative_to(self.root).as_posix():p.read_bytes() if p.is_file() else None for p in self.root.rglob('*')}

    def reject_unchanged(self):
        before=self.snapshot();self.run_handoff(False);self.assertEqual(self.snapshot(),before)

    def test_new_archive_retains_exact_bytes_and_old_transaction_then_reenters(self):
        before={p.name:p.read_bytes() for p in self.old.iterdir() if p.is_file()}
        self.run_handoff();self.assertFalse(self.original.exists());self.assertEqual(self.saved.read_bytes(),self.upg)
        first=self.snapshot();self.run_handoff();self.assertEqual(self.snapshot(),first)
        self.assertEqual({p.name:p.read_bytes() for p in self.old.iterdir() if p.is_file()},before)
        self.assertFalse((self.root/('RX'+self.package)).exists())
        self.assertFalse((self.root/('ZX300-Remix.request.'+self.package)).exists())

    def test_existing_identical_archive_retains_duplicate_without_overwrite(self):
        self.archive.mkdir();self.saved.write_bytes(self.upg)
        self.run_handoff();self.assertEqual(self.saved.read_bytes(),self.upg);self.assertEqual(self.duplicate.read_bytes(),self.upg)
        self.run_handoff();self.original.write_bytes(self.upg);self.reject_unchanged()

    def test_resume_after_directory_creation_and_after_move_before_flush(self):
        self.archive.mkdir();self.run_handoff(False,flush_failure=True)
        self.assertFalse(self.original.exists());self.assertEqual(self.saved.read_bytes(),self.upg)
        self.run_handoff();self.assertEqual(self.saved.read_bytes(),self.upg)

    def test_incomplete_retained_bytes_after_interruption_cannot_resume(self):
        self.run_handoff(False,flush_failure=True)
        self.saved.write_bytes(self.upg[:5]);self.reject_unchanged()

    def test_archive_directory_junction_cannot_redirect_retention(self):
        import _winapi
        destination=Path(self.temp.name)/'outside';destination.mkdir()
        _winapi.CreateJunction(str(destination),str(self.archive))
        self.addCleanup(self.archive.rmdir)
        self.run_handoff(False)
        self.assertEqual(self.original.read_bytes(),self.upg)
        self.assertEqual(list(destination.iterdir()),[])

    def test_missing_root_and_archive_is_not_a_completed_handoff(self):
        self.original.unlink();self.reject_unchanged()
        self.archive.mkdir();self.reject_unchanged()
        self.duplicate.write_bytes(self.upg);self.reject_unchanged()

    def test_wrong_root_is_never_moved_even_when_archive_matches(self):
        self.original.write_bytes(b'unknown firmware');self.reject_unchanged()
        self.archive.mkdir();self.saved.write_bytes(self.upg);self.reject_unchanged()

    def test_conflicting_archive_and_unknown_entries_are_preserved(self):
        self.archive.mkdir();self.saved.write_bytes(b'other firmware');self.reject_unchanged()
        self.saved.write_bytes(self.upg);self.duplicate.write_bytes(b'conflict');self.reject_unchanged()
        self.duplicate.unlink();unknown=self.archive/'other.bin';unknown.write_bytes(b'evidence');self.reject_unchanged()
        unknown.unlink();(self.archive/'subdir').mkdir();self.reject_unchanged()

    def test_archive_must_be_directory_and_retained_upg_must_be_regular(self):
        self.archive.write_bytes(b'not directory');self.reject_unchanged()
        self.archive.unlink();self.archive.mkdir();self.saved.mkdir();self.reject_unchanged()

    def test_each_predecessor_proof_is_required_before_any_move(self):
        for name,data in self.proofs.items():
            with self.subTest(name=name):
                (self.old/name).write_bytes(b'wrong');self.reject_unchanged()
                (self.old/name).unlink();self.reject_unchanged()
                (self.old/name).write_bytes(data)

    def test_predecessor_backup_directory_cannot_be_absent_or_redirected(self):
        import _winapi
        backup=self.old/'backup';backup.rmdir();self.reject_unchanged()
        backup.write_bytes(b'not a directory');self.reject_unchanged();backup.unlink()
        destination=Path(self.temp.name)/'other-backups';destination.mkdir()
        _winapi.CreateJunction(str(destination),str(backup));self.addCleanup(backup.rmdir)
        self.run_handoff(False);self.assertEqual(self.original.read_bytes(),self.upg)

    def test_current_request_partial_upg_and_transaction_block_handoff(self):
        for name in ('NW_WM_FW.UPG.remix-part','ZX300-Remix.request.'+self.package,'RX'+self.package):
            with self.subTest(name=name):
                blocker=self.root/name;blocker.write_bytes(b'unfinished');self.reject_unchanged();blocker.unlink()

    def test_launch_intent_branch_remains_before_handoff(self):
        source=(ROOT/'installer/native/sony_bridge.c').read_text(encoding='utf-8')
        body=source.split('static int sony_bridge_main(void) {',1)[1].split('static int sony_self_test',1)[0]
        self.assertLess(body.index('if(!absent(journal))'),body.index('sony_prepare_roots(drive,flush_drive)'))
        subprocess.run([str(self.exe),'--bridge-self-test'],check=True,timeout=20)

if __name__=='__main__':unittest.main()
