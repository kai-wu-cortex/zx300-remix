"""Offline model propagation. No player access and no firmware execution."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'installer'), str(ROOT/'tools')]
import portable_contract as contract
import portable_factory as factory
import portable_player as player
import portable_commit as commit
import portable_deploy as deploy
import native_recovery
import portable_host as host

STANDARD = '0x23000006'


def first(model=STANDARD):
    tag = '20261215-120000-abcdef01'
    return dict(schema=2, transaction=tag, model_id=model, device_sha256='a'*64,
                bundle_sha256=contract.BUNDLE, backup='/contents/ZX300-Remix-Backups/'+tag,
                originals=dict(wampy=deploy.layout.WAMPY_SHA256, appcfg=contract.STOCK[contract.APP]))


class ModelPropagation(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('ZX300_VERIFIED_KIT'), 'Pinned local materials required')
    def test_factory_prepare_and_recover_keep_model_with_empty_media(self):
        # Offline construction only: neither a target player nor an SD card exists.
        kit=Path(os.environ['ZX300_VERIFIED_KIT'])
        for model in (contract.MODEL,STANDARD):
            for policy in ('full','explicit-skip'):
                with self.subTest(model=model,policy=policy), tempfile.TemporaryDirectory() as tmp:
                    total=14*1024**3 if model==contract.MODEL else 57*1024**3
                    media=dict(model=model,selection=('F:',Path(tmp),('disk',1,0,total)),
                               allocation=32768,total=total,free=3*1024**3,
                               device_sha256='a'*64,usb_serial_sha256='b'*64)
                    item=factory.prepare(kit,{'files':{}},media,policy)
                    for obj,key in ((item['facts'],'model'),(item['profile'],'model_id'),
                                    (item['proof']['source'],'model_id'),(item['record']['receipt'],'model_id')):
                        self.assertEqual(obj[key],model)
                    script=factory.sony_upg.unpack(item['image'])[0].rstrip(b'\0').decode()
                    self.assertIn('icx_modelid='+model+'( |$)',script)
                    for digest in contract.RECOVERY.values(): self.assertIn(digest,script)
                    recovered=factory.recover(kit,'a'*64,item['state'],item['proof'])
                    self.assertEqual(recovered,item['record'])
                    self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_catalogue_excludes_128gb_and_unknown_ids(self):
        self.assertEqual(contract.model_info(STANDARD)['name'], 'NW-ZX300')
        self.assertEqual(contract.model_info(STANDARD)['max_bytes'], 64*1024**3)
        for model in ('0x23000007', '0x23000001', None, [], STANDARD+';true'):
            with self.subTest(model=model), self.assertRaises(ValueError):
                contract.model_info(model)

    def test_basic_observes_model_and_keeps_recovery_hash_gate(self):
        for model in (contract.MODEL, STANDARD):
            for recovery in (contract.RECOVERY['/emmc@recovery'], '0'*64):
                d=Mock(serial_digest=contract.sha(b'test-device'))
                d.shell.side_effect=[
                    'icx_pm_helper.icx_modelid='+model+' androidboot.serialno=test-device',
                    'abcdef01-1234-5678-90ab-123456789abc', '', '75', '32768 4096']
                d.digest.side_effect=[contract.BUSYBOX,recovery]
                with self.subTest(model=model,recovery=recovery):
                    if recovery==contract.RECOVERY['/emmc@recovery']:
                        self.assertEqual(player.basic(d)['model'],model)
                    else:
                        with self.assertRaises(ValueError): player.basic(d)

    def test_basic_refuses_duplicate_or_unrecognized_model_before_other_queries(self):
        for field in ('0x23000007', '0x23000001', STANDARD+' icx_pm_helper.icx_modelid='+contract.MODEL):
            d=Mock()
            d.shell.return_value='icx_pm_helper.icx_modelid='+field
            with self.assertRaises(ValueError): player.basic(d)
            self.assertEqual(d.shell.call_count,1)
            d.digest.assert_not_called()

    def test_standard_receipt_retains_model(self):
        raw = deploy._first_bytes(first(), contract.STOCK[contract.APP])
        self.assertEqual(json.loads(raw)['model_id'], STANDARD)

    def test_first_profile_keeps_observed_model(self):
        source = dict(model_id=STANDARD, device_sha256='a'*64, usb_serial_sha256='b'*64)
        profile = factory.application_profile(source, first())
        self.assertEqual(profile['model_id'], STANDARD)

    def test_first_profile_rejects_receipt_from_other_model(self):
        source = dict(model_id=STANDARD, device_sha256='a'*64, usb_serial_sha256='b'*64)
        with self.assertRaises(ValueError):
            factory.application_profile(source, first(contract.MODEL))

    def test_installed_source_rejects_swapped_model_before_file_audit(self):
        d = Mock(serial_digest='a'*64)
        previous = dict(profile=dict(model_id=STANDARD, device_sha256='a'*64, normal={}))
        with patch.object(commit, 'verify_previous', return_value=previous), \
             patch.object(commit, 'basic', return_value={'model':contract.MODEL}):
            with self.assertRaisesRegex(ValueError, '机型'):
                commit.installed_source(d, previous)
        d.digest.assert_not_called()

    def test_native_profile_and_recovery_guards_keep_selected_model(self):
        for model in (contract.MODEL,STANDARD):
            p=dict(id='a'*16,device_sha256='b'*64,usb_serial_sha256='c'*64,
                   history_sha256='d'*64,installed_receipt_sha256='e'*64,
                   model_id=model,history_schema=2,system_bytes=838860800,
                   normal=contract.normal('f'*64),recovery=contract.RECOVERY.copy())
            native_recovery.validate(p)
            for change in ({'model_id':'0x23000007'}, {'system_bytes':0}, {'recovery':{}}):
                with self.assertRaises(ValueError): native_recovery.validate(dict(p,**change))
            source=dict(id='a'*16,nonce='b'*64,model_id=model,policy='explicit-skip',
                        device_sha256='c'*64,usb_serial_sha256='d'*64)
            guards='\n'.join(contract.factory_guards(source))
            for required in (contract.BOOT,contract.SYSTEM,contract.BUSYBOX,
                             'mmcblk0p19/size','mmcblk0p8/size','mmcblk0p9/size'):
                self.assertIn(required,guards)

    def test_application_script_binds_model_and_refuses_mixed_receipt(self):
        files={deploy.layout.WAMPY:dict(sha256='d'*64,size=1,mode=0o755)}
        args=('f'*16,dict(files=files), 'a'*64,contract.STOCK[contract.APP], 'b'*64,'c'*64,0)
        script=deploy._script(*args,first=first(),model=STANDARD).decode('utf-8')
        self.assertIn('icx_pm_helper.icx_modelid='+STANDARD,script)
        self.assertNotIn('icx_pm_helper.icx_modelid='+contract.MODEL,script)
        with self.assertRaises(ValueError):
            deploy._script(*args,first=first(),model=contract.MODEL)

    def test_local_chain_cannot_change_model(self):
        # Synthetic private records exercise the chain independently of file inventories.
        for tail_model in (contract.MODEL,STANDARD):
            with tempfile.TemporaryDirectory() as tmp:
                home=Path(tmp)/('a'*64)
                home.mkdir()
                for index,model in enumerate((contract.MODEL,tail_model)):
                    ident=('b' if index==0 else 'c')*16
                    p=dict(id=ident,model_id=model,device_sha256=home.name)
                    prior=dict(nonce='d'*64,manifest='e'*64,policy='explicit-skip',upg='f'*64)
                    verified=dict(profile=p,prior=prior)
                    state=dict(id=ident,phase='verified',parent='b'*16 if index else None,
                               verified_sha256=contract.sha(contract.canonical(verified)),**prior)
                    folder=home/ident
                    folder.mkdir()
                    (folder/'verified.json').write_bytes(contract.canonical(verified))
                    (folder/'journal.json').write_bytes(contract.canonical(state))
                with patch.object(host,'verify_previous',side_effect=lambda p:p):
                    if tail_model==contract.MODEL:
                        self.assertEqual(host.last_install(home)['profile']['id'],'c'*16)
                    else:
                        with self.assertRaisesRegex(ValueError,'机型'):
                            host.last_install(home)


if __name__ == '__main__':
    unittest.main()
