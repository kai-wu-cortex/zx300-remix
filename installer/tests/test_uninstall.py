from pathlib import Path
import hashlib,io,json,os,shutil,subprocess,sys,tarfile,tempfile,unittest
from unittest.mock import Mock,patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'installer'))
import remix_uninstall as u
from test_first_install import BB


def fixture(stage='prepared'):
    return {'schema':1,'stage':stage,'token':'a'*32,'model_id':'0x23000004','base':'stock',
            'upg_sha256':u.UPG_HASH['stock'],'device_sha256':hashlib.sha256(b'fixture').hexdigest(),
            'originals':{'wampy':'b'*64,'appcfg':'c'*64},'vendor_originals':{p:'d'*64 for p in u.VENDOR_FILES}}


class Uninstall(unittest.TestCase):
    def test_uninstall_requires_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            detect=Mock()
            with self.assertRaises(ValueError):u.run(Path(tmp),{'confirmed':True},detect,Mock(),Mock())
            detect.assert_not_called()

    def test_hostile_journal_never_becomes_device_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'uninstall-state.json'
            for changes in ({'token':'../elsewhere'},{'stage':'flash-again'},{'base':'other'}, {'vendor_originals':{'/system/evil;reboot':'d'*64}}):
                u.save(path,dict(fixture(),**changes))
                with self.assertRaises(ValueError):u.load(path)

    def test_uncertain_trigger_is_never_repeated(self):
        for stage in ('trigger-attempted','awaiting-stock','verified-adb','user-confirmed'):
            with tempfile.TemporaryDirectory() as tmp,patch.object(u.subprocess,'run') as command:
                root=Path(tmp);u.save(root/'uninstall-state.json',fixture(stage));detect=Mock()
                u.run(root,{'confirmed':True,'uninstall_ack':True},detect,Mock(),Mock())
                detect.assert_not_called();command.assert_not_called()

    def test_trigger_intent_is_durable_before_lost_usb_reply(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);journal=root/'uninstall-state.json';state=fixture('removed')
            directory=root/'uninstall'/state['token'];directory.mkdir(parents=True)
            (directory/'boot-before.img').write_bytes(b'boot');state['boot_backup_sha256']=u.file_sha(directory/'boot-before.img')
            u.save(journal,state)
            d=Mock();d.prefix=['adb','-s','fixture']
            def command(*args,**kwargs):
                self.assertEqual(u.load(journal)['stage'],'trigger-attempted')
                self.assertEqual(args[0][-1],'nvpflag fup 0x70555766 && sync && reboot')
                raise subprocess.TimeoutExpired('adb',30)
            with patch.object(u.shared.full,'FullDevice',return_value=d),patch.object(u,'same_device'),patch.object(u,'exists',side_effect=lambda dev,p:p.endswith('NW_WM_FW.UPG')),patch.object(u,'digest',side_effect=lambda dev,p:'d'*64 if p.endswith('_vendor') else u.UPG_HASH['stock']),patch.object(u.subprocess,'run',side_effect=command) as run:
                u.run(root,{'confirmed':True,'uninstall_ack':True},lambda:{'mode':'adb','kind':'wampy-ready','serial':'fixture'},lambda:'adb',Mock())
                self.assertEqual(u.load(journal)['stage'],'awaiting-stock');self.assertEqual(run.call_count,1)
                u.run(root,{'confirmed':True,'uninstall_ack':True},Mock(),Mock(),Mock());self.assertEqual(run.call_count,1)

    def test_failed_removal_never_triggers_firmware(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);state=fixture('ready');directory=root/'uninstall'/state['token'];directory.mkdir(parents=True)
            (directory/'boot-before.img').write_bytes(b'boot');state['boot_backup_sha256']=u.file_sha(directory/'boot-before.img')
            u.save(root/'uninstall-state.json',state);d=Mock();d.prefix=['adb','-s','fixture'];d.shell.side_effect=ValueError('interrupted')
            with patch.object(u.shared.full,'FullDevice',return_value=d),patch.object(u.shared.full,'idle'),patch.object(u,'same_device'),patch.object(u,'digest',side_effect=lambda dev,p:'d'*64 if p.endswith('_vendor') else u.file_sha(directory/'remove-remix.sh')),patch.object(u.subprocess,'run') as command:
                with self.assertRaises(ValueError):u.run(root,{'confirmed':True,'uninstall_ack':True},lambda:{'mode':'adb','kind':'installed','serial':'fixture'},lambda:'adb',Mock())
                command.assert_not_called();self.assertEqual(u.load(root/'uninstall-state.json')['stage'],'removing')

    def test_official_202_uninstall_preflight_checks_current_and_original(self):
        for sha in (u.firmware.ZX300_202_SHA256,'a'*64):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);upg=root/'test.upg';upg.write_bytes(b'fixture')
                d=Mock();d.prefix=['adb','-s','fixture']
                def shell(command):
                    if 'md5sum' in command:return u.firmware.ZX300_202_MD5+'  app'
                    if 'sha256sum' in command:return sha+'  app'
                    if 'df -k' in command:return '262144'
                    return ''
                d.shell.side_effect=shell
                with patch.object(u.shared.full,'check',return_value='0x23000004'),patch.object(u.shared.full,'storage_ready'),patch.object(u.shared.full,'idle'),patch.object(u,'exists',side_effect=lambda dev,p:p=='/contents/DevIcon.fil'),patch.object(u,'digest',return_value='d'*64),patch.object(u,'originals',return_value=({'wampy':'b'*64,'appcfg':'c'*64},'fixture')),patch.object(u,'package',return_value=upg) as package:
                    if sha==u.firmware.ZX300_202_SHA256:
                        result=u.preflight(d,root);self.assertEqual(result['base'],'stock')
                        self.assertTrue(any('sha256sum '+u.firmware.PLAYER+'_vendor' in c.args[0] for c in d.shell.call_args_list))
                    else:
                        with self.assertRaises(ValueError):u.preflight(d,root)
                        package.assert_not_called()
                    d.push.assert_not_called()

    def test_official_202_restoration_confirmation_requires_matching_sha(self):
        for sha in (u.firmware.ZX300_202_SHA256,'a'*64):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);journal=root/'uninstall-state.json';u.save(journal,fixture('awaiting-stock'))
                d=Mock()
                def shell(command):
                    if 'md5sum' in command:return u.firmware.ZX300_202_MD5+'  app'
                    if 'sha256sum' in command:return sha+'  app'
                    if command=='cat /contents/'+u.TOKEN_FILE:return 'a'*32
                    return ''
                d.shell.side_effect=shell
                with patch.object(u.shared.full,'FullDevice',return_value=d),patch.object(u,'digest',side_effect=lambda dev,p:'c'*64 if p=='/'+u.APPCFG else 'd'*64):
                    call=lambda:u.confirm(root,{'confirmed':True,'stock_confirmed':True},lambda:{'mode':'adb','serial':'fixture','model_id':'0x23000004'},Mock(),Mock())
                    if sha==u.firmware.ZX300_202_SHA256:call();self.assertEqual(u.load(journal)['stage'],'verified-adb')
                    else:
                        with self.assertRaises(ValueError):call()
                        self.assertEqual(u.load(journal)['stage'],'awaiting-stock')
                    d.push.assert_not_called()

    def test_missing_vendor_original_stops_preflight(self):
        d=Mock();d.prefix=['adb','-s','fixture'];d.shell.side_effect=ValueError('missing backup')
        with tempfile.TemporaryDirectory() as tmp,patch.object(u.shared.full,'check',return_value='0x23000004'),patch.object(u.shared.full,'storage_ready'),patch.object(u.shared.full,'idle'),patch.object(u,'exists',return_value=False),patch.object(u,'digest',return_value='609961954aed9d7e9fbbd9924be8018c'),patch.object(u,'package') as package,patch.object(u.firmware,'check_player'):
            with self.assertRaises(ValueError):u.preflight(d,Path(tmp))
            package.assert_not_called();d.push.assert_not_called()

    def test_changed_vendor_backup_or_missing_boot_prevents_trigger(self):
        for changed in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);u.save(root/'uninstall-state.json',fixture('removed'))
                d=Mock();d.prefix=['adb','-s','fixture']
                with patch.object(u.shared.full,'FullDevice',return_value=d),patch.object(u,'same_device'),patch.object(u,'digest',return_value='e'*64 if changed else 'd'*64),patch.object(u.subprocess,'run') as command:
                    with self.assertRaises(ValueError):u.run(root,{'confirmed':True,'uninstall_ack':True},lambda:{'mode':'adb','serial':'fixture'},lambda:'adb',Mock())
                    command.assert_not_called();d.push.assert_not_called()
                    self.assertEqual(u.load(root/'uninstall-state.json')['stage'],'removed')

    def test_different_device_is_rejected_before_read_or_write(self):
        d=Mock();d.prefix=['adb','-s','another-device']
        with self.assertRaises(ValueError):u.same_device(d,fixture())
        d.shell.assert_not_called();d.push.assert_not_called()

    def test_legacy_config_only_reverses_known_sony_entry(self):
        self.assertEqual(u.stock_config(b'name: Sony\ncommand: ZX300NativeUI\n',True),b'name: Sony\ncommand: HgrmMediaPlayerApp\n')
        for data in (b'command: other\n',b'command: HgrmMediaPlayerApp\ncommand: other\n',b'command: /system/vendor/other\n'):
            with self.assertRaises(ValueError):u.stock_config(data,True)
        with self.assertRaises(ValueError):u.stock_config(b'command: ZX300NativeUI\n')

    def test_upstream_package_members_and_digest_are_pinned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);archive=root/'fixture.tar.gz'
            with tarfile.open(archive,'w:gz') as tar:
                item=tarfile.TarInfo('NW_WM_FW.UPG');item.size=3;tar.addfile(item,io.BytesIO(b'bad'))
            with patch.object(u.offline,'dependency',return_value=archive):
                with self.assertRaises(ValueError):u.package('stock',root)
            self.assertFalse((root/'NW_WM_FW.UPG').exists())

    def test_storage_confirmation_binds_token_and_does_not_claim_hash_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);drive=root/'volume';drive.mkdir();journal=root/'uninstall-state.json';u.save(journal,fixture('awaiting-stock'))
            (drive/u.TOKEN_FILE).write_text('a'*32)
            with patch.object(u,'Path',return_value=drive):
                u.confirm(root,{'confirmed':True,'stock_confirmed':True},lambda:{'mode':'storage','drive':'E:','model_id':'0x23000004'},Mock(),Mock())
            self.assertEqual(u.load(journal)['stage'],'user-confirmed')
            for block in ('wrong-token','CFW','NW_WM_FW.UPG'):
                u.save(journal,fixture('awaiting-stock'))
                (drive/u.TOKEN_FILE).write_text('wrong' if block=='wrong-token' else 'a'*32)
                if block!='wrong-token':(drive/block).touch()
                with patch.object(u,'Path',return_value=drive):
                    with self.assertRaises(ValueError):u.confirm(root,{'confirmed':True,'stock_confirmed':True},lambda:{'mode':'storage','drive':'E:','model_id':'0x23000004'},Mock(),Mock())
                if block!='wrong-token':(drive/block).unlink()
                self.assertEqual(u.load(journal)['stage'],'awaiting-stock')


@unittest.skipUnless(shutil.which('sh') and os.name!='nt','Device shell transaction exercised on POSIX CI')
class RemovalTransaction(unittest.TestCase):
    def exercise(self,fail=False):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);token='a'*32;remote=root/'contents/ZX300-Remix-Uninstall'/token
            remote.mkdir(parents=True);(remote/'token').write_text(token)
            for name,data in [('wampy',b'original-wampy'),('appcfg',b'command: HgrmMediaPlayerApp\n')]: (remote/name).write_bytes(data)
            hashes={n:u.file_sha(remote/n) for n in ('wampy','appcfg')}
            for p,data in [(u.WAMPY,b'wrapper'),(u.APPCFG,b'command: ZX300NativeUI\n'),('proc/cmdline',b'icx_pm_helper.icx_modelid=0x23000004 rest\n'),('proc/asound/card0/pcm0p/sub0/status',b'closed\n')]:
                f=root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(data)
            (root/'tmp').mkdir();(root/'data').mkdir(exist_ok=True)
            (root/'init.wampy.rc').write_text('service wampy /bin/logwrapper '+str(root)+'/'+u.WAMPY+'\n  oneshot\n')
            samples={}
            for src,dest in u.archive_paths(token):
                p=root/src.lstrip('/');p.parent.mkdir(parents=True,exist_ok=True)
                p.mkdir();(p/'fixture').write_bytes(('private '+src).encode());samples[src]=(dest,(p/'fixture').read_bytes())
            bb=root/'busybox';bb.write_text(BB);bb.chmod(0o755)
            script=u.removal_script(token,hashes).replace(u.B,'__BB__')
            mappings={p:'__P'+str(i)+'__' for i,p in enumerate(['/system','/contents','/data','/proc','/tmp','/init.wampy.rc'])}
            for p,k in mappings.items():script=script.replace(p,k)
            for p,k in mappings.items():script=script.replace(k,str(root)+p)
            script=script.replace('__BB__',str(bb));env=dict(os.environ,MOCK_ROOT=str(root))
            script='getprop() { test "$1" = init.svc.wampy; echo stopped; }\n'+script
            if fail:env['FAIL_AT']=str(root/samples['/data/rockbox-zx300'][0].lstrip('/'))
            result=subprocess.run(['sh','-c',script],capture_output=True,text=True,env=env)
            self.assertEqual(result.returncode==0,not fail,result.stdout+result.stderr)
            self.assertIn('remount,ro',(root/'mount.log').read_text())
            if fail:
                self.assertFalse((remote/'removed').exists())
                result=subprocess.run(['sh','-c',script],capture_output=True,text=True,env=env)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertTrue((remote/'removed').exists())
            for src,(dest,data) in samples.items():
                self.assertFalse((root/src.lstrip('/')).exists());self.assertEqual((root/dest.lstrip('/')/'fixture').read_bytes(),data)
            self.assertEqual((root/u.APPCFG).read_bytes(),(remote/'appcfg').read_bytes())
            self.assertEqual((root/u.WAMPY).read_bytes(),(remote/'wampy').read_bytes())
            again=subprocess.run(['sh','-c',script],capture_output=True,text=True,env=env)
            self.assertEqual(again.returncode,0,again.stdout+again.stderr)
    def test_remove_preserves_user_data_and_repeated_run(self):self.exercise()
    def test_partial_move_resumes_without_overwriting_archives(self):self.exercise(True)

if __name__=='__main__':unittest.main()
