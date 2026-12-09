import importlib.util,sys,unittest,tempfile,hashlib,json,subprocess
from unittest.mock import Mock,patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'installer/firmware'))
spec=importlib.util.find_spec('host')
if spec:import host
else:host=None
class Host(unittest.TestCase):
 def test_shipped_isolated_python_entrypoint_can_import_reconciler(self):
  r=subprocess.run([sys.executable,'-I',str(Path(host.__file__).resolve()),'--help'],capture_output=True,text=True,timeout=20)
  self.assertEqual(r.returncode,0,r.stderr)
 def test_coordinator_exists(self):self.assertIsNotNone(host,'missing EXE host coordinator')
 @unittest.skipUnless(spec,'not implemented')
 def test_remote_error_and_missing_marker_rejected(self):
  for s in ('looks good','good\nZXFW_RC:1','ZXFW_RC:0\ntrailing'):
   with self.assertRaises(RuntimeError):host.decode_shell(s)
 @unittest.skipUnless(spec,'not implemented')
 def test_remote_success(self):self.assertEqual(host.decode_shell('hello\r\nZXFW_RC:0\r\n'),'hello')
 def coordinator(self,root,phase='preparing'):
  c=host.Coordinator.__new__(host.Coordinator)
  c.work=Path(root);c.jpath=c.work/'journal.json';c.bundle=c.work/'bundle';c.bundle.mkdir(exist_ok=True)
  for n in ('engine.sh','rollback.sh','manifest.json','NW_WM_FW.UPG'):(c.bundle/n).write_bytes(b'package')
  c.p={'manifest_sha256':'a'*64};c.j={'phase':phase,'package':'test'};c.tx='/contents/ZX300-FW-0123456789abcdef'
  c.m={'files':[{'path':'launcher','before':hashlib.sha256(b'original').hexdigest()}]}
  c.admission=Mock();c.preflight=Mock();c.shell=Mock(return_value='');c.stage_file=Mock()
  def pull(*args,**kwargs):(Path(kwargs['cwd'])/args[2]).write_bytes(b'original')
  c.adb_run=Mock(side_effect=pull)
  return c
 def test_resume_partial_backup_and_device_staging_preserves_completed_original(self):
  with tempfile.TemporaryDirectory() as root:
   c=self.coordinator(root);backup=c.work/'originals';backup.mkdir();(backup/'0.part').write_bytes(b'orig')
   c.stage_file.side_effect=RuntimeError('disconnect')
   with self.assertRaisesRegex(RuntimeError,'disconnect'):c.prepare()
   self.assertEqual(c.j['phase'],'host-backup-verified');self.assertEqual((backup/'0').read_bytes(),b'original')
   d=self.coordinator(root,'host-backup-verified');d.prepare()
   d.adb_run.assert_not_called();self.assertEqual(d.j['phase'],'staged')
 def test_resume_rejects_corrupt_completed_backup_and_unknown_transaction(self):
  with tempfile.TemporaryDirectory() as root:
   c=self.coordinator(root);backup=c.work/'originals';backup.mkdir();(backup/'0').write_bytes(b'corrupt')
   with self.assertRaisesRegex(RuntimeError,'backup changed'):c.prepare()
   c.stage_file.assert_not_called();c.adb_run.assert_not_called()
   (backup/'0').write_bytes(b'original')
   c.shell.side_effect=lambda s: c.tx+'/state' if 'find '+c.tx+' -mindepth' in s else ''
   with self.assertRaisesRegex(RuntimeError,'Unknown device transaction'):c.prepare()
   c.stage_file.assert_not_called()
 def test_resume_after_activation_never_repeats_trigger(self):
  with tempfile.TemporaryDirectory() as root:
   c=self.coordinator(root,'activation-requested');c.wait=Mock();c.activate=Mock();c.resume()
   c.wait.assert_called_once();c.activate.assert_not_called();c.shell.assert_not_called()
 def test_staging_rejects_different_existing_file(self):
  with tempfile.TemporaryDirectory() as root:
   c=self.coordinator(root);c.shell=Mock(return_value='EXISTS');c.digest=Mock(return_value='bad');c.push=Mock()
   with self.assertRaisesRegex(RuntimeError,'refusing overwrite'):host.Coordinator.stage_file(c,c.bundle/'engine.sh','/contents/owned')
   c.push.assert_not_called()
 def test_adb_transfer_uses_relative_name_under_unicode_working_directory(self):
  with tempfile.TemporaryDirectory(prefix='固件-') as root:
   c=self.coordinator(root);c.adb_run=Mock();c.digest=Mock(return_value=host.sha(c.bundle/'engine.sh'))
   c.push(c.bundle/'engine.sh','/tmp/owned')
   args,kw=c.adb_run.call_args
   self.assertEqual(args,('push','engine.sh','/tmp/owned'));self.assertEqual(kw['cwd'],c.bundle.resolve())
 def test_postflight_does_not_require_idle_battery_or_free_space(self):
  with tempfile.TemporaryDirectory() as root:
   c=self.coordinator(root);c.connect=Mock();c.push=Mock();c.digest=Mock(return_value=c.m['files'][0]['before']);c.m['files'][0]['mode']='755'
   seen=[]
   def shell(s):
    seen.append(s)
    if 'nvpflag' in s:return '0xFFFFFFFF'
    if 'nvpstr' in s:return 'NW_WM_FW'
    if '/proc/mounts' in s:return 'ro,noatime'
    if 'stat -c %a' in s:return '755'
    return ''
   c.shell=Mock(side_effect=shell)
   host.Coordinator.admission(c,postflight=True)
   self.assertFalse(any('capacity' in s or '/proc/asound' in s or 'df -k' in s for s in seen))
 def test_preflight_accepts_only_exact_bound_failed_upg(self):
  with tempfile.TemporaryDirectory() as root:
   c=self.coordinator(root,'new');c.preflight=lambda:host.Coordinator.preflight(c)
   c.m['route']='installed-remix-file-upgrade';c.p['upg_sha256']='new'
   c.m['predecessor']={'files':{'package.bin':'old'}}
   c.digest=Mock(return_value='old')
   c.shell=Mock(return_value='PRESENT')
   self.assertTrue(c.preflight()['passed'])
   c.digest.return_value='foreign'
   with self.assertRaisesRegex(RuntimeError,'Published UPG'):c.preflight()
 def test_legacy_bundle_rejected_before_device_access(self):
  with tempfile.TemporaryDirectory() as root:
   root=Path(root);bundle=root/'bundle';bundle.mkdir()
   (bundle/'manifest.json').write_text(json.dumps({'schema':1}))
   (bundle/'package.json').write_text(json.dumps({'files':{'manifest.json':host.sha(bundle/'manifest.json')},'manifest_sha256':host.sha(bundle/'manifest.json')}))
   with self.assertRaisesRegex(RuntimeError,'schema 2'):host.Coordinator(bundle,'invalid-adb',root/'tx')
 @unittest.skipUnless(Path('C:/Program Files/Git/bin/bash.exe').exists(),'Git Bash required')
 def test_publication_preserves_old_bytes_and_rejects_unknown_or_corrupt_archive(self):
  with tempfile.TemporaryDirectory(prefix='fwpub-') as root:
   root=Path(root);c=self.coordinator(root);(root/'contents').mkdir();(root/'data').mkdir()
   tx=root/'contents/new';tx.mkdir();(tx/'package.bin').write_bytes(b'new')
   published=root/'contents/NW_WM_FW.UPG';published.write_bytes(b'old')
   c.tx='/contents/new';c.p['upg_sha256']=hashlib.sha256(b'new').hexdigest()
   c.m['predecessor']={'files':{'package.bin':hashlib.sha256(b'old').hexdigest()}}
   def unix(p):
    p=p.resolve().as_posix();return '/'+p[0].lower()+p[2:]
   mock=root/'busy';mock.write_text('#!/bin/sh\ncmd="$1";shift\ncase "$cmd" in flock|sync) exit 0;; esac\nexec "$cmd" "$@"\n',newline='\n')
   def shell(code):
    code=code.replace('/xbin/busybox','"'+unix(mock)+'"').replace('/contents',unix(root/'contents')).replace('/data',unix(root/'data'))
    p=root/'publish.sh';p.write_text('export PATH=/usr/bin:/bin\nset -eu\n'+code,newline='\n')
    r=subprocess.run(['C:/Program Files/Git/bin/bash.exe',unix(p)],capture_output=True,timeout=30)
    if r.returncode:raise RuntimeError('publish rejected')
   c.shell=shell
   c.publish();self.assertEqual(published.read_bytes(),b'new');self.assertEqual((tx/'superseded.UPG').read_bytes(),b'old')
   c.publish();self.assertEqual((tx/'superseded.UPG').read_bytes(),b'old')
   published.write_bytes(b'foreign')
   with self.assertRaises(RuntimeError):c.publish()
   self.assertEqual(published.read_bytes(),b'foreign')
   published.write_bytes(b'old');(tx/'superseded.UPG').write_bytes(b'corrupt')
   with self.assertRaises(RuntimeError):c.publish()
   self.assertEqual(published.read_bytes(),b'old')
if __name__=='__main__':unittest.main()
