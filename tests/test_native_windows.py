"""Compile the Windows frontend without a flashable payload and run pure checks."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from native_pe import check


class WindowsFrontendTests(unittest.TestCase):
    def test_native_gui_compiles_and_selftest_never_needs_a_device(self):
        source = ROOT/'installer/native/windows.c'
        self.assertTrue(source.exists(), 'Chinese native Windows frontend missing')
        compiler = os.environ.get('ZX300_TEST_CC')
        self.assertTrue(compiler, 'Set ZX300_TEST_CC to Zig')
        with tempfile.TemporaryDirectory(prefix='rx-native-ui-') as tmp:
            exe = Path(tmp)/'Remix.exe'
            args=[compiler,'cc','-target','x86-windows.win7-gnu','-Os','-Wall','-Wextra',
                            '-Werror','-DUNICODE','-D_UNICODE','-DRX_ENABLE_FIXTURE_TESTS',
                            '-isystem',str(Path(compiler).parent/'lib/libc/include/any-windows-any'),
                            str(source),'-nostdlib','-ffreestanding','-fno-builtin','-Wl,--entry,rx_entry',
                            '-Wl,--subsystem,windows','-Wl,--major-subsystem-version,6',
                            '-Wl,--minor-subsystem-version,1','-luser32','-lgdi32','-lcomctl32',
                            '-lshell32','-ladvapi32','-lkernel32']
            subprocess.run(args+['-o',str(exe)], check=True, timeout=180)
            data=exe.read_bytes(); pe=struct.unpack_from('<I',data,0x3c)[0]
            self.assertEqual(data[pe:pe+4], b'PE\0\0')
            self.assertEqual(struct.unpack_from('<H',data,pe+4)[0], 0x14c)
            self.assertEqual(struct.unpack_from('<H',data,pe+24+68)[0], 2)
            self.assertEqual(struct.unpack_from('<II',data,pe+24+96+14*8), (0,0))
            self.assertNotIn('ucrtbase.dll',check(exe)['imports'])
            subprocess.run([str(exe),'--self-test'],check=True,timeout=20)
            # Compile the transport/staging path as well, without resources or
            # device interaction: optimization removes it from preview builds.
            header=Path(tmp)/'package.h'
            header.write_text('#define RX_PACKAGE_READY 1\n#define RX_PACKAGE_ID "0000000000000000"\n'
                              '#define RX_PACKAGE_SHA "'+'0'*64+'"\n#define RX_MANIFEST_SHA RX_PACKAGE_SHA\n'
                              '#define RX_SUPERSEDED_SHA ""\n#define RX_USB_SHA ""\n#define RX_MODEL "0x23000004"\n'
                              '#define RX_NEED_SKIP (2500ULL*1024*1024)\n#define RX_NEED_FULL (3500ULL*1024*1024)\n')
            transport=Path(tmp)/'transport-selftest.exe'
            subprocess.run(args+['-DRX_PACKAGE_HEADER="'+header.as_posix()+'"','-o',str(transport)],check=True,timeout=180)
            check(transport)
            subprocess.run([str(transport),'--self-test'],check=True,timeout=20)
            subprocess.run([str(transport),'--ack-self-test'],check=True,timeout=20)
            subprocess.run([str(transport),'--pipe-self-test'],check=True,timeout=15)


if __name__ == '__main__': unittest.main()
