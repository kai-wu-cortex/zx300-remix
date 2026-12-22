"""Offline checks for the fixed develop package and one-boot Wampy entry."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'installer'))
sys.path.insert(0, str(ROOT/'scripts'))
import check_install_source as source
from first_install import cloud_host, develop as dev, layout, transaction


class CloudProfile(unittest.TestCase):
    def setUp(self):
        self.m = dict(schema=2, kind='first-install-complete', profile=dev.PROFILE,
                      source_commit='a'*40, runtime={'files':{}, 'packages':{}},
                      files={n:dict(sha256=dev.DEPS.get(n,'b'*64),size=1,
                                    mode=0o755 if n in dev.EXEC else 0o644) for n in dev.PATHS})

    def test_fixed_inventory(self):
        self.assertEqual(dev.PROFILE, transaction.CLOUD_PROFILE)
        dev.validate(self.m)
        self.assertTrue(all(layout.allowed(p) for p in dev.PATHS))
        self.assertFalse(set(layout.SYSTEM_FILES+[layout.APPCFG]) & dev.PATHS)
        self.assertFalse(any(p.startswith('contents/') for p in dev.PATHS))
        self.m['files'][layout.APPCFG]=self.m['files'].pop(layout.WAMPY)
        with self.assertRaises(ValueError):
            dev.validate(self.m)

    def test_pinned_dependency(self):
        self.m['files'][dev.NET+'ca.pem']['sha256']='0'*64
        with self.assertRaises(ValueError):
            dev.validate(self.m)

    def test_reject_non_executable_entry(self):
        self.m['files'][layout.WAMPY]['mode']=0o644
        with self.assertRaises(ValueError):
            dev.validate(self.m)

    def test_require_build_and_explicit_skip(self):
        for builds, skip in ((None,True),([Path('fixture')]*3,False)):
            with self.assertRaises(ValueError):
                cloud_host.authorize(None,self.m,builds,skip)

    def test_require_live_and_tracked_develop(self):
        head=self.m['source_commit']
        for branch, tracking in [('main',head),('develop','b'*40),('develop',head)]:
            with patch.object(source,'git',side_effect=[str(ROOT),'',head,head+'\trefs/heads/develop',branch,tracking]):
                if branch=='develop' and tracking==head:
                    self.assertEqual(source.current_source(True), head)
                else:
                    with self.assertRaises(ValueError):
                        source.current_source(True)

    def test_first_boot_falls_back_until_accepted(self):
        sh = shutil.which('sh') or shutil.which('bash')
        if not sh:
            self.skipTest('POSIX shell needed')
        script = (ROOT/dev.SCRIPTS[layout.WAMPY]).read_text()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for path in ['/data/zx300-remix-first','/data/rockbox-zx300','/contents','/system/vendor/rockbox-zx300']:
                (folder/path[1:]).mkdir(parents=True)
            state=folder/'data/zx300-remix-first'
            (state/'complete').touch()
            (folder/'data/rockbox-zx300/enabled').touch()
            script = script.replace('B=/system/xbin/busybox','B=bb\nbb(){ if [ "$1" = sync ]; then return 0; fi; "$@"; }')
            script = script.replace('"$BASE/launcher"','echo launcher')
            script = script.replace('exec /'+layout.WAMPY+'.zx300-original','echo wampy')
            for prefix in ('/contents/','/data/','/system/'):
                script=script.replace(prefix,'.'+prefix)
            def run():
                return subprocess.check_output([sh,'-c',script],cwd=tmp,text=True,stderr=subprocess.DEVNULL).splitlines()
            self.assertEqual(run(),['launcher','wampy'])
            self.assertEqual(run(),['wampy'])
            (state/'accepted').touch()
            self.assertEqual(run(),['launcher','wampy'])
            (folder/'contents/ZX300_REMIX_DISABLE').touch()
            self.assertEqual(run(),['wampy'])
