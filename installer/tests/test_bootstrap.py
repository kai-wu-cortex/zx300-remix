from pathlib import Path
import argparse,importlib.util,json,shutil,subprocess,sys,tarfile,tempfile,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'installer'))
import setup_walkman_one as w

class Bootstrap(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
 def tearDown(self):self.tmp.cleanup()
 def test_overlay_reproducible_and_only_authored_scripts(self):
  p=self.root/'one';q=self.root/'two';w.overlay(p);w.overlay(q)
  self.assertEqual(p.read_bytes(),q.read_bytes())
  with tarfile.open(p) as t:
   self.assertEqual(t.getnames(),['run.sh','enable-adb.sh'])
   self.assertTrue(all(m.isfile() and m.mode==0o755 for m in t))
   for m in t:self.assertNotIn(b'\r',t.extractfile(m).read(),'Device shell scripts must retain Unix line endings on Windows')
 @unittest.skipUnless(shutil.which('sh'),'Shell syntax is checked by Linux CI')
 def test_scripts_parse(self):
  for n in ['run.sh','enable-adb.sh']:subprocess.run(['sh','-n',str(ROOT/'installer/bootstrap'/n)],check=True)
 def test_model_rejects_spoofed_or_other_families(self):
  for value in ['0x21000001','0x23000005','0x23000004extra']:
   with patch.object(w,'command',return_value='Model ID: '+value+'\n'):
    with self.assertRaises(ValueError):w.model('tool','E:')
 def test_model_accepts_only_exact_result(self):
  with patch.object(w,'command',return_value='Model ID: 0x23000004\n'):self.assertEqual(w.model('tool','E:'),'0x23000004')
  with patch.object(w,'command',return_value='Model ID: 0x23000004\nModel ID: 0x23000006\n'):
   with self.assertRaises(ValueError):w.model('tool','E:')
 def test_serial_required(self):
  with patch.object(w,'command',return_value='Serial number: \n'):
   with self.assertRaises(ValueError):w.usb_serial('tool','E:')
 def test_staging_refuses_foreign_update(self):
  device=self.root/'device';device.mkdir();(device/'NW_WM_FW.UPG').write_bytes(b'user file')
  with self.assertRaises(ValueError):w.stage_files(device,self.root,'a'*64)
  self.assertEqual((device/'NW_WM_FW.UPG').read_bytes(),b'user file')
 def test_journal_rejects_injected_token(self):
  p=self.root/'state.json';p.write_text(json.dumps({'schema':1,'stage':'prepared','model':'0x23000004','token':'../../elsewhere'}))
  with self.assertRaises(ValueError):w.load(p)
 def test_multiple_adb_devices_are_not_probed(self):
  with patch.object(w,'command',return_value='List of devices attached\none\tdevice\ntwo\tdevice\n'),patch.object(w.full,'FullDevice') as dev:
   with self.assertRaises(ValueError):w.wait_adb('adb',{},2)
   dev.assert_not_called()
 def orchestration(self,resume=False,trigger_error=False,skip=False):
  out=self.root/'work';out.mkdir();dev=self.root/'volume';dev.mkdir();stock=self.root/'stock';stock.mkdir();(stock/'backup').write_bytes(b'backup')
  target=out/'full.zip';target.write_bytes(b'full')
  a=argparse.Namespace(work_dir=out,drive='E:',stock_backup=stock,core=None,adb='adb',timeout=1,apply=True,interactive=False)
  journal=out/'setup-state.json'
  if skip:a.base='stock';a.skip_system_backup=True;a.stock_backup=None;a.manual_stock_override=True
  if resume:w.save(journal,{'schema':1,'stage':'trigger-attempted','token':'a'*64,'model':'0x23000004','drive':'E:','bundle_sha256':w.file_sha(target)})
  def stage(root,path,token):
   (dev/w.TOKEN_FILE).write_text(token)
   for n in ['NW_WM_FW.UPG','userdata.tar.gz']:(out/n).write_bytes(b'new');(dev/n).write_bytes(b'new')
  calls=[]
  def command(args):
   if 'do_fw_upgrade' in args:
    self.assertEqual(w.load(journal)['stage'],'trigger-attempted');calls.append('trigger')
    if trigger_error:raise ValueError('USB disconnected after sending command')
   return ''
  with patch.object(w.sys,'platform','win32'),patch.object(w.shutil,'which',return_value='adb'),patch.object(w,'prepare',return_value=(target,'scsi')),patch.object(w,'volume',return_value=dev),patch.object(w,'model',return_value='0x23000004'),patch.object(w,'usb_serial',return_value='fixture'),patch.object(w,'stage_files',side_effect=stage),patch.object(w,'flush_volume'),patch.object(w,'command',side_effect=command),patch.object(w,'wait_adb',side_effect=ValueError('waiting stopped')):
   with self.assertRaises(ValueError):w.run(a)
  self.assertEqual(calls,[] if resume else ['trigger'])
  self.assertIn(w.load(journal)['stage'],['trigger-attempted','waiting-adb'])
  if skip:
   saved=w.load(journal);self.assertIsNone(saved['stock_backup']);self.assertTrue(saved['skip_system_backup']);self.assertTrue(saved['manual_stock_override'])
 def test_stock_skip_records_policy_without_fake_backup(self):self.orchestration(skip=True)
 def test_trigger_is_journaled_before_usb_write(self):self.orchestration()
 def test_uncertain_trigger_not_repeated(self):self.orchestration(resume=True)
 def test_disconnect_keeps_uncertain_state(self):self.orchestration(trigger_error=True)
 def test_adb_install_activation_and_completed_resume(self):
  out=self.root/'work';out.mkdir();target=out/'full.zip';target.write_bytes(b'full')
  state={'schema':1,'stage':'waiting-adb','token':'a'*64,'model':'0x23000004','drive':'E:','bundle_sha256':w.file_sha(target)}
  w.save(out/'setup-state.json',state)
  a=argparse.Namespace(work_dir=out,drive=None,stock_backup=None,core=None,adb='adb',timeout=1,apply=True,interactive=False)
  class Device:
   prefix=['adb','-s','fixture']
   def pull(self,remote,local):local.write_bytes(b'boot')
   def shell(self,cmd):
    if cmd.startswith('cat /contents/'):return 'a'*64
    if 'sha256sum' in cmd:return w.hashlib.sha256(b'boot').hexdigest()+'  boot-before.img'
    return ''
  device=Device()
  with patch.object(w.sys,'platform','win32'),patch.object(w.shutil,'which',return_value='adb'),patch.object(w,'prepare',return_value=(target,'scsi')) as prepare,patch.object(w,'wait_adb',return_value=device),patch.object(w.full,'FullDevice',return_value=device),patch.object(w.full,'check',return_value=state['model']),patch.object(w.full,'idle'),patch.object(w.full,'install') as install,patch.object(w.subprocess,'run') as reboot,patch.object(w.time,'sleep'):
   w.run(a)
   self.assertEqual([c.args[-1] for c in install.call_args_list],[False,True])
   reboot.assert_called_once_with(['adb','-s','fixture','reboot'],check=True,timeout=30)
   self.assertEqual(w.load(out/'setup-state.json')['stage'],'verified')
   w.run(a)
   self.assertEqual(prepare.call_count,1);self.assertEqual(reboot.call_count,1)

if __name__=='__main__':unittest.main()
