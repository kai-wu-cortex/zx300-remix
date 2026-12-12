"""Windows host contract. These fixtures cannot create a device request."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
import subprocess

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import native_pe
import windows_compat as compat


class Compatibility(unittest.TestCase):
    def test_manifests(self):
        import xml.etree.ElementTree as ET
        for variant in ('Installer','SonyBridge','HostCheck'):
            doc=ET.fromstring(compat.manifest(variant,variant!='HostCheck'))
            supported=doc.findall('.//{urn:schemas-microsoft-com:compatibility.v1}supportedOS')
            self.assertEqual(len(supported),4)
            self.assertEqual(set(x.attrib['Id'] for x in supported),set(compat.OS_GUIDS))
            level=doc.find('.//{*}requestedExecutionLevel').get('level')
            self.assertEqual(level,'asInvoker' if variant=='HostCheck' else 'requireAdministrator')

    def test_bad_headers_and_new_apis_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            bad=Path(temp)/'invalid.exe'
            for data in (b'MZ',b'MZ'+b'\xff'*200,b''):
                bad.write_bytes(data)
                with self.assertRaises(ValueError):native_pe.inspect(bad)
        for name in ('GetSystemTimePreciseAsFileTime','GetDpiForWindow','#44','UnreviewedExport'):
            with self.assertRaises(ValueError):native_pe.check_symbols({'kernel32.dll':[name]})
        native_pe.check_symbols({'kernel32.dll':['GetNativeSystemInfo','GetProcAddress']})

    @unittest.skipUnless(os.environ.get('ZX300_TEST_CC'),'requires Zig')
    def test_missing_export_blocks_before_installation(self):
        zig=Path(os.environ['ZX300_TEST_CC'])
        with tempfile.TemporaryDirectory(prefix='rx-negative-') as temp:
            work=Path(temp);exe=work/'missing.exe'
            obj=compat.resources(zig,work,'HostCheck',False)
            bad=compat.import_header(work,{'kernel32.dll':{'RemixMissingApiFixture'}})
            subprocess.run(compat.compiler(zig,'host_check.c')+[bad,obj,'-o',str(exe)],check=True,timeout=180)
            result=subprocess.run([str(exe),'--host-check'],timeout=15)
            self.assertEqual(result.returncode,84)

    @unittest.skipUnless(os.environ.get('ZX300_TEST_CC'),'requires Zig')
    def test_host_probe_uses_no_updater(self):
        with tempfile.TemporaryDirectory(prefix='Remix 主机自检 ') as temp:
            exe=Path(temp)/'主机检测.exe'
            report=compat.build_probe(Path(os.environ['ZX300_TEST_CC']),exe)
            self.assertFalse(report['device_access'])
            raw=exe.read_bytes()
            for guid in compat.OS_GUIDS:self.assertIn(guid.encode('ascii'),raw)
            for text in ('do_fw_upgrade','NW_WM_FW.UPG','ZX300-Remix.request','scsitool.exe'):
                self.assertNotIn(text.encode('utf-16le'),raw)
            for arg in ('--self-test','--host-check'):
                subprocess.run([str(exe),arg],timeout=15,check=True)
            self.assertNotEqual(subprocess.run([str(exe),'--install'],timeout=15).returncode,0)
            self.assertEqual(list(exe.parent.glob('*.exe')),[exe])
