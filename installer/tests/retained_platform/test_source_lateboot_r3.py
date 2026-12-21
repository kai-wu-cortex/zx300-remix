"""Synthetic fixture built by real baseline/overlay generators."""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch
from test_runtime import CONFIG,control,source_module
o=source_module('_retained_test_observation',CONFIG.overlay/'installer/source_lateboot_r3.py')
U=None
BEFORE='71eea3fa-3002-4048-bb11-9772496b6000'

PARENT_BOOT='71eea3fa-3002-4048-bb11-9772496b6001'

FIRST='71eea3fa-3002-4048-bb11-9772496b6002'

LATER='71eea3fa-3002-4048-bb11-9772496b6003'

COMMIT='c'*40

NONCE='e'*32

INCIDENT=b'Filtered synthetic Sony UI signal 11; an extra boot was observed.\n'

def history(u,base,meta,receipt):
    _,state,_=u.paths(meta['id'])
    extra=(state+'\ndirectory\n'+meta['pending']+'  '+state+'/pending\n'+
           u.sha(receipt)+'  '+state+'/result\n').encode()
    return b''.join(sorted((base+extra).splitlines(keepends=True)))

def raw_receipt(u,meta,current):
    return ('ZXS-R1\n{id}\n{commit}\n{challenge}\n'.format(**meta)+
            meta['rows'][-1]['after']+'\n'+current+'\n').encode()

class Fixture:
    def __init__(self,u):
        import portable_upgrade
        self.u=u;self.stack=ExitStack()
        self.root=Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        names=set(portable_upgrade.layout.REQUIRED+portable_upgrade.archive.RUNTIME_REQUIRED+list(u.ENTRY_PATHS))
        self.installed={p:p.encode() for p in names}
        # Authentic public package shape: this existing manifest member has
        # empty SHA, packaged 0644, and observed vfat permissions 0777.
        self.installed['contents/.wiliwili-zx300/resources/font/switch_icons.ttf']=b''
        checks=lambda content: ''.join(u.sha(content[p])+'  /'+p+'\n' for p in sorted(content) if p!=u.CHECKS).encode()
        self.installed[u.CHECKS]=checks(self.installed)
        files={p:dict(mode=0o755 if p==u.ENTRY else 0o644,size=len(raw),sha256=u.sha(raw)) for p,raw in self.installed.items()}
        base=b'/data/original\ndirectory\n';self.base=base
        contract=portable_upgrade.contract
        profile=dict(id='a'*16,device_sha256='1'*64,usb_serial_sha256='2'*64,
            model_id='0x23000004',installed_receipt_sha256='3'*64,normal=contract.normal(u.sha(b'boot')),
            recovery=contract.RECOVERY.copy(),history_schema=2,history_sha256=u.sha(base),system_bytes=838860800)
        prior=dict(id='a'*16,nonce='5'*64,upg='6'*64,manifest='7'*64,policy='explicit-skip',
                   checks=u.sha(self.installed[u.CHECKS]),backups='8'*64)
        self.previous=dict(version='1.3.0',verified=True,profile=profile,prior=prior,files=files)
        self.stack.enter_context(patch.object(contract,'INVENTORY',u.sha(u.canonical(files))))
        self.stack.enter_context(patch.object(u,'original',return_value=self.previous))
        self.stack.enter_context(patch.object(u,'source_head',return_value=COMMIT))
        script=(u.ROOT/'tools/zx300_sony_cloud_entry.sh').read_bytes().replace(b'\r\n',b'\n')
        self.stack.enter_context(patch.object(u,'source_entry',return_value=script))
        self.stack.enter_context(patch.object(u,'source_folders'))
        self.admit=self.stack.enter_context(patch.object(u,'admit_before'))
        self.proof=self.stack.enter_context(patch.object(u,'link_proof'))
        self.build=self.root/'build';self.build.mkdir()
        arm=bytearray(64);arm[:6]=b'\x7fELF\x01\x01';arm[18]=40;arm[37]=4
        inputs=[bytes(arm),bytes(arm),b'ZX300NativeCloud.qml visibleArtRows',
                bytes(arm)+b'ZRAM_BOOT disabled-by-build RUST_LITE_PRESSURE',script]
        build_proof=dict(source_commit=COMMIT)
        for path,raw in zip(u.ENTRY_PATHS,inputs):
            (self.build/Path(path).name).write_bytes(raw)
            build_proof[Path(path).name]=dict(bytes=len(raw),sha256=u.sha(raw))
        (self.build/'build.json').write_bytes(u.canonical(build_proof))
        d=Mock();d.pull.side_effect=lambda name,dest:dest.write_bytes(self.installed[name[1:]])
        d.shell.return_value='32768 4096 500000'
        self.parent=self.root/'source-parent'
        self.admit.return_value=dict(boot=BEFORE,transactions=21);self.proof.return_value=u.sha(base)
        u.prepare(d,self.parent,self.build,COMMIT)
        _,parent=u.load_plan(None,self.parent,self.previous)
        self.mark_apply(self.parent,parent,base)
        for i,row in enumerate(parent['rows']):self.installed[row['path']]=(self.parent/'new'/str(i)).read_bytes()
        receipt=raw_receipt(u,parent,PARENT_BOOT)
        self.prior_history=history(u,base,parent,receipt)
        proof=dict(phase='verified',id=parent['id'],parent=parent['parent'],source_commit=COMMIT,
            history=u.sha(self.prior_history),installed=u.sha((self.parent/'plan.json').read_bytes()),system_backup='explicit-skip')
        (self.parent/'result').write_bytes(receipt)
        (self.parent/'apply-verified.json').write_bytes(u.canonical(proof))
        self.work=self.root/'source-current'
        self.admit.return_value=dict(boot=PARENT_BOOT,transactions=21);self.proof.return_value=u.sha(self.prior_history)
        u.prepare(d,self.work,self.build,COMMIT,verified=self.parent)
        _,self.meta=u.load_plan(None,self.work,self.previous)
        self.mark_apply(self.work,self.meta,self.prior_history)
        self.receipt=raw_receipt(u,self.meta,FIRST)
        self.a=o.anchor(u,self.work,self.previous,self.receipt,self.prior_history)
        self.fullhistory=history(u,self.prior_history,self.meta,self.receipt)

    def mark_apply(self,work,meta,raw_history):
        u=self.u
        guards=u.identity(self.previous,meta['id'],False,u.sha(raw_history),meta.get('sources',[]),
                          meta.get('interrupted'),u.source_reconcile.linked(meta))
        guards+='\ntest "$($B cat /proc/sys/kernel/random/boot_id)" = '+meta['boot']
        code=u.source_engine.generate(meta['id'],meta['rows'],guards,meta['pending'])
        req=u.canonical(dict(boot=meta['boot'],engine=u.sha(code)))
        for name,data in {'apply.sh':code,'apply-requested':req,'apply-reboot':req,
                          'apply-checked':u.sha((work/'plan.json').read_bytes()).encode()}.items():
            (work/name).write_bytes(data)

    def capture(self,nonce=NONCE):
        u=self.u;a=self.a;records=[]
        def record(kind,path,digest,size,mode,group=0):records.append('%s|%s|%s|%d:%o:0:%d:1\n'%(kind,path,digest,size,mode,group))
        for path,row in sorted(a.files.items()):
            group=o.runtime_gid(a,path)
            record('FILE','/'+path,row['sha256'],row['size'],o.runtime_mode(path,row),2000 if group is None else group)
        _,state,tx=u.paths(a.meta['id'])
        for i,row in enumerate(a.meta['rows']):record('BACKUP',tx+'/backup/'+str(i),row['before'],row['before_size'],row['before_mode'])
        current={'pending':(a.work/'pending').read_bytes(),'result':a.receipt,'state':b'committed\n',
                 'engine-id':(u.sha(json.dumps(a.meta['rows'],sort_keys=True).encode())+'\n').encode()}
        for name,raw in current.items():record('TRANSACTION',(state if name in ('pending','result') else tx)+'/'+name,u.sha(raw),len(raw),0o600)
        result=[]
        for index in (1,2):
            owners='LAUNCHER 222 55 '+a.meta['rows'][3]['after']+'\nSONY 333 44 '+a.previous['profile']['normal'][o.SONY]+'\n'
            result += ['ZXL-BEGIN %s %d\n'%(nonce,index),'BOOT '+LATER+'\nUPTIME %d.00\n'%(100+index),
                'CONTENTS-POLICY '+o.CONTENTS_POLICY+'\n','SYSTEM-GROUP-POLICY '+o.SYSTEM_GROUP_POLICY+'\n',owners,
                ''.join(records),'ENABLED '+'9'*64+'\n','RECEIPT-BEGIN\n',a.receipt.decode(),'RECEIPT-END\n',
                'HISTORY-BEGIN\n',self.fullhistory.decode(),'HISTORY-END\n',
                owners.replace('LAUNCHER ','LAUNCHER-END ').replace('SONY ','SONY-END '),
                'BOOT-END '+LATER+'\nUPTIME-END %d.50\n'%(100+index),'ZXL-END %s %d\n'%(nonce,index)]
        return ''.join(result).encode()

    def archive(self,name='source-lateboot-fixture'):
        out=self.root/name;out.mkdir();u=self.u
        req=o.request(u,self.a,NONCE,INCIDENT);code=o.script(u,self.a,NONCE);raw=self.capture()
        data={'request.json':u.canonical(req),'original-device-receipt.bin':self.receipt,
            'prior-history.bin':self.prior_history,'snapshot-script.sh':code,'capture.bin':raw,'incident.txt':INCIDENT,
            'observation.json':u.canonical(o.document(u,self.a,req,code,raw,o.parse_capture(u,self.a,raw,NONCE)))}
        for name,raw in data.items():(out/name).write_bytes(raw)
        return out

    def close(self):self.stack.close()

class Compatibility(unittest.TestCase):
    def test_original_engine_and_verifier_schema_bytes_unchanged(self):
        # Run the fixed legacy byte vectors from the actual published source;
        # observation imports must not alter either production generator.
        for filename,klass,method in [('test_source_engine.py','Generation','test_rebuild_legacy_engine_exactly'),
            ('test_source_verify.py','BootVerification','test_legacy_verifier_is_byte_identical')]:
            before=list(sys.path)
            try:
                module=source_module('_zx_legacy_'+klass,U.ROOT/'installer/tests'/filename)
                case=getattr(module,klass)(method)
                result=unittest.TestResult();case.run(result)
                self.assertTrue(result.wasSuccessful(),str(result.errors)+str(result.failures))
            finally:sys.path[:]=before
