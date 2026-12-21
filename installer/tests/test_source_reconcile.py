"""Independent restore evidence, using generated archives and no device I/O."""
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import test_source_verify as fixture
import source_reconcile as r
import source_reconcile_engine as engine
import source_upgrade as u
import source_verify as v
from portable_contract import canonical, sha


class Evidence(unittest.TestCase):
    def setUp(self):
        self.base=fixture.BootVerification('runTest');self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.previous=self.base.previous
        self.clean=dict(self.base.old)
        for p in v.ENTRY_PATHS[:-1]:self.clean[p]=b'accepted:'+p.encode()
        self.clean[v.PATHS[-1]]=fixture.checks(self.clean)
        self.rows=[]
        for p in v.ENTRY_PATHS:
            before=self.previous['files'][p]
            mode=r.MODES[r.PATHS.index(p)] if p in r.PATHS else (0o755 if p==v.ENTRY else before['mode'])
            self.rows.append(dict(path=p,before=before['sha256'],before_mode=before['mode'],
                before_size=before['size'],after=sha(self.clean[p]),mode=mode,size=len(self.clean[p])))
        self.old_history=b'/contents/ZX300-existing\ndirectory\n'
        self.previous['profile']['history_sha256']=sha(self.old_history)
        state='/data/zx300-remix-source-'+'8'*16
        self.history=b''.join(sorted(self.old_history.splitlines(keepends=True)+[
            (state+'\n').encode(),b'directory\n',('6'*64+'  '+state+'/pending\n').encode(),
            ('4'*64+'  '+state+'/result\n').encode()]))
        self.parent=dict(id='8'*16,folder='accepted',plan='7'*64,history=sha(self.history),
            pending='6'*64,result='4'*64,engine='3'*64,rows=self.rows)
        self.sources=[self.parent]
        self.checks=self.clean[v.PATHS[-1]]
        self.before={p:b'current-drift:'+p.encode() for p in r.PATHS}
        inventory=r.table(self.checks)
        inventory.update({p:sha(b) for p,b in self.before.items()})
        self.observed=dict(schema=r.OBS,read_only=True,boot=fixture.BEFORE,
            rows=[dict(path=p,sha256=sha(self.before[p]),size=len(self.before[p]),
                mode=0o600 if i==2 else 0o755,uid=0,links=1) for i,p in enumerate(r.PATHS)],
            inventory=inventory,helpers_absent=list(v.CATALOG_HELPERS))
        self.plan=r.make_plan('9'*16,'a'*64,fixture.BEFORE,self.previous,self.sources,
            self.observed,self.checks,self.history)
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.work=Path(temp.name).resolve()/'restored';self.work.mkdir()
        self.write_archive()

    def write_archive(self):
        plan=self.plan
        after=deepcopy(self.observed)
        after.update(boot=fixture.AFTER,inventory=r.table(self.checks),system_read_only=True,
            sony_ui_running=True,launcher_sha256=plan['rows'][3]['after'],checks_sha256=sha(self.checks),
            transaction=dict(state='committed',engine_id=sha(json.dumps(plan['rows'],sort_keys=True).encode()),
                pending=sha(r.pending(plan)),backups=[x['before'] for x in plan['rows']]))
        for row,change in zip(after['rows'],plan['rows']):
            row.update(sha256=change['after'],mode=change['mode'],size=change['size'])
        guards=r.admission_guards(plan,self.previous,self.sources,self.checks)
        code=engine.generate(plan['id'],plan['rows'],guards,sha(r.pending(plan)),sha(self.checks))
        request=canonical(dict(boot=plan['boot'],engine=sha(code)))
        result=('ZXR-R1\n'+plan['id']+'\n'+sha(canonical(plan))+'\n'+plan['challenge']+'\n'+
                sha(self.checks)+'\n'+after['boot']+'\n').encode()
        state=r.paths(plan['id'])[1]
        history=b''.join(sorted(self.history.splitlines(keepends=True)+[(state+'\n').encode(),b'directory\n',
            (sha(r.pending(plan))+'  '+state+'/pending\n').encode(),(sha(result)+'  '+state+'/result\n').encode()]))
        proof=dict(schema='ZXR-VERIFIED1',phase='verified',id=plan['id'],installed=sha(canonical(plan)),
            history=sha(history),result=sha(result),observation=sha(canonical(after)),request=sha(request),
            system_backup='explicit-skip')
        files={'plan.json':canonical(plan),'observation.json':canonical(self.observed),'checks.before':self.checks,
            'history-before':self.history,'apply.sh':code,'apply-requested':request,'apply-reboot':request,
            'pending':r.pending(plan),'result':result,'after-observation.json':canonical(after),
            'history-after':history,'restore-verified.json':canonical(proof)}
        for name,data in files.items():(self.work/name).write_bytes(data)
        for name in ('originals','new'):
            folder=self.work/name;folder.mkdir(exist_ok=True)
            for i,p in enumerate(r.PATHS):
                (folder/str(i)).write_bytes(self.before[p] if name=='originals' else self.clean[p])

    def verify(self):return r.verify_archive(self.work,self.previous,self.sources)

    def test_inventory_accepts_literal_plus_but_rejects_ambiguous_paths(self):
        names=('contents/.wiliwili-zx300/lib/libstdc++.so.6',
               'contents/.wiliwili-zx300/licenses/debian/libtheora0_1.1.1+dfsg.1-15ubuntu2_armhf.deb.copyright')
        data=''.join('a'*64+'  /'+p+'\n' for p in names).encode()
        self.assertEqual(r.table(data),{p:'a'*64 for p in names})
        for path in ('contents//a','contents/./a','contents/../a','contents/a/',
                     'contents/a b','contents/$(id)','contents/a;true','contents/a\\b'):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):r.table(('a'*64+'  /'+path+'\n').encode())
        for bad in (data+data.splitlines(keepends=True)[0],data.replace(b'  /',b' */'),
                    data.replace(b'\n',b'\r\n'),data.replace(b'aaaaaaaa',b'gggggggg'),data[:-1]):
            with self.assertRaises(ValueError):r.table(bad)

    def test_complete_independent_result_and_permissions(self):
        link=self.verify()
        self.assertEqual(link['anchor_id'],self.parent['id'])
        self.assertEqual(link['rows'][2]['before_mode'],0o600)
        self.assertEqual(link['rows'][2]['mode'],0o644)
        self.assertEqual(r.without_history((self.work/'history-after').read_bytes(),link),self.history)
        probes=list(r.checks([link]))
        self.assertTrue(all(len(p.encode())<3600 for p in probes))
        self.assertIn('600:0:1:', '\n'.join(probes))
        self.assertIn('restore_dirs=', '\n'.join(probes))
        self.assertNotIn('source-'+link['id'],'\n'.join(probes))

    def test_corrupted_or_unfinished_proofs_rejected(self):
        for name in ('plan.json','pending','apply.sh','apply-requested','apply-reboot','result',
                     'restore-verified.json','history-before','history-after','checks.before','new/0','originals/2'):
            with self.subTest(name=name):
                path=self.work/name;old=path.read_bytes();path.write_bytes(old+b'x')
                with self.assertRaises((ValueError,UnicodeError)):self.verify()
                path.write_bytes(old)
        path=self.work/'result';data=path.read_bytes();path.unlink()
        with self.assertRaisesRegex(ValueError,'Incomplete'):self.verify()
        path.write_bytes(data)
        (self.work/'rollback-requested').write_text('unfinished')
        with self.assertRaisesRegex(ValueError,'unexpected'):self.verify()

    def test_after_boot_inventory_and_transaction_are_independent(self):
        path=self.work/'after-observation.json';good=json.loads(path.read_bytes())
        mutations=[dict(boot=fixture.BEFORE),dict(system_read_only=False),dict(sony_ui_running=False),
                   dict(launcher_sha256='a'*64),dict(checks_sha256='a'*64),
                   dict(transaction=dict(good['transaction'],state='prepared')),
                   dict(transaction=dict(good['transaction'],backups=['a'*64]*4))]
        for change in mutations:
            with self.subTest(change=change):
                path.write_bytes(canonical(dict(good,**change)))
                with self.assertRaises(ValueError):self.verify()
        path.write_bytes(canonical(good))
        self.verify()

    def test_fixed_paths_observed_before_and_exact_baseline_after(self):
        for key,value in [('before','f'*64),('after','f'*64),('before_mode',0o644),('size',999)]:
            bad=deepcopy(self.plan);bad['rows'][2][key]=value
            with self.assertRaises(ValueError):
                r.validate_plan(bad,self.previous,self.sources,self.observed,self.checks,self.history)
        foreign=deepcopy(self.observed);foreign['inventory']['system/foreign']='a'*64
        extra=deepcopy(self.observed)
        other=next(p for p in extra['inventory'] if p not in r.PATHS)
        extra['inventory'][other]='f'*64
        swapped=deepcopy(self.observed);swapped['rows'][0],swapped['rows'][1]=swapped['rows'][1],swapped['rows'][0]
        hardlink=deepcopy(self.observed);hardlink['rows'][0]['links']=2
        helper=deepcopy(self.observed);helper['helpers_absent']=[]
        for bad in (foreign,extra,swapped,hardlink,helper):
            with self.assertRaises(ValueError):
                r.make_plan('9'*16,'a'*64,fixture.BEFORE,self.previous,self.sources,bad,self.checks,self.history)

    def test_guards_pin_all_unchanged_files_and_allow_mixed_rollback(self):
        apply=r.admission_guards(self.plan,self.previous,self.sources,self.checks)
        rollback=r.admission_guards(self.plan,self.previous,self.sources,self.checks,rollback=True)
        self.assertIn('TX='+r.paths(self.plan['id'])[1],apply)
        self.assertIn(fixture.BEFORE,apply);self.assertNotIn(fixture.BEFORE,rollback)
        self.assertIn(sha(self.checks),apply)
        self.assertIn('$B awk',apply)
        self.assertIn('600:0:1:',apply);self.assertNotIn('600:0:1:',rollback)
        self.assertIn(v.CATALOG_HELPERS[0],apply)

    def test_history_and_successors_preserve_edge_and_reject_foreign_records(self):
        link=self.verify();raw=(self.work/'history-after').read_bytes()
        self.assertEqual(u.source_history(raw,sha(self.old_history),self.sources,None,restores=[link]),sha(raw))
        meta=dict(id='b'*16,sources=self.sources,restores=[link])
        self.assertEqual(r.linked(meta),[link])
        newstate=u.paths(meta['id'])[1]
        future_raw=b''.join(sorted(raw.splitlines(keepends=True)+[(newstate+'\n').encode(),b'directory\n',
            ('c'*64+'  '+newstate+'/pending\n').encode(),('d'*64+'  '+newstate+'/result\n').encode()]))
        successor=dict(id=meta['id'],pending='c'*64,result='d'*64,history=sha(future_raw),restores=[link])
        self.assertEqual(u.source_history(future_raw,sha(self.old_history),self.sources+[successor],None,
            restores=[link]),sha(future_raw))
        with self.assertRaises(ValueError):r.linked(dict(id='e'*16,sources=self.sources+[successor]))
        for changed in (raw+b'/data/zx300-remix-foreign\ndirectory\n',raw.replace(b'ZX300-existing',b'ZX300-mutated')):
            with self.assertRaises(ValueError):u.source_history(changed,sha(self.old_history),self.sources,None,restores=[link])
        # Even updating the outer snapshot digest must not conceal an unrelated edit.
        forged=dict(link,history=sha(raw+b'foreign\n'))
        with self.assertRaises(ValueError):r.without_history(raw+b'foreign\n',forged)

    def test_host_folder_and_boot_verifier_enumerate_restores(self):
        link=self.verify();meta=dict(id='b'*16,sources=self.sources,restores=[link])
        source_dirs='\n'.join(u.paths(self.parent['id'])[1:])
        restore_dirs='\n'.join(r.paths(link['id'])[1:])
        device=Mock();device.shell.side_effect=[source_dirs,restore_dirs]
        u.source_folders(device,meta)
        device.shell.side_effect=[source_dirs,restore_dirs+'\n/data/zx300-remix-restore-'+'f'*16]
        with self.assertRaisesRegex(ValueError,'unknown restoration'):u.source_folders(device,meta)
        code=v.generate('b'*16,fixture.COMMIT,self.previous,v.ENTRY_PATHS,fixture.AFTER,fixture.CHALLENGE,
                        self.sources,restores=[link]).decode()
        self.assertIn(r.paths(link['id'])[1]+'/result',code)
        self.assertIn('600:0:1:',code)

    @unittest.skipUnless(fixture.SH, 'requires a local shell')
    def test_generated_restore_probes_reject_extra_directory_and_backup_change(self):
        link=self.verify()
        root=self.work.parent/'probe';root.mkdir()
        _,private,tx=r.paths(link['id'])
        materials={private+'/pending':r.pending(self.plan),private+'/result':(self.work/'result').read_bytes(),
            tx+'/state':b'committed\n',tx+'/engine-id':
                (sha(json.dumps(link['rows'],sort_keys=True).encode())+'\n').encode()}
        materials.update({tx+'/backup/'+str(i):self.before[p] for i,p in enumerate(r.PATHS)})
        for name,data in materials.items():
            dest=root/'device'/name[1:];dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
        script='''set -eu
bb() {
 if test "$1" = stat; then
  test "$2" = -c && test "$3" = %a:%u:%h:%s
  mode=755
  case "$4" in */backup/2) mode=600;; esac
  printf '%s:0:1:%s\\n' "$mode" "$(stat -c %s "$4")"
 else command "$@"; fi
}
B=bb
'''+ '\n'.join(r.checks([link]))
        script=re.sub(r'(?<![\w.$/-])/(system|data)\b',r'./device/\1',script)
        def run():
            return subprocess.run([fixture.SH,'-s'],cwd=root,input=script,text=True,
                                  capture_output=True,timeout=20)
        result=run();self.assertEqual(result.returncode,0,result.stderr)
        foreign=root/'device/data/zx300-remix-restore-ffffffffffffffff';foreign.mkdir()
        self.assertNotEqual(run().returncode,0);foreign.rmdir()
        backup=root/'device'/tx[1:]/'backup/2';backup.write_bytes(b'foreign')
        self.assertNotEqual(run().returncode,0)

    def test_archive_foreign_files_and_profile_mismatch_rejected(self):
        (self.work/'new'/'4').write_bytes(b'foreign')
        with self.assertRaises(ValueError):self.verify()
        (self.work/'new'/'4').unlink()
        other=deepcopy(self.previous);other['profile']['device_sha256']='f'*64
        with self.assertRaises(ValueError):r.verify_archive(self.work,other,self.sources)
        bad=deepcopy(self.sources);bad[-1]['result']='f'*64
        with self.assertRaises(ValueError):r.verify_archive(self.work,self.previous,bad)

    def test_prepare_load_and_successor_require_completed_restore_archive(self):
        blob=bytearray(64);blob[:6]=b'\x7fELF\x01\x01';blob[18]=40;blob[37]=4
        arm=bytes(blob)
        inputs=[arm,arm,b'ZX300NativeCloud.qml visibleArtRows',
                arm+b'ZRAM_BOOT disabled-by-build RUST_LITE_PRESSURE',
                b'#!/bin/sh\nexec sony-cloud-body.js\n']
        build=self.work.parent/'build';build.mkdir()
        proof=dict(source_commit=fixture.COMMIT)
        for path,data in zip(v.ENTRY_PATHS,inputs):
            (build/Path(path).name).write_bytes(data)
            proof[Path(path).name]=dict(bytes=len(data),sha256=sha(data))
        (build/'build.json').write_bytes(canonical(proof))
        device=Mock()
        device.shell.return_value='32768 4096 500000'
        device.pull.side_effect=lambda name,out:out.write_bytes(self.clean[name[1:]])
        target=self.work.parent/'successor'
        with patch.object(u,'original',return_value=self.previous), \
             patch.object(u,'source_head',return_value=fixture.COMMIT), \
             patch.object(u,'source_entry',return_value=inputs[4]), \
             patch.object(u,'verified_parent',return_value=(self.sources,None)), \
             patch.object(u,'source_folders'), \
             patch.object(u,'link_proof',return_value=sha((self.work/'history-after').read_bytes())), \
             patch.object(u,'admit_before',return_value=dict(boot=fixture.AFTER,transactions=21)):
            u.prepare(device,target,build,fixture.COMMIT,verified=self.work.parent/'accepted',after_restore=self.work)
            _,meta=u.load_plan(device,target)
            self.assertEqual(meta['restores'],[self.verify()])
            self.assertEqual(meta['rows'][2]['before_mode'],0o644)
            self.assertIn(r.paths(self.plan['id'])[1].encode(),(target/'new'/'5').read_bytes())
            # A later source archive inherits the same link; deleting it fails
            # before regeneration can silently produce a legacy verifier.
            later=deepcopy(meta)
            inherited=dict(self.parent,restores=meta['restores'])
            later['sources']=[inherited];later.pop('restores')
            with self.assertRaises(ValueError):u.payload(self.previous,later,inputs)
            result=self.work/'result';original=result.read_bytes();result.unlink()
            with self.assertRaises(ValueError):u.load_plan(device,target)
            result.write_bytes(original)
            _,again=u.load_plan(device,target)
            self.assertEqual(again,meta)


if __name__=='__main__':unittest.main()
