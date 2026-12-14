"""Synthetic routing and packaging. Never run the flashable installer."""
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
import subprocess

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import unified_windows as uw
from remix_release import digest,transition,version,evidence

class Unified(unittest.TestCase):
    def profile(self):
        from test_native_recovery import NativeRecovery
        fixture=NativeRecovery();fixture.setUp()
        profile=fixture.profile()
        profile['release']={'from':'0.5.9','to':'0.5.10','prior':dict(id='d'*16,manifest='e'*64,
            upg='c'*64,checks='1'*64,backups='2'*64,nonce='4'*64,policy='full')}
        return profile

    def test_numeric_releases_and_refusals(self):
        p=self.profile()
        self.assertEqual(transition(p),'upgrade')
        p['release']['from']='0.5.10'
        self.assertEqual(transition(p),'repair')
        p['release']['from']='0.6.0'
        with self.assertRaises(ValueError):transition(p)
        for invalid in ('01.2.3','0.5','0.5.8-preview.1','3.2.1\n',None):
            with self.assertRaises(ValueError):version(invalid)
        stock=dict(stock=True,id='a'*16,history={})
        with self.assertRaises(ValueError):uw.tables([stock,dict(stock,id='b'*16)])
        with self.assertRaises(ValueError):uw.tables([dict(stock,stock=False)])

    @unittest.skipUnless(os.getenv('ZX300_SCSI_TOOL'),'Windows local toolchain')
    def test_real_win32_selector_in_isolated_trees(self):
        with tempfile.TemporaryDirectory(prefix='rx-router-') as wd:
            tmp=Path(wd);exe=tmp/'fixture.exe';root=tmp/'USB 数据';root.mkdir()
            p=self.profile();proof=evidence(p)
            prior={p['release']['prior']['id']:dict(request=digest(proof['request.txt']),receipt=digest(proof['result.txt']))}
            routes=[dict(id='1'*16,stock=True,history={}),dict(id='2'*16,stock=False,history=prior),
                    dict(id='3'*16,stock=False,history={},first='4'*16,bootstrap=digest('boot'))]
            uw.router(os.environ['ZX300_TEST_CC'],os.environ['ZX300_SCSI_TOOL'],tmp,exe,
                      routes,'a'*64,{'fixture':'b'*64},{},fixture=True)
            def expect(n):
                self.assertEqual(subprocess.run([str(exe),str(root)],timeout=12).returncode,n)
            expect(10)
            (root/'MUSIC').mkdir();expect(10)
            first=root/('ZX300-FIRST-'+'4'*16);first.mkdir();expect(99)
            (first/'stage2-committed').touch();(first/'bootstrap.UPG').write_bytes(b'boot');expect(12)
            old=root/('RX'+'d'*16);old.mkdir();expect(99)
            for key in ('state','request.txt','result.txt','host-confirmed.txt'):
                (old/key).write_bytes(proof[key].encode())
            expect(11)
            # A bridge interruption after preserving the exact predecessor
            # must still select the same branch. It is not a new RX history.
            archive=root/('RemixDev-'+'2'*16);archive.mkdir()
            (archive/'superseded.bin').write_bytes(b'fixture retained UPG')
            expect(11)
            marker=root/'ZX300-Remix.request';marker.write_bytes(proof['request.txt'].encode());expect(11)
            marker.write_bytes(b'unfinished');expect(99)
            marker.write_bytes(proof['request.txt'].encode())
            (old/'result.txt').write_bytes(b'wrong');expect(99)
            (old/'result.txt').write_bytes(proof['result.txt'].encode())
            (root/'RXunknown').mkdir();expect(99)

    @unittest.skipUnless(os.getenv('SONY_ZX300_REFERENCE'),'local Sony reference')
    def test_one_sfx_packages_two_bound_branches(self):
        with tempfile.TemporaryDirectory(prefix='rx-combo-') as wd:
            root=Path(wd);archive=root/'payload.tar.gz'
            v='system/vendor/rockbox-zx300/firmware-verify.sh'
            data={v:(ROOT/'installer/native/device-verify.sh').read_bytes().replace(b'\r\n',b'\n')}
            data['system/vendor/rockbox-zx300/firmware-checksums.sha256']=(uw.native_recovery.sha(data[v])+'  /'+v+'\n').encode()
            files=[dict(path=n,before=None,after=uw.native_recovery.sha(d),size=len(d),mode=0o644) for n,d in data.items()]
            with tarfile.open(archive,'w:gz') as tar:
                for name,d in [('manifest.json',b'{}')]+[('payload/'+n,b) for n,b in data.items()]:
                    info=tarfile.TarInfo(name);info.size=len(d);info.mode=0o644;tar.addfile(info,io.BytesIO(d))
            spec=dict(target='0.5.10',device_sha256='b'*64,usb_serial_sha256='b'*64,native=[])
            for name,ident in [('upgrade','e'),('repair','f')]:
                p=self.profile();p['id']=ident*16;p['release']['prior']['id']=('1' if ident=='e' else '2')*16
                if name=='repair':p['release']['from']=spec['target']
                uw.native_recovery.build(p,archive,files,root/name)
                spec['native'].append(dict(package=root/name))
            report=uw.build(spec,os.environ['SONY_ZX300_REFERENCE'],os.environ['ZX300_TEST_CC'],
                            os.environ['ZX300_SCSI_TOOL'],root/'out')
            self.assertEqual(report['actions'],['upgrade','repair'])
            self.assertEqual(len(list((root/'out').glob('*.exe'))),1)
            self.assertFalse(report['release_ready'])
