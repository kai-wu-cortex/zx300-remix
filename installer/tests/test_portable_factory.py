"""Clean stock first installation. No USB, process launch or firmware writes."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'installer'),str(ROOT/'tools')]
import portable_host as host
import portable_player as player
import portable_windows as windows
from portable_contract import MODEL, MIB, STOCK, APP, SYSTEM, BOOT, sha
from portable_package import plan


def media(root):
    return dict(selection=('F:',root,('disk',1,0,16*1024**3)),device_sha256='a'*64,
                usb_serial_sha256='b'*64,model=MODEL,allocation=32768,free=3*1024**3,total=14*1024**3)


class Factory(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('ZX300_VERIFIED_KIT'), 'Verified local Windows kit required')
    def test_factory_bootstrap_uses_transaction_instead_of_external_archive_or_icon(self):
        kit=Path(os.environ['ZX300_VERIFIED_KIT'])
        source=dict(id='1'*16,nonce='2'*64,policy='explicit-skip',model_id=MODEL,
                    device_sha256='3'*64,usb_serial_sha256='4'*64)
        image=host.factory.image_for(kit,source)
        script=host.factory.sony_upg.unpack(image)[0].rstrip(b'\0').decode()
        self.assertIn('USB_MOUNTED_FILE="/contents/ZX300-FIRST-'+source['id']+'/bootstrap.UPG"',script)
        self.assertIn('$B cmp /contents/NW_WM_FW.UPG "$TX/bootstrap.UPG"',script)
        self.assertNotIn('DevIcon.fil',script)
        self.assertNotIn('USERDATA_CONTENTS',script)
        self.assertIn('test ! -L /contents/userdata.tar.gz',script)

    def test_known_install_ignores_stale_disk_and_selects_upgrade_or_same_version_reinstall(self):
        from unittest.mock import Mock
        args=SimpleNamespace(check_package=False,interactive=True,resume_application=None,
                             check_continuation=None,restore=None,skip_system_backup=False,preflight=False)
        d=Mock(serial_digest='a'*64)
        for version,repair in [('0.5.8',False),(host.TARGET,True)]:
            old=dict(verified=True,version=version,profile={'device_sha256':'a'*64})
            d.shell.side_effect=['shared','ready']
            with self.subTest(version=version), TemporaryDirectory() as temp, patch.dict(os.environ,LOCALAPPDATA=temp), \
                 patch.object(host.c,'windll',create=True), patch.object(host,'check_package',return_value={}), \
                 patch.object(windows,'mounted_device',return_value='a'*64), \
                 patch.object(windows,'first_volume',side_effect=AssertionError('stale drive')), \
                 patch.object(host,'last_install',return_value=old), patch.object(host,'unique',return_value=d) as connect, \
                 patch.object(host.time,'sleep'), patch.object(host,'message',return_value=6) as dialog, \
                 patch.object(host,'prepare',return_value={}) as prepare, patch.object(host,'install',return_value=0):
                self.assertEqual(host.run(args,host.Progress()),0)
                self.assertEqual(prepare.call_args.args[3],old)
                self.assertIs(prepare.call_args.kwargs['repair'],repair)
                self.assertEqual(prepare.call_args.args[4],'full')
                self.assertIn('重装' if repair else '升级',dialog.call_args.args[0])
                self.assertEqual(dialog.call_count,1)
                self.assertTrue(all(call.kwargs.get('expected')=='a'*64 for call in connect.call_args_list))
                self.assertFalse(list(Path(temp).rglob('journal.json')))

    def test_known_storage_never_falls_back_to_factory_after_identity_change(self):
        from unittest.mock import Mock
        args=SimpleNamespace(check_package=False,interactive=True,resume_application=None,
                             check_continuation=None,restore=None,skip_system_backup=False,preflight=False)
        d=Mock(serial_digest='a'*64)
        d.shell.return_value='shared'
        with TemporaryDirectory() as temp, patch.dict(os.environ,LOCALAPPDATA=temp), \
             patch.object(host.c,'windll',create=True), patch.object(host,'check_package',return_value={}), \
             patch.object(windows,'mounted_device',return_value='a'*64), \
             patch.object(windows,'first_volume',side_effect=AssertionError('stale drive')), \
             patch.object(host,'last_install',return_value={'version':'0.5.8'}), \
             patch.object(host,'unique',side_effect=[d,player.DiscoveryError('设备身份发生变化')]), \
             patch.object(host.time,'sleep'), patch.object(host,'install') as install:
            with self.assertRaisesRegex(player.DiscoveryError,'身份发生变化'):
                host.run(args,host.Progress())
            install.assert_not_called()

    def test_no_record_with_shared_history_is_not_blank_and_updates_take_priority(self):
        from unittest.mock import Mock
        args=SimpleNamespace(check_package=False,interactive=True,resume_application=None,
                             check_continuation=None,restore=None,skip_system_backup=False,preflight=False)
        d=Mock(serial_digest='a'*64)
        d.shell.side_effect=['ready','']
        with TemporaryDirectory() as temp, patch.dict(os.environ,LOCALAPPDATA=temp,ZX300_RESTORE_DIRECTORY=''), \
             patch.object(host.c,'windll',create=True), patch.object(host,'check_package',return_value={}), \
             patch.object(windows,'mounted_device',return_value='a'*64), \
             patch.object(windows,'first_volume',return_value=media(Path(temp))), \
             patch.object(host,'unique',return_value=d) as connect, patch.object(host,'install') as install:
            tx=Path(temp)/('RX'+'c'*16)
            tx.mkdir()
            (Path(temp)/'NW_WM_FW.UPG').write_bytes(b'old')
            with self.assertRaisesRegex(ValueError,'UPG'):
                host.run(args,host.Progress())
            connect.assert_not_called()
            (Path(temp)/'NW_WM_FW.UPG').unlink()
            with self.assertRaisesRegex(ValueError,'安装记录'):
                host.run(args,host.Progress())
            self.assertEqual(connect.call_args.kwargs['expected'],'a'*64)
            install.assert_not_called()
            self.assertTrue(tx.exists())

    def test_readonly_first_preflight_does_not_change_routes(self):
        args=SimpleNamespace(check_package=False,interactive=False,resume_application=None,first_install=True,
                             check_continuation=None,restore=None,skip_system_backup=False,preflight=True)
        with TemporaryDirectory() as temp, patch.dict(os.environ,LOCALAPPDATA=temp), \
             patch.object(host,'check_package',return_value={}), \
             patch.object(windows,'first_volume',return_value=media(Path(temp))), \
             patch.object(host,'unique',side_effect=AssertionError('ADB access')), \
             patch.object(host,'last_install',return_value={'verified':True}):
            with self.assertRaisesRegex(ValueError,'升级'):
                host.run(args,host.Progress())

    def test_timeout_keeps_prior_handoff_and_recommends_no_reflash(self):
        import portable_commit as commit
        from portable_player import NoAdb
        progress=host.Progress()
        marker='/contents/ZX300-FIRST-'+'e'*16+'/stage2-committed'
        with patch.object(commit,'unique',side_effect=NoAdb('not connected')), \
             patch.object(commit.time,'sleep'), \
             patch.object(commit.time,'monotonic',side_effect=range(8)):
            with self.assertRaisesRegex(ValueError,'驱动.*不要.*更新'):
                commit.wait_player('adb','a'*64,None,marker,timeout=3,first=True,progress=progress)
            self.assertIn('ADB',progress.title)

    def _wait_timeout(self, observations, *, first=True):
        import portable_commit as commit
        progress=host.Progress()
        marker=('/contents/ZX300-FIRST-'+'e'*16+'/stage2-committed' if first else
                '/contents/RX'+'e'*16+'/host-confirmed.txt')
        count=len(observations)
        with patch.object(commit,'unique',side_effect=observations), \
             patch.object(commit.time,'sleep'), \
             patch.object(commit.time,'monotonic',side_effect=range(count+2)):
            with self.assertRaisesRegex(ValueError,'超时') as caught:
                commit.wait_player('adb','a'*64,None if first else 'prior',marker,
                                   timeout=count+1,first=first,progress=progress)
        report=str(caught.exception)
        for private in ('PRIVATE','a'*64,'e'*16,marker):
            self.assertNotIn(private,report+progress.title)
        return report,progress.title

    def test_reconnect_timeout_preserves_earlier_match_without_private_details(self):
        d=Mock(serial_digest='a'*64)
        d.shell.side_effect=['PRIVATE-boot',ValueError('PRIVATE-marker')]
        report,title=self._wait_timeout([player.NoAdb('PRIVATE'),d,player.NoAdb('PRIVATE')])
        for text in (report,title):
            self.assertIn('本轮曾匹配目标播放器',text)
            self.assertIn('未检测到 ADB',text)
        self.assertIn('更新条',report)
        self.assertEqual(d.shell.call_count,2)

    def test_reconnect_timeout_distinguishes_observations(self):
        for failure,reason in [(player.NoAdb('PRIVATE'),'未检测到 ADB'),
                               (player.DiscoveryError('PRIVATE'),'无法确认 ADB')]:
            report,title=self._wait_timeout([failure])
            for text in (report,title):
                self.assertIn('本轮未匹配目标播放器',text)
                self.assertIn(reason,text)
        for replies,reason in [([OSError('PRIVATE')],'读取'),
                               (['PRIVATE-boot',ValueError('PRIVATE')],'就绪检查'),
                               (['PRIVATE-boot','PRIVATE'],'就绪检查')]:
            d=Mock(serial_digest='a'*64)
            d.shell.side_effect=replies
            report,title=self._wait_timeout([d])
            for text in (report,title):
                self.assertIn(reason,text)
                self.assertNotIn('驱动',text)
        d=Mock(serial_digest='a'*64)
        d.shell.return_value='prior'
        report,_=self._wait_timeout([d],first=False)
        self.assertIn('启动会话未变化',report)
        self.assertEqual(d.shell.call_count,1)

    def test_receipt_wait_distinguishes_export_from_mount_without_confirming(self):
        for state, reason in [('shared','共享仍在使用'),('mounting','等待 Sony 挂载内置盘')]:
            d=Mock(serial_digest='a'*64)
            d.shell.side_effect=['next-boot',state]
            report,title=self._wait_timeout([d],first=False)
            self.assertIn(reason,report)
            self.assertIn(reason,title)
            command=d.shell.call_args.args[0]
            self.assertIn('host-confirmed.txt',command)
            self.assertIn('f_mass_storage',command)
            self.assertNotIn('setprop',command)

    def test_other_player_stops_reconnect_before_shell(self):
        import portable_commit as commit
        other=Mock(serial_digest='PRIVATE')
        marker='/contents/ZX300-FIRST-'+'e'*16+'/stage2-committed'
        with patch.object(commit,'unique',return_value=other) as connect, \
             patch.object(commit.time,'sleep',side_effect=AssertionError('must stop')):
            with self.assertRaisesRegex(player.DiscoveryError,'不一致') as caught:
                commit.wait_player('adb','a'*64,None,marker,first=True)
        connect.assert_called_once()
        other.shell.assert_not_called()
        self.assertNotIn('PRIVATE',str(caught.exception))

    def test_reconnect_after_transient_failure_keeps_same_readiness_gate(self):
        import portable_commit as commit
        d=Mock(serial_digest='a'*64)
        d.shell.side_effect=['boot',ValueError('PRIVATE'),'boot','ready']
        marker='/contents/ZX300-FIRST-'+'e'*16+'/stage2-committed'
        with patch.object(commit,'unique',side_effect=[player.NoAdb(),d,player.NoAdb(),d]), \
             patch.object(commit.time,'sleep'), patch.object(commit.time,'monotonic',side_effect=range(6)):
            result=commit.wait_player('adb','a'*64,None,marker,timeout=5,first=True,progress=host.Progress())
        self.assertIs(result,d)
        self.assertEqual(d.shell.call_count,4)
        self.assertEqual(d.shell.call_args_list[1],d.shell.call_args_list[3])

    def test_only_exact_host_handoff_can_be_considered_for_first_continuation(self):
        with TemporaryDirectory() as temp:
            home=Path(temp)
            self.assertIsNone(host.interrupted_first(home))
            ident='9'*16
            work=home/ident
            work.mkdir()
            state=dict(id=ident,source='factory',target=host.TARGET,parent=None)
            persist=host.journal(work,state)
            for phase in ['preparing','prepared','staging','staged','sony-intent']:
                persist(phase)
                self.assertIsNone(host.interrupted_first(home))
            persist('awaiting-device')
            self.assertEqual(host.interrupted_first(home),ident)
            persist('application-staging')
            self.assertIsNone(host.interrupted_first(home))
            persist('activation-intent')
            self.assertIsNone(host.interrupted_first(home))

    def test_local_factory_proof_cannot_change_device_or_policy(self):
        import portable_factory as f
        with TemporaryDirectory() as temp:
            root=Path(temp)
            manifest=dict(files={'contents/.wiliwili-zx300/ca.pem':dict(size=3072)})
            data=media(root)
            with patch.object(f,'image_for',return_value=b'firmware'):
                item=f.prepare(root,manifest,data,'full')
                state=item['state']
                record=f.recover(root,data['device_sha256'],state,item['proof'])
                self.assertEqual(record,item['record'])
                with self.assertRaises(ValueError):
                    f.recover(root,'c'*64,state,item['proof'])
                with self.assertRaises(ValueError):
                    f.recover(root,data['device_sha256'],dict(state,policy='explicit-skip'),item['proof'])
                with self.assertRaises(ValueError):
                    f.recover(root,data['device_sha256'],state,dict(item['proof'],route='restored-stock'))

    def test_fresh_storage_goes_to_local_preparation_without_restore_or_adb(self):
        args=SimpleNamespace(check_package=False,interactive=True,resume_application=None,
                             check_continuation=None,restore=None,skip_system_backup=False,preflight=False)
        with TemporaryDirectory() as temp, patch.dict(os.environ,LOCALAPPDATA=temp), \
             patch.object(host.c,'windll',create=True) as win, \
             patch.object(host,'check_package',return_value={}), \
             patch.object(windows,'mounted_device',return_value='a'*64,create=True), \
             patch.object(windows,'first_volume',return_value=media(Path(temp)),create=True), \
             patch.object(player,'run',side_effect=AssertionError('tried ADB first')), \
             patch.object(host,'load_restore',side_effect=AssertionError('requested previous record')), \
             patch.object(host,'message',return_value=2) as dialog:
            win.shell32.IsUserAnAdmin.return_value=True
            self.assertEqual(host.run(args,host.Progress()),0)
            self.assertIn('备份',dialog.call_args.args[0])
            self.assertEqual(list(Path(temp).iterdir()),[])

    def test_unmatched_adb_does_not_open_restore_picker(self):
        args=SimpleNamespace(check_package=False,interactive=True,resume_application=None,
                             check_continuation=None,restore=None,skip_system_backup=False,preflight=False)
        with TemporaryDirectory() as temp, patch.dict(os.environ,LOCALAPPDATA=temp,ZX300_RESTORE_DIRECTORY=''), \
             patch.object(host.c,'windll',create=True) as win, \
             patch.object(host,'check_package',return_value={}), \
             patch.object(windows,'mounted_device',return_value=None,create=True), \
             patch.object(player.Player,'shell',return_value=''), \
             patch.object(player,'run',return_value=b'List of devices attached\nPLAYER_1\tdevice\n'), \
             patch.object(windows,'restore_directory',side_effect=AssertionError('file picker'),create=True):
            win.shell32.IsUserAnAdmin.return_value=True
            with self.assertRaisesRegex(ValueError,'旧版|已安装|安装记录'):
                host.run(args,host.Progress())

    def test_only_detected_restored_system_can_request_a_folder(self):
        from unittest.mock import Mock
        with patch.dict(os.environ,ZX300_RESTORE_DIRECTORY=''), \
             patch.object(windows,'restore_directory',return_value=Path('originals'),create=True):
            d=Mock()
            d.shell.return_value='restored'
            self.assertEqual(host.legacy_archive(d),Path('originals'))
            d.shell.return_value=''
            self.assertIsNone(host.legacy_archive(d))

    def test_clean_staging_no_music_or_sd_and_no_previous_request(self):
        import portable_factory as f
        with TemporaryDirectory() as temp:
            root=Path(temp)
            current=media(root)
            with patch.object(windows,'first_volume',return_value=current),patch.object(windows,'flush'):
                f.stage('tool',current,'e'*16,'f'*64,b'fixture',sha(b'fixture'),1024)
            self.assertEqual({p.name for p in root.iterdir()},
                             {'.zx300-native-update.lock','.zx300-remix-setup-token','ZX300-FIRST-'+'e'*16})
            self.assertEqual((root/'.zx300-remix-setup-token').read_bytes(),b'f'*64)
            self.assertEqual((root/('ZX300-FIRST-'+'e'*16)/'challenge').read_bytes(),b'f'*64)
            self.assertFalse((root/'NW_WM_FW.UPG').exists())

    def test_reject_prior_material_or_swapped_storage_even_when_sd_empty(self):
        import portable_factory as f
        for name in ('RX'+'3'*16,'ZX300-Remix.request.old','ZX300-RESTORE-id','.zx300-old',
                     'NW_WM_FW.UPG','CFW','.wiliwili-zx300','.astrapod-zx300','userdata','steps'):
            with self.subTest(name=name), TemporaryDirectory() as temp:
                root=Path(temp)
                (root/name).write_bytes(b'old')
                with self.assertRaises(ValueError):
                    f.check_root(root)
                self.assertEqual((root/name).read_bytes(),b'old')
        for field,value in [('device_sha256','d'*64),('usb_serial_sha256','e'*64),
                            ('model','0x23000006'),('free',100),('allocation',512),
                            ('selection',('D:',Path('D:/'),('other',)))]:
            with self.subTest(field=field),TemporaryDirectory() as temp:
                root=Path(temp)
                current=media(root)
                with patch.object(windows,'first_volume',return_value=dict(current,**{field:value})):
                    with self.assertRaises(ValueError):
                        f.stage('tool',current,'e'*16,'f'*64,b'fixture',sha(b'fixture'),1024)
                self.assertEqual(list(root.iterdir()),[])

    def test_clean_image_guards_and_budget(self):
        import portable_factory as f
        from portable_contract import factory_guards
        from portable_package import plan
        manifest=dict(files={'contents/.wiliwili-zx300/ca.pem':dict(size=3072)})
        for policy in ('full','explicit-skip'):
            args=dict(id='e'*16,nonce='f'*64,device_sha256='a'*64,usb_serial_sha256='b'*64,
                      policy=policy,model_id=MODEL)
            commands='\n'.join(factory_guards(args))
            for value in [BOOT,SYSTEM,sha(b'f'*64),'battery','/data/zx300-*','.zx300-remix-setup-token',
                          '/contents/RX','sony-before','libAudioAnalyzerService.so','flock']:
                self.assertIn(value,commands)
            self.assertNotIn('stock-verification.json',commands)
            self.assertGreaterEqual(f.budget(manifest,32768,policy)['required'],
                                    plan(manifest,32768,policy)['required']+8*MIB)
            for bad in [dict(model_id='0x23000007'),dict(nonce='..'),dict(policy='skip'),dict(id='x')]:
                with self.assertRaises(ValueError):
                    factory_guards(dict(args,**bad))

    def test_first_source_is_not_a_prior_transaction(self):
        import portable_factory as f
        with TemporaryDirectory() as temp:
            root=Path(temp)
            data=media(root)
            manifest=dict(files={'contents/.wiliwili-zx300/ca.pem':dict(size=3072)})
            with patch.object(f,'image_for',return_value=b'firmware'):
                item=f.prepare(root,manifest,data,'full')
            state=item['state']
            self.assertEqual(state['source'],'factory')
            self.assertIsNone(state['parent'])
            self.assertIsNone(item['prior'])
            self.assertNotIn('release',item['profile'])
            self.assertNotIn('history_sha256',item['profile'])
            self.assertNotIn('stock_verification',item['proof'])
            self.assertEqual(item['profile']['installed_receipt_sha256'],
                             sha(host.canonical(item['record']['receipt'])))
            self.assertEqual(item['record']['receipt']['originals']['appcfg'],STOCK[APP])
            self.assertFalse(host.summary(item)['flash_started'])
            self.assertIsNone(host.summary(item)['battery'])

    def test_factory_ack_checks_both_identities_and_only_internal_storage(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            ident='4'*16
            tx=root/('RX'+ident)
            tx.mkdir()
            (tx/'state').write_bytes(b'committed\n')
            (tx/'result.txt').write_bytes(b'expected')
            (tx/'request.txt').write_bytes(b'request')
            info=media(root)
            for actual in [dict(info,device_sha256='c'*64),dict(info,usb_serial_sha256='d'*64),info]:
                with patch.object(windows,'first_volume',return_value=actual), \
                     patch.object(windows,'volume',side_effect=AssertionError('legacy search')), \
                     patch.object(windows,'flush'):
                    def acknowledge():
                        windows.acknowledge(None,'b'*64,ident,b'request',b'expected',timeout=1,device='a'*64)
                    if info!=actual:
                        with self.assertRaises(ValueError):
                            acknowledge()
                        self.assertFalse((tx/'host-confirmed.txt').exists())
                    else:
                        acknowledge()
                        self.assertEqual((tx/'host-confirmed.txt').read_bytes(),b'expected')

    def test_first_boot_waits_for_this_stage_and_not_old_application(self):
        import portable_commit as commit
        from unittest.mock import Mock
        d=Mock(serial_digest='a'*64)
        d.shell.side_effect=['first-normal-boot','ready']
        marker='/contents/ZX300-FIRST-'+'e'*16+'/stage2-committed'
        with patch.object(commit,'unique',return_value=d):
            self.assertIs(commit.wait_player('adb','a'*64,None,marker,first=True),d)
            with self.assertRaises(ValueError):
                commit.wait_player('adb','a'*64,None,'/contents/RXbad/state',first=True)
        checks=d.shell.call_args.args[0]
        self.assertIn('test -f '+marker,checks)
        self.assertIn('test ! -e /data/zx300-remix-first',checks)
        self.assertNotIn('test -f /data/zx300-remix-first/complete',checks)

    def test_preflight_explicitly_defers_unobservable_device_checks(self):
        import portable_factory as f
        with TemporaryDirectory() as temp:
            root=Path(temp)
            data=media(root)
            manifest=dict(files={'contents/.wiliwili-zx300/ca.pem':dict(size=3072)})
            for free in (100,3*1024**3):
                with patch.object(f,'image_for',return_value=b'firmware'):
                    item=f.prepare(root,manifest,dict(data,free=free),'explicit-skip')
                report=host.summary(item)
                self.assertFalse(report['can_install'])
                self.assertEqual(report['can_stage'],free>100)
                self.assertTrue(report['requires_device_verification'])
                self.assertEqual(report['system_backup'],'explicit-skip')
                self.assertEqual(list(root.iterdir()),[])


if __name__=='__main__':
    unittest.main()
