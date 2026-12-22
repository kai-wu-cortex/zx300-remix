"""Synthetic offline integration for the explicit one-plugin transition."""
from copy import deepcopy
import json
import inspect
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock,patch

HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from test_runtime import CONFIG,source_module
OVER=CONFIG.overlay
import test_source_repair as old
import test_source_lateboot_r3 as base
TREE='e'*40
U=None


def elf(extra=b''):
    """A structurally linked fixture, never an executable/device artifact."""
    names=b'\0libQt5Core.so.5\0libc.so.6\0qt_plugin_instance\0qt_plugin_query_metadata\0'
    string_offset=128;sym_offset=(string_offset+len(names)+3)&~3;dynamic_offset=sym_offset+48
    needed=[names.index(b'libQt5Core'),names.index(b'libc')]
    entries=[(1,n) for n in needed]+[(5,string_offset),(6,sym_offset),(10,len(names)),(11,16),(0,0)]
    shoff=(dynamic_offset+len(entries)*8+3)&~3;size=shoff+5*40+len(extra)
    b=bytearray(size);b[:16]=b'\x7fELF\x01\x01\x01'+b'\0'*9
    struct.pack_into('<HHIIIIIHHHHHH',b,16,3,40,1,0,52,shoff,0x05000400,52,32,2,40,5,0)
    struct.pack_into('<IIIIIIII',b,52,1,0,0,0,size,size,5,4096)
    struct.pack_into('<IIIIIIII',b,84,2,dynamic_offset,dynamic_offset,0,len(entries)*8,len(entries)*8,6,4)
    b[string_offset:string_offset+len(names)]=names
    for i,name in enumerate((b'qt_plugin_instance',b'qt_plugin_query_metadata'),1):
        struct.pack_into('<IIIBBH',b,sym_offset+16*i,names.index(name),1,4,0x12,0,4)
    for i,(tag,value) in enumerate(entries):struct.pack_into('<II',b,dynamic_offset+8*i,tag,value)
    sections=[(0,0,0,0,0,0,0,0,0,0),(0,3,2,string_offset,string_offset,len(names),0,0,1,0),
        (0,11,2,sym_offset,sym_offset,48,1,0,4,16),(0,6,2,dynamic_offset,dynamic_offset,len(entries)*8,1,0,4,8),
        (0,1,6,0,0,4,0,0,4,0)]
    for i,row in enumerate(sections):struct.pack_into('<IIIIIIIIII',b,shoff+40*i,*row)
    if extra:b[-len(extra):]=extra
    return bytes(b)


def build_proof(build,commit,raw):
    p=U.source_platform;actual=U.platform_elf.inspect(raw)
    reports={name:dict(schema='ZXP-'+name[:-5].upper()+'1',source_commit=commit,source_tree=TREE,
              artifact_sha256=U.sha(raw),success=True) for name in p.PROOF_FILES[2:]}
    reports['link.json'].update(exit_code=0,command=['arm-compiler','-shared','linked.o','-o','libqeglfs.so'])
    reports['elf.json'].update(actual)
    reports['loader.json'].update(qt_abi='5.3',elf_abi='ELF32-ARM-EABI5-hardfloat',unresolved=[],
        resolved_needed={name:U.sha(name.encode()) for name in actual['needed']})
    reports['review.json'].update(upstream_commit='a'*40,patch_sha256='b'*64,toolchain_sha256='c'*64)
    snap=dict(source_commit=commit,source_tree=TREE,inputs={f'source-{i}':U.sha(str(i).encode()) for i in range(8)})
    reports.update({'build-before.json':snap,'build-after.json':snap})
    for name,report in reports.items():(build/name).write_bytes(U.canonical(report))
    proof=dict(schema=p.BUILD,source_commit=commit,source_tree=TREE,artifact=dict(name='libqeglfs.so',bytes=len(raw),sha256=U.sha(raw)),
        evidence={name:dict(bytes=(build/name).stat().st_size,sha256=U.sha((build/name).read_bytes())) for name in p.PROOF_FILES})
    (build/'libqeglfs.so').write_bytes(raw);(build/'platform-build.json').write_bytes(U.canonical(proof))
    existing=json.loads((build/'build.json').read_bytes())
    existing['libqeglfs.so']=dict(bytes=len(raw),sha256=U.sha(raw))
    existing['platform_build']=dict(bytes=len(U.canonical(proof)),sha256=U.sha(U.canonical(proof)))
    (build/'build.json').write_bytes(U.canonical(existing));return proof


class Platform(old.Repair):
    # Inherited ten ordinary-repair tests also exercise the extended modules.
    def setUp(self):
        import portable_contract
        self.oldplugin=elf(b'old');self.newplugin=elf(b'new')
        self.hashpatch=patch.dict(portable_contract.HASHES,{U.source_platform.ABS:U.sha(self.oldplugin)})
        self.hashpatch.start();self.addCleanup(self.hashpatch.stop)
        super().setUp()
        self.installed[U.source_platform.PATH]=self.oldplugin
        build_proof(self.f.build,old.NEW,self.newplugin)

    def legacy_archive(self,gid=2000):
        # Synthesize the historical eight-row layout exclusively in this
        # temporary fixture. Production code no longer prepares this layout.
        f=self.f;p=U.source_platform
        p.load_build(U,f.build,old.NEW,TREE,self.newplugin)
        before=p.metadata(dict(sha256=U.sha(self.oldplugin),size=len(self.oldplugin),mode=0o755,uid=0,gid=gid,nlink=1))
        after=dict(sha256=U.sha(self.newplugin),size=len(self.newplugin),mode=0o755,uid=0,gid=2000,nlink=2)
        meta=self.prepare()
        value=dict(schema=p.TRANSITION,id=meta['id'],path=p.PATH,profile=U.sha(U.canonical(f.previous['profile'])),
            parent_sources=U.sha(U.canonical(meta['sources'])),source_commit=meta['commit'],source_tree=TREE,
            build=U.sha((f.build/'platform-build.json').read_bytes()),before=before,after=after,
            retained=dict(schema=U.source_retained.POLICY,device=1,inode=17))
        meta.update(layout=p.LAYOUT,source_schema=p.SCHEMA,platform_transition=value)
        inputs=[(self.work/'new'/str(i)).read_bytes() for i in range(5)]+[self.newplugin]
        assets,pending,rows=U._rebuild_payload(f.previous,meta,inputs)
        meta.update(rows=rows,pending=U.sha(pending))
        for i,row in enumerate(rows):
            (self.work/'originals'/str(i)).write_bytes(self.installed[row['path']])
            (self.work/'new'/str(i)).write_bytes(assets[row['path']])
        for name in ('platform-build.json',*p.PROOF_FILES):
            (self.work/name).write_bytes((f.build/name).read_bytes())
        (self.work/'plan.json').write_bytes(U.canonical(meta))
        (self.work/'pending').write_bytes(pending)
        return meta

    def test_archived_platform_full_inventory_profile_immutable(self):
        original=U.canonical(self.f.previous);meta=self.legacy_archive()
        _,loaded=U.load_plan(None,self.work,self.f.previous)
        self.assertEqual(loaded,meta);self.assertEqual(U.canonical(self.f.previous),original)
        self.assertEqual(meta['source_schema'],4);self.assertEqual(len(meta['rows']),8)
        self.assertEqual(meta['platform_transition']['after']['nlink'],2)
        self.assertEqual(meta['rows'][-3]['before'],U.sha(self.oldplugin));self.assertEqual(meta['rows'][-3]['after'],U.sha(self.newplugin))
        self.assertEqual((self.work/'originals/5').read_bytes(),self.oldplugin)
        self.assertIn(('/'+U.source_platform.PATH).encode(),(self.work/'new/7').read_bytes())
        verifier=(self.work/'new/6').read_bytes();self.assertIn(b'PLATFORM-TRANSITION',verifier)
        self.assertIn(b':755:0:2000:1',verifier)
        guards=U.apply_guards(self.d,self.f.previous,meta,False,self.work)
        with self.assertRaisesRegex(ValueError,'Retired'):
            U.load_plan(None,self.work,self.f.previous,deploy=True)
        with self.assertRaisesRegex(ValueError,'rollback-only'):
            U.source_platform.engine(U,meta,guards)
        code=U.source_platform.engine(U,meta,guards,rollback=True)
        self.assertIn(b'cp -p',code)
        self.assertNotIn(b'SOURCE_COMMITTED',code)
        self.assertNotIn('result', {p.name for p in self.f.work.iterdir()})

    def test_plugin_proof_missing_intermediate_or_mismatched_is_rejected(self):
        proof_path=self.f.build/'platform-build.json';good=proof_path.read_bytes()
        proof=json.loads(good)
        for key,value in [('source_commit','f'*40),('source_tree','0'*40),('artifact',dict(name='object.o',bytes=len(self.newplugin),sha256=U.sha(self.newplugin)))]:
            bad=deepcopy(proof);bad[key]=value;proof_path.write_bytes(U.canonical(bad))
            with self.assertRaises(ValueError):self.legacy_archive()
            self.assertFalse(self.work.exists())
        proof_path.write_bytes(good)
        p=self.f.build/'link.json';p.write_bytes(U.canonical(dict(schema='intermediate-objects')))
        with self.assertRaises(ValueError):self.legacy_archive()

    def test_plugin_wrong_gid_and_path_do_not_get_admission(self):
        with self.assertRaisesRegex(ValueError,'root:2000'):self.legacy_archive(gid=0)
        self.assertFalse(self.work.exists())

    def test_transition_corruption_and_arbitrary_interface_rejected(self):
        meta=self.legacy_archive();plan=self.work/'plan.json';good=plan.read_bytes()
        for key,value in [('path','system/vendor/sony/lib/libSoundServiceFw.so'),('profile','0'*64),('source_commit','0'*40)]:
            bad=deepcopy(meta);bad['platform_transition'][key]=value;plan.write_bytes(U.canonical(bad))
            with self.assertRaises(ValueError):U.load_plan(None,self.work,self.f.previous)
        plan.write_bytes(good)
        path=self.work/'loader.json';path.write_bytes(path.read_bytes()+b'x')
        with self.assertRaises(ValueError):U.load_plan(None,self.work,self.f.previous)

    def test_verified_plugin_repair_then_ordinary_upgrade_retains_original_profile(self):
        f=self.f;original=U.canonical(f.previous);meta=self.legacy_archive()
        witness=U.source_retained.record_bytes(meta['id'],meta['pending'],meta['rows'],meta['platform_transition'],1,18)
        (self.work/U.source_retained.LOCAL).write_bytes(witness)
        code=b'archived apply script fixture'
        req=U.canonical(dict(boot=meta['boot'],engine=U.sha(code)))
        receipt=base.raw_receipt(U,meta,old.POST);history=base.history(U,f.fullhistory,meta,receipt)
        proof=dict(phase='verified',id=meta['id'],parent=meta['parent'],source_commit=old.NEW,history=U.sha(history),
            installed=U.sha((self.work/'plan.json').read_bytes()),system_backup='explicit-skip')
        for name,data in {'apply.sh':code,'apply-requested':req,'apply-reboot':req,
            'apply-checked':U.sha((self.work/'plan.json').read_bytes()).encode(),'result':receipt,
            'apply-verified.json':U.canonical(proof)}.items():(self.work/name).write_bytes(data)
        for i,row in enumerate(meta['rows']):self.installed[row['path']]=(self.work/'new'/str(i)).read_bytes()
        new='e'*40;build=json.loads((f.build/'build.json').read_bytes());build['source_commit']=new
        (f.build/'build.json').write_bytes(U.canonical(build))
        f.admit.return_value=dict(boot=old.POST,transactions=21);f.proof.return_value=U.sha(history)
        nextwork=f.root/'source-after-platform'
        with patch.object(U,'source_head',return_value=new):U.prepare(self.d,nextwork,f.build,new,verified=self.work)
        _,nextmeta=U.load_plan(None,nextwork,f.previous)
        self.assertEqual(nextmeta['layout'],'entry-v1');self.assertEqual(len(nextmeta['rows']),7)
        self.assertNotIn('platform_transition',nextmeta)
        self.assertEqual(nextmeta['sources'][-1]['platform_transition'],meta['platform_transition'])
        self.assertEqual(U.canonical(f.previous),original)
        self.assertEqual(U.source_platform.normal(U,f.previous,nextmeta['sources'])[U.source_platform.ABS],U.sha(self.newplugin))
        self.assertIn(U.sha(self.newplugin).encode(),(nextwork/'new/6').read_bytes())
        self.assertIn(b':755:0:2000:1',(nextwork/'new/5').read_bytes())
        self.d.shell.reset_mock();self.d.serial_digest=f.previous['profile']['device_sha256']
        audit=dict(f.previous['prior'],boot=f.previous['profile']['normal']['/emmc@bootimg'])
        with patch.object(U,'basic',return_value=dict(model=f.previous['profile']['model_id'])),patch.object(U,'audit_rx',return_value=(audit,21)):
            U.check_prior(self.d,f.previous,nextmeta['id'],nextmeta)
        generated=self.d.shell.call_args_list[0].args[0]
        self.assertIn(U.sha(self.newplugin),generated)
        self.assertEqual(nextmeta['lateboot_edges'][0]['stability'],'failed-observed')
        self.assertFalse((f.work/'result').exists());self.assertFalse((f.work/'apply-verified.json').exists())

    def finish_device(self,meta,*,boot=old.POST,phase=b'rolled-back\n',wrong_file=False):
        """Only transport responses are synthetic; finish/activation/check_prior run."""
        f=self.f;_,private,tx=U.paths(meta['id'])
        witness=U.source_retained.record_bytes(meta['id'],meta['pending'],meta['rows'],meta['platform_transition'],1,18)
        d=Mock(spec=['shell','raw','digest','files','serial_digest'])
        d.serial_digest=f.previous['profile']['device_sha256']
        d.shell.side_effect=lambda code,*args:boot if code=='cat /proc/sys/kernel/random/boot_id' else ''
        d.raw.side_effect=lambda code:witness if 'RI_RECORD=' in code else f.fullhistory
        hashes={private+'/pending':meta['pending'],tx+'/state':U.sha(phase)}
        for i,row in enumerate(meta['rows']):
            hashes['/'+row['path']]=row['before'];hashes[tx+'/backup/'+str(i)]=row['before']
        if wrong_file:hashes['/'+meta['rows'][0]['path']]='0'*64
        d.digest.side_effect=lambda path:hashes[path]
        code=U.source_platform.engine(U,meta,U.apply_guards(self.d,f.previous,meta,True,self.work),True)
        (self.work/'rollback.sh').write_bytes(code)
        (self.work/'rollback-requested').write_bytes(U.canonical(dict(boot=meta['boot'],engine=U.sha(code))))
        return d

    def run_finish(self,d,rollback=True):
        f=self.f
        facts=dict(model=f.previous['profile']['model_id'],boot=old.POST)
        with patch.object(U,'basic',return_value=facts),patch.object(U,'audit_rx',side_effect=lambda *a:(dict(f.previous['prior'],boot=f.previous['profile']['normal']['/emmc@bootimg']),21)):
            U.finish(d,self.work,rollback)

    def test_real_finish_rollback_preserves_proofs_and_selects_before_guard(self):
        meta=self.legacy_archive();d=self.finish_device(meta)
        self.run_finish(d)
        proof=json.loads((self.work/'rollback-verified.json').read_bytes())
        self.assertEqual(proof['phase'],'rolled-back')
        self.assertFalse((self.work/'apply-verified.json').exists());self.assertFalse((self.work/'result').exists())
        self.assertFalse((self.f.work/'apply-verified.json').exists());self.assertFalse((self.f.work/'result').exists())
        scripts=[x.args[0] for x in d.shell.call_args_list]
        actual=[x for x in scripts if 'platform_phase=none' in x]
        self.assertEqual(len(actual),1)
        self.assertIn('rolled-back) ri_before',actual[0])
        self.assertNotIn('test "$platform_phase" = committed',actual[0])
        self.assertIn(self.f.previous['profile']['normal']['/emmc@bootimg'],actual[0])

    def test_real_finish_rejects_prewrite_mixed_and_wrong_before_or_boot(self):
        meta=self.legacy_archive()
        for phase in (b'',b'backing-up\n',b'prepared\n',b'writing\n',b'rolling-back\n',b'committed\n'):
            with self.subTest(phase=phase),self.assertRaisesRegex(ValueError,'completed terminal'):
                self.run_finish(self.finish_device(meta,phase=phase))
            self.assertFalse((self.work/'rollback-verified.json').exists())
        for params in (dict(wrong_file=True),dict(boot=meta['boot'])):
            with self.subTest(params=params),self.assertRaises(ValueError):self.run_finish(self.finish_device(meta,**params))
            self.assertFalse((self.work/'rollback-verified.json').exists())

    def test_real_finish_still_rejects_cross_boot_receipt_without_host_result(self):
        meta=self.legacy_archive();d=self.finish_device(meta)
        (self.work/'apply-requested').write_bytes(U.canonical(dict(boot=meta['boot'],engine='a'*64)))
        receipt=base.raw_receipt(U,meta,base.FIRST);state=U.paths(meta['id'])[1]
        d.files.return_value=[receipt];d.digest.side_effect=lambda p:U.sha(receipt) if p==state+'/result' else '0'*64
        with self.assertRaises(ValueError):self.run_finish(d,False)
        self.assertFalse((self.work/'result').exists());self.assertFalse((self.work/'apply-verified.json').exists())

    def test_runtime_witness_is_canonical_bound_and_required_after_apply(self):
        meta=self.legacy_archive();r=U.source_retained
        good=r.record_bytes(meta['id'],meta['pending'],meta['rows'],meta['platform_transition'],1,18)
        path=self.work/r.LOCAL
        (self.work/'apply-checked').write_bytes(U.sha((self.work/'plan.json').read_bytes()).encode())
        with self.assertRaisesRegex(ValueError,'Missing retained'):U.load_plan(None,self.work,self.f.previous)
        for raw in (b'',good+b'\n',good.replace(b'\n',b'\r\n'),good.replace(meta['pending'].encode(),b'0'*64),
                    good.replace(b' 1 18 ',b' 2 18 '),good.replace(b' 1 18 ',b' 1 17 ')):
            path.write_bytes(raw)
            with self.subTest(raw=raw[:12]),self.assertRaises(ValueError):U.load_plan(None,self.work,self.f.previous)
        path.write_bytes(good);_,loaded=U.load_plan(None,self.work,self.f.previous)
        self.assertEqual(loaded,meta)

    def test_inherited_runtime_witness_rejects_foreign_inode_and_extra_fields(self):
        meta=self.legacy_archive();r=U.source_retained
        raw=r.record_bytes(meta['id'],meta['pending'],meta['rows'],meta['platform_transition'],1,18)
        proof=r.parse(raw,meta['id'],meta['pending'],meta['rows'],meta['platform_transition'])
        link=dict(id=meta['id'],pending=meta['pending'],rows=meta['rows'],platform_inodes=proof)
        self.assertEqual(r.linked(U,link,meta['platform_transition']),proof)
        for bad in (dict(proof,inode=19),dict(proof,device=2),dict(proof,sha256='0'*64),dict(proof,foreign=True),None):
            with self.subTest(proof=bad),self.assertRaises(ValueError):
                r.linked(U,dict(link,platform_inodes=bad),meta['platform_transition'])


class LegacyRetained(unittest.TestCase):
    def test_finish_only_explicit_platform_dispatch_changed(self):
        actual=inspect.getsource(U.finish)
        new="""    if meta.get('platform_transition'):
        if rollback:
            need(d.digest(tx+'/state')==sha(b'rolled-back\\n'),'Platform rollback has no completed terminal state')
        facts,count = check_prior(d,prev,meta['id'],meta,platform_rollback=rollback)
    else:
        facts,count = check_prior(d,prev,meta['id'],meta)
"""
        self.assertEqual(actual.count(new),1)
        self.assertEqual(actual.replace(new,"    facts,count = check_prior(d,prev,meta['id'],meta)\n"),inspect.getsource(old.ORIGINAL.finish))
        case=base.Compatibility('test_original_engine_and_verifier_schema_bytes_unchanged')
        base.U=old.ORIGINAL
        result=unittest.TestResult();case.run(result)
        self.assertTrue(result.wasSuccessful(),str(result.errors)+str(result.failures))


class Elf(unittest.TestCase):
    def test_runtime_tables_and_real_exported_symbols(self):
        good=elf();meta=U.platform_elf.inspect(good)
        self.assertEqual(meta['needed'],['libQt5Core.so.5','libc.so.6'])
        self.assertEqual(meta['exported_entrypoints'],list(U.platform_elf.ENTRYPOINTS))
        for offset,new in [(16,b'\x01\x00'),(36,b'\x00\x02\x00\x05'),(32,b'\xff'*4)]:
            bad=bytearray(good);bad[offset:offset+len(new)]=new
            with self.assertRaises(ValueError):U.platform_elf.inspect(bytes(bad))
        # Strings remain but the dynamic symbol is undefined: reject it.
        h=struct.unpack_from('<16sHHIIIIIHHHHHH',good);shoff=h[6]
        symoff=struct.unpack_from('<IIIIIIIIII',good,shoff+2*40)[4]
        bad=bytearray(good);struct.pack_into('<H',bad,symoff+16+14,0)
        with self.assertRaises(ValueError):U.platform_elf.inspect(bytes(bad))

    def test_sonames_allow_numeric_versions_and_reject_paths(self):
        for value in ['libQt5Core.so.5','libc.so.6','libc++.so.1','libstdc++.so.6','libqeglfs.so','libx.so.1.2']:U.platform_elf.soname(value)
        for value in ['/libc.so.6','../libc.so','lib..so','lib.so.x','-lib.so','lib.so/6','lib\\foo.so']:
            with self.assertRaises(ValueError):U.platform_elf.soname(value)


if __name__=='__main__':
    names=['source_retained','source_verify','source_platform','platform_elf','source_platform_transaction','source_platform_engine',
           'source_lateboot_r3','source_repair','source_upgrade']
    with base.control.runtime() as original:
        saved={name:sys.modules.get(name) for name in names}
        try:
            manifest=json.loads((OVER/'manifest.json').read_bytes())
            for name,digest in manifest['outputs'].items():
                if original.sha((OVER/name).read_bytes())!=digest:raise ValueError('Changed review overlay')
            for name in names:source_module(name,OVER/'installer'/(name+'.py'))
            U=sys.modules['source_upgrade'];U.ROOT=original.ROOT;U.platform_elf=sys.modules['platform_elf']
            old.U=U;old.ORIGINAL=original
            suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(Platform),
                unittest.defaultTestLoader.loadTestsFromTestCase(Elf),unittest.defaultTestLoader.loadTestsFromTestCase(LegacyRetained)])
            result=unittest.TextTestRunner(verbosity=2).run(suite)
        finally:
            for name,value in saved.items():
                if value is None:sys.modules.pop(name,None)
                else:sys.modules[name]=value
    raise SystemExit(0 if result.wasSuccessful() else 1)
