"""Native official-shell bridge tests; never enumerate or write real USB."""
import os
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

class SonyBridge(unittest.TestCase):
    def test_headless_bridge_selftest_and_no_direct_activation(self):
        source=ROOT/'installer/native/sony_bridge.c'
        self.assertTrue(source.exists(),'Sony bridge missing')
        compiler=os.environ.get('ZX300_TEST_CC')
        self.assertTrue(compiler,'Set ZX300_TEST_CC')
        with tempfile.TemporaryDirectory(prefix='rx-sony-bridge-') as tmp:
            tmp=Path(tmp);header=tmp/'bridge-package.h';exe=tmp/'bridge.exe'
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
''',encoding='ascii')
            args=[compiler,'cc','-target','x86-windows.win7-gnu','-Os','-Wall','-Wextra','-Werror',
                  '-DUNICODE','-D_UNICODE','-DRX_ENABLE_FIXTURE_TESTS',
                  '-DRX_PACKAGE_HEADER="'+header.as_posix()+'"',
                  '-isystem',str(Path(compiler).parent/'lib/libc/include/any-windows-any'),
                  str(source),'-nostdlib','-ffreestanding','-fno-builtin','-ffunction-sections','-fdata-sections',
                  '-Wl,--gc-sections','-Wl,--entry,rx_entry','-Wl,--subsystem,windows',
                  '-Wl,--major-subsystem-version,6','-Wl,--minor-subsystem-version,1',
                  '-luser32','-lgdi32','-lcomctl32','-lshell32','-ladvapi32','-lkernel32','-o',str(exe)]
            subprocess.run(args,check=True,timeout=180)
            subprocess.run([str(exe),'--self-test'],check=True,timeout=20)
            subprocess.run([str(exe),'--ack-self-test'],check=True,timeout=20)
            subprocess.run([str(exe),'--bridge-self-test'],check=True,timeout=20)
            lifetime=subprocess.run([str(exe),'--lifetime-self-test'],timeout=20)
            self.assertEqual(lifetime.returncode,0,'Bridge must retain package ownership until Sony child exits')
            sharing=subprocess.run([str(exe),'--sharing-self-test'],timeout=20)
            self.assertEqual(sharing.returncode,0,'Sony exclusive reads must work while writes/deletes remain blocked')
            self.assertNotIn('do_fw_upgrade'.encode('utf-16le'),exe.read_bytes())
            self.assertNotIn('安装 ZX300 Remix'.encode('utf-16le'),exe.read_bytes())

if __name__=='__main__':unittest.main()
