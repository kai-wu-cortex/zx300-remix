"""Ordinary repair regressions reused by the retained platform suite."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
import test_source_lateboot_r3 as base
U=None
ORIGINAL=None
NEW='d'*40
POST='71eea3fa-3002-4048-bb11-9772496b6004'
class Repair(unittest.TestCase):
    def setUp(self):
        self.f=base.Fixture(U);self.addCleanup(self.f.close)
        self.archive=self.f.archive()
        self.work=self.f.root/'source-repair'
        self.installed=dict(self.f.installed)
        for index,row in enumerate(self.f.meta['rows']):
            self.installed[row['path']]=(self.f.work/'new'/str(index)).read_bytes()
        proof=json.loads((self.f.build/'build.json').read_bytes());proof['source_commit']=NEW
        (self.f.build/'build.json').write_bytes(U.canonical(proof))
        self.f.admit.return_value=dict(boot=base.LATER,transactions=21)
        self.f.proof.return_value=U.sha(self.f.fullhistory)
        self.d=Mock(spec=['raw','pull','shell'])
        self.d.raw.return_value=self.f.capture()
        self.d.shell.return_value='32768 4096 500000'
        self.d.pull.side_effect=lambda path,dest:dest.write_bytes(self.installed[path[1:]])

    def prepare(self):
        with patch.object(U,'source_head',return_value=NEW):
            return U.prepare(self.d,self.work,self.f.build,NEW,repair_after=self.archive)

    def test_real_prepare_load_and_locked_guards_without_fabricated_success(self):
        f=self.f;before={str(p.relative_to(f.work)):p.read_bytes() for p in f.work.rglob('*') if p.is_file()}
        meta=self.prepare();_,loaded=U.load_plan(None,self.work,f.previous)
        self.assertEqual(loaded,meta);self.assertEqual(meta['source_schema'],2)
        self.assertEqual(meta['repair_parent'],f.meta['id']);self.assertEqual(meta['layout'],'entry-v1')
        self.assertEqual(meta['lateboot_edges'][0]['stability'],'failed-observed')
        self.assertEqual(meta['sources'][-1]['admission'],'lateboot-repair-only')
        self.assertFalse((f.work/'result').exists());self.assertFalse((f.work/'apply-verified.json').exists())
        self.assertEqual(before,{str(p.relative_to(f.work)):p.read_bytes() for p in f.work.rglob('*') if p.is_file()})
        self.assertEqual(self.d.pull.call_count,7);self.assertEqual(self.d.raw.call_count,1)
        guard=U.apply_guards(self.d,f.previous,meta,False,self.work)
        self.assertIn(base.LATER,guard)
        self.assertIn(U.source_engine.PAN_IDLE,guard);self.assertIn(U.source_engine.CATALOG_IDLE,guard)
        self.assertIn('%s:%a:%u:%g:%h',guard)
        for row in f.meta['rows']:self.assertIn(row['after'],guard)
        engine=U.source_engine.generate(meta['id'],meta['rows'],guard,meta['pending'])
        self.assertIn(guard.encode(),engine)
        self.assertEqual(engine.count(b'SOURCE_COMMITTED'),1)

    def test_observed_boot_or_history_drift_stops_before_archive_creation(self):
        f=self.f
        for raw in [f.capture().replace(base.LATER.encode(),POST.encode()),
                    f.capture().replace(b'HISTORY-END\n',b'foreign\nHISTORY-END\n',1)]:
            self.d.raw.return_value=raw
            with self.assertRaises(ValueError):self.prepare()
            self.assertFalse(self.work.exists());self.d.pull.assert_not_called()

    def test_empty_observation_or_wrong_new_build_and_source_are_rejected(self):
        f=self.f
        with patch.object(U,'source_head',return_value=NEW):
            for kwargs in [dict(with_catalog=True),dict(with_pan=True),dict(verified=f.parent),dict(after_restore=f.parent)]:
                with self.assertRaises(ValueError):U.prepare(self.d,self.work,f.build,NEW,repair_after=self.archive,**kwargs)
        with patch.object(U,'source_head',side_effect=ValueError('dirty')):
            with self.assertRaises(ValueError):U.prepare(self.d,self.work,f.build,NEW,repair_after=self.archive)
        proof=json.loads((f.build/'build.json').read_bytes());proof['source_commit']='f'*40
        (f.build/'build.json').write_bytes(U.canonical(proof))
        with self.assertRaises(ValueError):self.prepare()
        self.assertFalse(self.work.exists());self.d.raw.assert_not_called();self.d.pull.assert_not_called()

    def test_old_success_forgery_and_new_backups_or_preflight_drift_are_rejected(self):
        f=self.f;self.prepare()
        for path in [self.work/'originals/0',self.work/'new/0',self.work/'repair-preflight.bin',self.archive/'original-device-receipt.bin']:
            raw=path.read_bytes();path.write_bytes(raw+b'x')
            with self.subTest(path=path.name),self.assertRaises(ValueError):U.load_plan(None,self.work,f.previous)
            path.write_bytes(raw)
        (f.work/'apply-verified.json').write_bytes(b'fake')
        with self.assertRaises(ValueError):U.load_plan(None,self.work,f.previous)

    def test_unknown_or_suppressed_repair_schema_cannot_pass_load(self):
        f=self.f;meta=self.prepare();path=self.work/'plan.json';good=path.read_bytes()
        variants=[]
        for key in ('lateboot_edges','source_schema','repair_parent','repair_preflight'):
            value=deepcopy(meta);del value[key];variants.append(value)
        value=deepcopy(meta);value['source_schema']=True;variants.append(value)
        value=deepcopy(meta);value['lateboot_edges']=[];variants.append(value)
        value=deepcopy(meta);value['lateboot_edges'][0]['stability']='verified';variants.append(value)
        value=deepcopy(meta);value['sources'][-1]['admission']='verified';variants.append(value)
        for value in variants:
            path.write_bytes(U.canonical(value))
            with self.assertRaises(ValueError):U.load_plan(None,self.work,f.previous)
        path.write_bytes(good)

    def test_cyclic_or_second_repair_anchor_rejected_before_recursive_loading(self):
        f=self.f
        repair=U.source_repair
        path=f.work/'plan.json';good=path.read_bytes()
        for key,value in [('source_schema',2),('repair_parent',f.meta['id']),
                          ('repair_preflight','0'*64),('lateboot_edges',[])]:
            changed=deepcopy(f.meta);changed[key]=value;path.write_bytes(U.canonical(changed))
            with patch.object(repair.observation,'verify_archive',side_effect=AssertionError('must reject before recursive load')):
                with self.assertRaisesRegex(ValueError,'second late-boot repair edge'):
                    repair.fields(U,self.archive,f.work,f.previous)
        path.write_bytes(good)

    def test_failed_pull_preserves_new_partial_and_never_retries_original(self):
        f=self.f
        self.d.pull.side_effect=ValueError('synthetic pull interruption')
        with self.assertRaises(ValueError):self.prepare()
        self.assertTrue(self.work.exists());self.assertFalse((self.work/'plan.json').exists())
        with self.assertRaises(ValueError):self.prepare()
        self.assertEqual(self.d.pull.call_count,1);self.assertFalse((f.work/'result').exists())

    def test_ordinary_continuation_carries_failed_parent_without_reclassifying_it(self):
        f=self.f;meta=self.prepare();guard=U.apply_guards(self.d,f.previous,meta,False,self.work)
        code=U.source_engine.generate(meta['id'],meta['rows'],guard,meta['pending'])
        req=U.canonical(dict(boot=meta['boot'],engine=U.sha(code)))
        receipt=base.raw_receipt(U,meta,POST);history=base.history(U,f.fullhistory,meta,receipt)
        proof=dict(phase='verified',id=meta['id'],parent=meta['parent'],source_commit=NEW,history=U.sha(history),
            installed=U.sha((self.work/'plan.json').read_bytes()),system_backup='explicit-skip')
        for name,data in {'apply.sh':code,'apply-requested':req,'apply-reboot':req,
            'apply-checked':U.sha((self.work/'plan.json').read_bytes()).encode(),'result':receipt,
            'apply-verified.json':U.canonical(proof)}.items():(self.work/name).write_bytes(data)
        for i,row in enumerate(meta['rows']):self.installed[row['path']]=(self.work/'new'/str(i)).read_bytes()
        new='e'*40;build=json.loads((f.build/'build.json').read_bytes());build['source_commit']=new
        (f.build/'build.json').write_bytes(U.canonical(build))
        self.f.admit.return_value=dict(boot=POST,transactions=21);self.f.proof.return_value=U.sha(history)
        nextwork=f.root/'source-after-repair'
        with patch.object(U,'source_head',return_value=new):U.prepare(self.d,nextwork,f.build,new,verified=self.work)
        _,nextmeta=U.load_plan(None,nextwork,f.previous)
        self.assertEqual(nextmeta['lateboot_edges'],meta['lateboot_edges'])
        self.assertEqual(nextmeta['lateboot_edges'][0]['stability'],'failed-observed')
        self.assertNotIn('repair_parent',nextmeta);self.assertNotIn('repair_preflight',nextmeta)
        self.assertFalse((f.work/'result').exists());self.assertFalse((f.work/'apply-verified.json').exists())

    def test_rollback_does_not_require_stale_preapply_boot_or_before_metadata(self):
        f=self.f;meta=self.prepare()
        rollback=U.apply_guards(self.d,f.previous,meta,True,self.work)
        self.assertNotIn('test "$($B cat /proc/sys/kernel/random/boot_id)" = '+base.LATER,rollback)
        self.assertNotIn('%s:%a:%u:%g:%h',rollback)
        self.assertIn(meta['sources'][-1]['result'],rollback)
        self.assertIn(b'SOURCE_ROLLED_BACK',U.source_engine.generate(meta['id'],meta['rows'],rollback,meta['pending'],rollback=True))
