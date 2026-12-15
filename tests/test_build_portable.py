"""A tiny, non-installable build using an inert coordinator and dummy bundles."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import build_portable as bp


class BuildPortable(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='rx-offline-')
        self.addCleanup(tmp.cleanup)
        self.work=Path(tmp.name)
        self.source=self.work/'input'
        self.app=self.work/'full.zip'
        self.app.write_bytes(b'test application')
        self.upstream=self.work/'nw-zx300.tar.gz'
        self.upstream.write_bytes(b'test upstream')
        self.out=self.work/'installer-output'
        for name in bp.SOURCES:
            dest=self.source/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            if name=='installer/portable_host.py':
                dest.write_text("""import sys
if sys.argv[1:]!=['--check-package'] or not sys.flags.isolated or not sys.dont_write_bytecode:
    raise SystemExit(9)
import portable_commit,portable_upgrade,portable_windows,portable_package,sony_cng
import json
print(json.dumps(dict(package=True,target='1.3.0',files=1,sony_components=2,device_access=False)))
""",encoding='utf-8')
            else:
                shutil.copyfile(ROOT/name,dest)
        (self.source/'installer/private-state.json').write_text('this must not be copied')
        changes=patch.multiple(bp,ROOT=self.source,BUNDLE=bp.sfx.sha(self.app),COMPACT_SHA=bp.sfx.sha(self.app),
                               BOOTSTRAP_TAR=bp.sfx.sha(self.upstream))
        changes.start()
        self.addCleanup(changes.stop)

    def test_input_hash_mismatch_blocks_packaging(self):
        self.upstream.write_bytes(b'altered')
        with self.assertRaisesRegex(ValueError,'digest mismatch'):
            bp._stage(self.work/'assets',self.work,self.app,self.upstream)

    def test_mismatched_display_version_blocks_before_staging(self):
        with patch.object(bp.sfx,'DISPLAY_VERSION','1.4'):
            with self.assertRaisesRegex(ValueError,'Inconsistent public installer version'):
                bp.build(None,None,None,None,self.app,self.upstream,self.out)
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(all(os.getenv(k) for k in
        ('SONY_ZX300_REFERENCE','ZX300_TEST_CC','ZX300_SCSI_TOOL','ZX300_COMPAT')),
        'Local Sony reference and Python 3.8 toolchain')
    def test_fixture_on_packaged_python(self):
        result=bp.build(os.environ['SONY_ZX300_REFERENCE'],os.environ['ZX300_TEST_CC'],
            os.environ['ZX300_SCSI_TOOL'],os.environ['ZX300_COMPAT'],
            self.app,self.upstream,self.out)
        root=Path(result['verified'])
        self.assertEqual(root,self.out/'verified')
        self.assertTrue(result['native_check'] and result['host_check'])
        self.assertEqual(result['app_files'],1)
        self.assertTrue((self.out/'offline-checks.json').is_file())
        self.assertFalse((root/'installer/private-state.json').exists())
        self.assertEqual((root/'bundle/notices/WAMPY-LICENSE.txt').read_bytes(),
                         (ROOT/'LICENSES/WAMPY-LICENSE.txt').read_bytes())
        self.assertFalse((root/'Data/Device/NW_WM_FW.UPG').exists())
        self.assertEqual((root/'runtime/python/python38._pth').read_bytes(),bp.PTH)
        self.assertFalse(list(root.rglob('__pycache__')))
