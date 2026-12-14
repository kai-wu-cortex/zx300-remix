"""Isolated SFX and protected-tree tests. Never launch Sony or access a player."""
import configparser
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import portable_sfx as sfx


class Portable(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='rx-portable-test-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.assets = self.root/'assets'
        for name in sfx.REQUIRED:
            path=self.assets/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b'inert test data')
        self.output = self.root/'output'

    def test_first_install_notice_preserves_vendor_terms(self):
        # Exercise the two text transformations without building or launching an EXE.
        settings = ('[Package]\nWindowTitle=Sony\n'
                    '[Execution_x86]\nFileName=SoftwareUpdateTool.exe\n'
                    '[Execution_x64]\nFileName=SoftwareUpdateTool.exe\n')
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(sfx._settings(settings.encode('utf-16'), 123).decode('utf-16'))
        self.assertIn('首装', cfg['Package']['WindowTitle'])
        folder = self.root/'Data/Device'
        folder.mkdir(parents=True)
        products = ''.join('<Device><DevicePropertyProductInfo>'+name+
                           '</DevicePropertyProductInfo></Device>'
                           for name in ('NW-ZX300','NW-ZX300A') for _ in range(4))
        (folder/'SWUpdate.xml').write_text(
            '<Update><Package><Product>NW-ZX300Series</Product></Package>'
            '<Common><Version>2.02</Version><Timer>10:00</Timer><TimeOut>5:00</TimeOut></Common><Devices>'+products+'</Devices></Update>',
            encoding='ascii')
        for lang in sfx.LANGUAGES:
            (folder/('disclaimer_'+lang+'.txt')).write_bytes(('Sony '+lang).encode('utf-16'))
        sfx._configure_sony(self.root)
        for lang, terms in (
            ('zh-Hans', ('NW-ZX300A', '2.02', '未经 Sony 签名', '首装', '待实机验证',
                         '内置存储', '无需旧档案', '重装', '升级', '备份', '保持 USB 连接')),
            ('en', ('NW-ZX300A', '2.02', 'Unsigned', 'First install', 'hardware testing',
                    'internal storage', 'No prior records', 'reinstall', 'upgrade',
                    'Back up', 'Keep USB connected')),
        ):
            notice = (folder/('disclaimer_'+lang+'.txt')).read_bytes().decode('utf-16')
            self.assertTrue(notice.endswith('\r\n\r\nSony '+lang))
            for term in terms:
                self.assertIn(term,notice)

    def test_bad_asset_tree(self):
        for name in ('Data/Device/NW_WM_FW.UPG','runtime/adb/journal.json',
                     'bundle/backup/dump.bin','tools/profile.json','logs/report.log',
                     'installer/firmware.upg','runtime/python/__pycache__/module.pyc'):
            with self.subTest(name=name):
                target=self.assets/name
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(b'inert')
                with self.assertRaises(ValueError):
                    sfx._asset_hashes(self.assets)
                target.unlink()
                while target.parent!=self.assets and not any(target.parent.iterdir()):
                    target=target.parent
                    target.rmdir()
        self.assertEqual(set(sfx._asset_hashes(self.assets)),sfx.REQUIRED)
        (self.assets/'bundle/full.zip').unlink()
        with self.assertRaises(ValueError):
            sfx._asset_hashes(self.assets)

    @unittest.skipUnless(os.name=='nt' and os.getenv('ZX300_TEST_CC'),'Windows Zig fixture')
    def test_native_check_only_detects_unknown_and_modified_files(self):
        build=self.root/'build'
        build.mkdir()
        # No elevated manifest, no usable coordinator, no access to drives.
        entry=sfx._compile(os.environ['ZX300_TEST_CC'],build,sfx.inventory(self.assets),{})
        installed=self.assets/sfx.ENTRY
        shutil.copyfile(entry,installed)
        def check(code):
            p=subprocess.run([str(installed),'--check-package'],cwd=self.assets,timeout=12)
            self.assertEqual(p.returncode,code)
        check(0)
        extra=self.assets/'runtime/python/unknown.pyd'
        extra.write_bytes(b'inert')
        check(34)
        extra.unlink()
        check(0)
        (self.assets/'installer/portable_host.py').write_bytes(b'changed')
        check(34)
        (self.assets/'installer/portable_host.py').unlink()
        check(34)

    @unittest.skipUnless(all(os.getenv(k) for k in ('SONY_ZX300_REFERENCE','ZX300_TEST_CC','ZX300_SCSI_TOOL')),
                         'Local Sony reference and Windows toolchain')
    def test_small_sfx_roundtrip(self):
        source=Path(os.environ['SONY_ZX300_REFERENCE'])
        zig=Path(os.environ['ZX300_TEST_CC'])
        scsi=Path(os.environ['ZX300_SCSI_TOOL'])
        report=sfx.build(source,zig,scsi,self.assets,self.output)
        self.assertEqual(report['sha256'],sfx.sha(report['exe']))
        raw=sfx.parse(Path(report['exe']).read_bytes())
        self.assertEqual(raw['certificate_bytes'],0)
        cfg=configparser.ConfigParser(interpolation=None)
        cfg.read_string(raw['settings'].decode('utf-16'))
        for section in ('Execution_x86','Execution_x64'):
            self.assertEqual(cfg[section]['FileName'],sfx.ENTRY)
            self.assertTrue(cfg[section].getboolean('ForceElevation'))
        (self.root/'readback.cab').write_bytes(raw['cab'])
        stage=self.root/'recovered'
        stage.mkdir()
        sfx.run('expand.exe',['-F:*','readback.cab','recovered'],self.root)
        self.assertEqual(sfx.inventory(stage),report['files'])
        self.assertFalse((stage/sfx.UPG).exists())
        self.assertEqual(sfx.sha(stage/'scsitool.exe'),sfx.SCSI_SHA)
        for name,digest in sfx.PINNED.items():
            self.assertEqual(sfx.sha(stage/name),digest)
        xml=ET.parse(stage/'Data/Device/SWUpdate.xml')
        self.assertEqual(xml.findtext('Package/Product'),'Remix 1.1.1')
        self.assertEqual(xml.findtext('Common/Timer'),'20:00')
        self.assertEqual(xml.findtext('Common/TimeOut'),'15:00')
        self.assertEqual(Path(report['exe']).name,'ZX300-Remix-1.1.1-Sony-Windows.exe')
        self.assertEqual(xml.findtext('Common/Version'),'2.02')
        self.assertEqual(len(xml.findall('Devices/Device')),8)
        self.assertIn('保持 USB 连接',(stage/'Data/Device/disclaimer_zh-Hans.txt').read_text(encoding='utf-16'))
        with self.assertRaises(ValueError):
            sfx.build(source,zig,scsi,self.assets,self.output)
