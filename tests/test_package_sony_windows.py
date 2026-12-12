import importlib.util
import os
import io
import sys
import tarfile
import subprocess
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))

class OfficialPackage(unittest.TestCase):
    def setUp(self):
        path=ROOT/'tools/package_sony_windows.py'
        self.assertTrue(path.exists(),'Official shell packager missing')
        spec=importlib.util.spec_from_file_location('package_sony_windows',path)
        self.m=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.m)

    def test_native_host_request_package_cannot_be_relabelled_official_compatible(self):
        with self.assertRaisesRegex(ValueError,'request|handshake'):
            self.m.check_route({'route':'self-contained-native','completion':'RXR1'})

    def test_false_compatibility_flag_cannot_admit_a_production_package(self):
        with self.assertRaises(ValueError):self.m.check_route({'route':'sony-official','official_compatible':True})

    def test_checked_bridge_accepts_only_existing_native_request_protocol(self):
        self.assertTrue(hasattr(self.m,'build_bridge'),'Native bridge builder missing')
        self.m.check_route({'schema':1,'route':'self-contained-native','completion':'RXR1','stock_first_install':False},bridge_protocol='RX1/RXR1-v1')
        with self.assertRaises(ValueError):
            self.m.check_route({'schema':1,'route':'self-contained-native','completion':'RXR1','stock_first_install':True},bridge_protocol='RX1/RXR1-v1')

    def test_payload_replaced_after_admission_cannot_enter_cab(self):
        self.assertTrue(hasattr(self.m,'copy_bound_payload'),'Post-copy admission hash guard missing')
        import hashlib
        with tempfile.TemporaryDirectory(prefix='rx-copy-binding-') as tmp:
            source=Path(tmp)/'source';target=Path(tmp)/'target'
            source.write_bytes(b'replaced after package admission')
            expected=hashlib.sha256(b'admitted payload').hexdigest()
            with self.assertRaises(ValueError):self.m.copy_bound_payload(source,target,expected)

    @unittest.skipUnless(os.environ.get('SONY_ZX300_REFERENCE'),'Set SONY_ZX300_REFERENCE for local original-Sony roundtrip')
    def test_original_components_roundtrip_and_preview_has_no_firmware(self):
        with tempfile.TemporaryDirectory(prefix='rx-sony-shell-') as temp:
            out=Path(temp)/'out'
            result=self.m.build_preview(Path(os.environ['SONY_ZX300_REFERENCE']),out)
            self.assertTrue(result['original_runtime_unchanged'])
            self.assertFalse(result['flashable'])
            self.assertEqual(result['certificate_bytes'],0)
            self.assertFalse((out/'verified/Data/Device/NW_WM_FW.UPG').exists())
            self.assertEqual(result['firmware_version'],'2.02')
            self.assertEqual(result['device_names'],['NW-ZX300','NW-ZX300A'])

    @unittest.skipUnless(all(os.environ.get(n) for n in ('SONY_ZX300_REFERENCE','ZX300_TEST_CC','ZX300_SCSI_TOOL')),'Set reference, compiler and pinned helper for candidate test')
    def test_candidate_contains_original_ui_and_headless_bridge_with_bound_payload(self):
        import native_recovery as recovery
        from test_native_recovery import NativeRecovery
        with tempfile.TemporaryDirectory(prefix='rx-sony-candidate-') as tmp:
            root=Path(tmp);archive=root/'payload.tar.gz'
            verifier='system/vendor/rockbox-zx300/firmware-verify.sh'
            checks='system/vendor/rockbox-zx300/firmware-checksums.sha256'
            data={verifier:(ROOT/'installer/native/device-verify.sh').read_bytes().replace(b'\r\n',b'\n')}
            data[checks]=(recovery.sha(data[verifier])+'  /'+verifier+'\n').encode()
            rows=[dict(path=n,before=None,after=recovery.sha(d),size=len(d),mode=0o644) for n,d in data.items()]
            with tarfile.open(archive,'w:gz') as tar:
                for n,d in [('manifest.json',b'{}')]+[('payload/'+n,d) for n,d in data.items()]:
                    info=tarfile.TarInfo(n);info.size=len(d);info.mode=0o644;tar.addfile(info,io.BytesIO(d))
            fixture=NativeRecovery();fixture.setUp()
            package=root/'native';recovery.build(fixture.profile(),archive,rows,package)
            out=root/'official'
            result=self.m.build(os.environ['SONY_ZX300_REFERENCE'],out,package=package,zig=os.environ['ZX300_TEST_CC'],scsi=os.environ['ZX300_SCSI_TOOL'],skip_system=True)
            self.assertTrue(result['original_runtime_unchanged'])
            self.assertFalse(result['release_ready'])
            self.assertEqual(result['device_names'],['NW-ZX300A'])
            self.assertEqual(result['bridge']['backup_mode'],'explicit-skip')
            self.assertEqual(tuple(result['windows_targets']),('7 SP1','8','8.1','10','11'))
            self.assertEqual(result['windows_verified'],[])
            self.assertTrue(result['components']['Sony-SFX.exe']['delay_imports'])
            from windows_compat import OS_GUIDS
            for guid in OS_GUIDS:self.assertIn(guid.encode('ascii'),(out/'verified/RemixBridge.exe').read_bytes())
            self.assertEqual(result['system_exports'],886)
            self.assertFalse(result['host_check']['flashable'])
            self.assertFalse((out/'verified/ZX300-Remix-Windows-Check.exe').exists())
            subprocess.run([str(out/'ZX300-Remix-Windows-Check.exe'),'--host-check'],check=True,timeout=20)
            subprocess.run([str(out/'verified/RemixBridge.exe'),'--host-check'],check=True,timeout=20)
            self.assertEqual((out/'verified/Data/Device/NW_WM_FW.UPG').read_bytes(),(package/'NW_WM_FW.UPG').read_bytes())
            subprocess.run([str(out/'verified/RemixBridge.exe'),'--self-test'],check=True,timeout=20)

if __name__=='__main__':unittest.main()
