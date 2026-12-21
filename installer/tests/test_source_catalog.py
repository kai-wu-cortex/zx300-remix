"""Catalog helper additions through the real source transaction, on fake files only."""
from copy import deepcopy
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import test_source_engine as engine_fixture
import test_source_verify as verify_fixture
import source_engine as engine
import source_upgrade as upgrade
import source_verify as verify
from portable_contract import canonical, sha


class Plans(unittest.TestCase):
    def setUp(self):
        self.base = verify_fixture.BootVerification('runTest')
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.previous = self.base.previous
        self.previous['files'][verify.ENTRY]['mode'] = 0o755
        pin = patch.object(verify_fixture.portable_upgrade.contract, 'INVENTORY', sha(canonical(self.previous['files'])))
        pin.start()
        self.addCleanup(pin.stop)
        self.link = dict(id='8'*16,folder='old',pending='6'*64,result='4'*64,engine='3'*64,
                         rows=[dict(path=p,before=sha(self.base.old[p]),after=sha(self.base.old[p]),
                                    before_mode=self.previous['files'][p]['mode'],
                                    before_size=len(self.base.old[p]),mode=self.previous['files'][p]['mode'],
                                    size=len(self.base.old[p])) for p in verify.PATHS])
        self.meta = dict(id=verify_fixture.ID,commit=verify_fixture.COMMIT,challenge=verify_fixture.CHALLENGE,
                         boot=verify_fixture.BEFORE,layout='entry-catalog-v1',sources=[self.link])
        blob = bytearray(64)
        blob[:6]=b'\x7fELF\x01\x01'
        blob[18]=40
        blob[37]=4
        blob=bytes(blob)
        self.inputs = [blob,blob,b'ZX300NativeCloud.qml visibleArtRows ZX300SonyPlaybackSession',
                       blob+b'ZRAM_BOOT disabled-by-build RUST_LITE_PRESSURE sony-catalog/ '
                            b'sony-stream-catalog-reader sony-catalog-indexer',
                       b'#!/bin/sh\nexec sony-cloud-body.js\n',
                       blob+b'/dev/fuse\0/contents/MUSIC/ZXStream-XXXXXX\0ready %s/%s %u\n\0draining %u %u\n\0',
                       blob+b'CATALOG_START\0CATALOG_SCANNER_READY\0MediaScanner8ScanFileE GetIdByFilePathE\0'
                            b'getsockopt\0/proc/self/mounts\0']

    def test_opt_in_complete_pair_and_strict_absent_rows(self):
        self.assertEqual(upgrade.plan_paths(self.meta),verify.ENTRY_CATALOG_PATHS)
        with self.assertRaises(ValueError):
            upgrade.plan_paths(dict(layout='entry-catalog-v1'))
        with self.assertRaises(ValueError):
            upgrade.prepare(None,None,None,verify_fixture.COMMIT,with_catalog=True)
        assets,pending,rows=upgrade.payload(self.previous,self.meta,self.inputs)
        self.assertEqual(len(rows),9)
        for index in (5,6):
            self.assertEqual((rows[index]['before'],rows[index]['before_size'],rows[index]['before_mode']), (None,0,0))
            self.assertEqual(rows[index]['mode'],0o755)
        for bad in (rows[:5]+rows[6:],rows[:5]+rows[5:7][::-1]+rows[7:],
                    [dict(rows[0],before=None,before_size=0,before_mode=0)]+rows[1:],
                    rows[:5]+[dict(rows[5],before_size=1)]+rows[6:],
                    rows[:5]+[dict(rows[5],before_mode=False)]+rows[6:],
                    rows[:5]+[dict(rows[5],mode=0o644)]+rows[6:]):
            with self.assertRaises(ValueError):
                engine.generate(self.meta['id'],bad,'true',sha(pending))
        code=engine.generate(self.meta['id'],rows,'true',sha(pending)).decode()
        self.assertIn('backup/5.absent',code)
        self.assertIn('absent /'+verify.CATALOG_HELPERS[0],code)
        self.assertIn(engine.CATALOG_IDLE,code)
        self.assertEqual(assets[verify.PATHS[-1]].count(verify.CATALOG_HELPERS[0].encode()),1)
        with self.assertRaises(ValueError):
            upgrade.payload(self.previous,self.meta,self.inputs[:5]+[b'wrong',self.inputs[6]])
        with self.assertRaises(ValueError):
            upgrade.payload(self.previous,self.meta,self.inputs[:3]+[self.inputs[3].replace(b'sony-catalog/',b'')]+self.inputs[4:])
        for bad in (self.inputs[:5]+self.inputs[5:7][::-1],
                    self.inputs[:5]+[self.inputs[0],self.inputs[6]],
                    self.inputs[:6]+[self.inputs[0]],
                    self.inputs[:5]+[self.inputs[5].replace(b'/contents/MUSIC/ZXStream-XXXXXX',b'/tmp/stream'),self.inputs[6]]):
            with self.assertRaises(ValueError):upgrade.payload(self.previous,self.meta,bad)
        with self.assertRaises(ValueError):
            upgrade.payload(self.previous,dict(self.meta,layout='entry-v1'),self.inputs[:5])

    def test_predecessor_continuity_and_second_upgrade_backups(self):
        assets,pending,rows=upgrade.payload(self.previous,self.meta,self.inputs)
        new=dict(id=self.meta['id'],rows=rows,pending=sha(pending),result='4'*64,engine='3'*64)
        meta=dict(self.meta,id='9'*16,sources=[self.link,new])
        later,_,updated=upgrade.payload(self.previous,meta,self.inputs)
        for index in (5,6):
            self.assertEqual(updated[index]['before'],rows[index]['after'])
            self.assertEqual(updated[index]['before_mode'],0o755)
        for mutate in ('before','missing','mode'):
            bad=deepcopy(meta)
            row=bad['sources'][-1]['rows'][5]
            if mutate=='before':row['before']='f'*64
            elif mutate=='missing':row['before_size']=1
            else:row['before_mode']=0o755
            with self.assertRaises(ValueError):upgrade.predecessor_files(self.previous,bad)
        scripts=list(upgrade.source_checks([new]))
        self.assertTrue(all(len(s.encode('ascii'))<=3600 for s in scripts))
        for index in (5,6):
            self.assertIn(sha(verify.absent_backup(new['id'],index,rows[index]['path'])),'\n'.join(scripts))
        app=dict(meta,layout='entry-v1')
        app_assets,_,_=upgrade.payload(self.previous,app,self.inputs[:5])
        self.assertIn(rows[5]['after'].encode(),app_assets[verify.PATHS[-1]])
        self.assertIn(b'.absent',app_assets[verify.PATHS[-2]])

    def test_host_prepare_records_absence_without_pulling_missing_files(self):
        device=Mock()
        installed=dict(self.base.old)
        device.pull.side_effect=lambda name,out:out.write_bytes(installed[name[1:]])
        device.shell.side_effect=lambda cmd,*_: 'idle' if 'pan_name' in cmd else '32768 4096 500000'
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(upgrade,'original',return_value=self.previous), \
             patch.object(upgrade,'source_head',return_value=verify_fixture.COMMIT), \
             patch.object(upgrade,'source_entry',return_value=self.inputs[4]), \
             patch.object(upgrade,'source_folders'),patch.object(upgrade,'link_proof',return_value='8'*64), \
             patch.object(upgrade,'verified_parent',return_value=([self.link],None)), \
             patch.object(upgrade,'admit_before',return_value=dict(boot=verify_fixture.BEFORE,transactions=21)):
            root=Path(temp).resolve()
            build=root/'build';build.mkdir()
            proof=dict(source_commit=verify_fixture.COMMIT)
            for name,data in zip(verify.ENTRY_CATALOG_PATHS,self.inputs):
                (build/Path(name).name).write_bytes(data)
                proof[Path(name).name]=dict(bytes=len(data),sha256=sha(data))
            (build/'build.json').write_bytes(canonical(proof))
            work=root/'new'
            upgrade.prepare(device,work,build,verify_fixture.COMMIT,verified=root/'old',with_catalog=True)
            _,meta=upgrade.load_plan(device,work)
            pulled=[x.args[0] for x in device.pull.call_args_list]
            self.assertEqual(len(pulled),7)
            for i in (5,6):
                self.assertNotIn('/'+meta['rows'][i]['path'],pulled)
                marker=work/'originals'/(str(i)+'.absent')
                self.assertEqual(marker.read_bytes(),verify.absent_backup(meta['id'],i,meta['rows'][i]['path']))
            marker.write_bytes(b'wrong')
            with self.assertRaises(ValueError):upgrade.check_artifacts(work,self.previous,meta)

    def test_host_activation_and_rollback_verify_absence_evidence(self):
        _,pending,rows=upgrade.payload(self.previous,self.meta,self.inputs)
        meta=dict(self.meta,rows=rows,pending=sha(pending))
        _,state,tx=upgrade.paths(meta['id'])
        digests={state+'/pending':meta['pending'],tx+'/state':sha(b'committed\n')}
        for i,row in enumerate(rows):
            digests['/'+row['path']]=row['after']
            backup=tx+'/backup/'+str(i)
            if row['before'] is None:
                digests[backup+'.absent']=sha(verify.absent_backup(meta['id'],i,row['path']))
            else:digests[backup]=row['before']
        device=Mock();device.digest.side_effect=lambda p:digests[p]
        with tempfile.TemporaryDirectory() as temp:
            work=Path(temp);(work/'plan.json').write_bytes(canonical(meta))
            upgrade.activation_checks(device,work,meta,False)
            self.assertTrue((work/'apply-checked').exists())
            for row in rows:
                if row['before'] is None:del digests['/'+row['path']]
                else:digests['/'+row['path']]=row['before']
            upgrade.activation_checks(device,work,meta,True)
            self.assertTrue((work/'rollback-checked').exists())
            digests[tx+'/backup/5.absent']='f'*64
            with self.assertRaises(ValueError):upgrade.activation_checks(device,work,meta,True)

    @unittest.skipUnless(verify_fixture.SH,'requires a POSIX shell')
    def test_new_boot_receipt_requires_exact_additions_and_absence_proof(self):
        link=self.link
        old_tx=verify.BASE+'source-'+link['id']+'/'
        old_state='data/zx300-remix-source-'+link['id']+'/'
        records={old_tx+'state':b'committed\n',old_tx+'engine-id':b'engine\n',
                 old_state+'pending':b'pending',old_state+'result':b'result'}
        for i,r in enumerate(link['rows']):records[old_tx+'backup/'+str(i)]=self.base.old[r['path']]
        link.update(pending=sha(b'pending'),result=sha(b'result'),engine=sha(b'engine\n'))
        assets,pending,rows=upgrade.payload(self.previous,self.meta,self.inputs)
        content=dict(self.base.old);content.update(assets)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            def put(path,data):
                p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
            def run(ok):
                p=subprocess.run([verify_fixture.SH,'run.sh'],cwd=root,capture_output=True,timeout=20)
                self.assertEqual(p.returncode==0,ok,p.stderr)
                if not ok:self.assertFalse((root/verify_fixture.STATE/'result').exists())
            def table(data):
                put(verify.PATHS[-1],data)
                put(verify_fixture.STATE+'pending',('ZXS1\n%s\n%s\n%s\n%s\n' %
                    (self.meta['id'],self.meta['commit'],self.meta['challenge'],sha(data))).encode())
            (root/verify_fixture.RX/'backup').mkdir(parents=True)
            for p,b in {**self.base.records(),**records,**content}.items():put(p,b)
            put('emmc@bootimg',verify_fixture.BOOT)
            put('tmp/zx300-launcher.pid',b'1234\n')
            put('proc/cmdline',b'icx_pm_helper.icx_modelid=0x23000004\n')
            put('proc/mounts',b'/emmc@android /system ext4 ro,nodev 0 0\n/emmc@contents /contents vfat rw,nodev 0 0\n')
            put('proc/sys/kernel/random/boot_id',(verify_fixture.AFTER+'\n').encode())
            put(verify_fixture.TX+'state',b'committed\n')
            for i,row in enumerate(rows):
                if row['before'] is None:
                    put(verify_fixture.TX+'backup/'+str(i)+'.absent',verify.absent_backup(self.meta['id'],i,row['path']))
                else:put(verify_fixture.TX+'backup/'+str(i),self.base.old[row['path']])
            body=assets[verify.PATHS[-2]].decode().replace('B=/system/xbin/busybox',verify_fixture.FIXTURE).replace('/bin/nvpflag','nvpflag')
            for prefix in ('/proc/','/tmp/','/emmc@bootimg','=/system/','=/data/','=/contents/',
                           'check "/system/','check "/data/','test ! -e "/system/','test ! -L "/system/'):
                body=body.replace(prefix,prefix.replace('/','./',1))
            body=body.replace('do regular "$path"','do regular ".$path"')
            put('run.sh',body.encode())
            good=assets[verify.PATHS[-1]]
            table(good)
            marker=verify_fixture.TX+'backup/5.absent'
            put(marker,b'corrupt');run(False)
            put(marker,verify.absent_backup(self.meta['id'],5,verify.CATALOG_HELPERS[0]))
            for label,changed in (
                ('missing helper',{k:v for k,v in content.items() if k!=verify.CATALOG_HELPERS[0]}),
                ('unplanned addition',dict(content,**{verify.BASE+'network/foreign':b'foreign'})),
                ('removed old path',{k:v for k,v in content.items() if k!=verify.BASE+'network/state'}),
                ('changed untouched',dict(content,**{verify.BASE+'network/state':b'changed'}))):
                with self.subTest(case=label):table(verify_fixture.checks(changed));run(False)
            extra=(sha(content[verify.CATALOG_HELPERS[0]])+'  /'+verify.CATALOG_HELPERS[0]+'\n').encode()
            table(good+extra);run(False)
            table(good);run(True)
            receipt=(root/verify_fixture.STATE/'result').read_bytes()
            self.assertTrue(receipt.startswith(('ZXS-R1\n'+self.meta['id']+'\n').encode()))
            run(True)
            self.assertEqual((root/verify_fixture.STATE/'result').read_bytes(),receipt)


@unittest.skipUnless(engine_fixture.SHELL and Path(engine_fixture.SHELL).exists(),'requires bash')
class Engine(unittest.TestCase):
    def setUp(self):
        self.f=engine_fixture.Fixture('runTest')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        row=dict(engine_fixture.ROWS[0],path=verify.ENTRY,before_mode=0o755,mode=0o755)
        additions=[dict(path=p,before=None,before_mode=0,before_size=0,
                        after=sha(b'after'),mode=0o755,size=5) for p in verify.CATALOG_HELPERS]
        self.f.rows=engine_fixture.ROWS[:4]+[row]+additions+engine_fixture.ROWS[-2:]
        for r in self.f.rows:
            p=self.f.stage/'new'/r['path'];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'after')
            if r['path']==verify.ENTRY:(self.f.device/r['path']).write_bytes(b'before')
        bb=engine_fixture.BB.replace('client|client-audio)', 'client|client-audio|sony-stream-catalog-reader|sony-catalog-indexer)')
        bb=bb.replace('*/network/client|', '*/network/sony-*|*/sony-cloud-entry.sh|*/backup/4|*/backup/5|*/backup/6|*/network/client|')
        bb=bb.replace('case "$3" in\n', 'case "$3" in\n      */backup/*.absent) printf \'%s:600:0:1\\n\' "$(stat -c %s "$3")"; return;;\n')
        bb=bb.replace('cp|chmod|','rm|cp|chmod|')
        bb=bb.replace('if test -e fail-pan', 'if test -e fail-helper && test "$2" = ./device/'+verify.CATALOG_HELPERS[1]+'; then\n'
                      '    command mv fail-helper fault-exercised; return 84\n   fi\n   if test -e fail-pan')
        pin=patch.object(engine_fixture,'BB',bb);pin.start();self.addCleanup(pin.stop)
        (self.f.root/'pan-layout').touch()

    def assert_restored(self):
        for r in self.f.rows:
            p=self.f.device/r['path']
            if r['before'] is None:self.assertFalse(p.exists())
            else:self.assertEqual(p.read_bytes(),b'before')
        self.assertIn(' ext4 ro,',self.f.mounts.read_text())
        self.assertFalse(self.f.saved.exists())

    def test_commit_and_rollback_only_new_helpers(self):
        result=self.f.execute()
        self.assertEqual(result.returncode,0,result.stderr)
        for i in (5,6):
            self.assertEqual((self.f.tx/'backup'/(str(i)+'.absent')).read_bytes(),
                             verify.absent_backup(engine_fixture.IDENT,i,self.f.rows[i]['path']))
            self.assertFalse((self.f.tx/'backup'/str(i)).exists())
        unrelated=self.f.device/verify.BASE/'network/unrelated';unrelated.write_bytes(b'keep')
        result=self.f.execute(rollback=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assert_restored()
        self.assertEqual(unrelated.read_bytes(),b'keep')

    def test_second_helper_write_failure_restores_all(self):
        (self.f.root/'fail-helper').touch()
        result=self.f.execute()
        self.assertNotEqual(result.returncode,0)
        self.assertTrue((self.f.root/'fault-exercised').exists(),result.stderr)
        self.assertEqual((self.f.tx/'state').read_text().strip(),'rolled-back',result.stderr)
        self.assert_restored()

    def test_corrupted_absence_evidence_blocks_rollback(self):
        result=self.f.execute();self.assertEqual(result.returncode,0,result.stderr)
        (self.f.tx/'backup/5.absent').write_bytes(b'wrong')
        result=self.f.execute(rollback=True)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual((self.f.tx/'state').read_text().strip(),'committed')
        for r in self.f.rows:self.assertEqual((self.f.device/r['path']).read_bytes(),b'after')

    def test_foreign_new_destination_is_never_overwritten_or_deleted(self):
        target=self.f.device/verify.CATALOG_HELPERS[0]
        target.write_bytes(b'foreign')
        result=self.f.execute();self.assertNotEqual(result.returncode,0)
        self.assertFalse(self.f.tx.exists())
        self.assertEqual(target.read_bytes(),b'foreign')
        target.unlink()
        result=self.f.execute();self.assertEqual(result.returncode,0,result.stderr)
        target.write_bytes(b'foreign')
        result=self.f.execute(rollback=True);self.assertNotEqual(result.returncode,0)
        self.assertEqual(target.read_bytes(),b'foreign')
        self.assertEqual((self.f.device/verify.PATHS[0]).read_bytes(),b'after')


if __name__=='__main__':unittest.main()
