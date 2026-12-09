"""Opt-in actual BusyBox tests, restricted to newly-created /tmp directories."""
import hashlib,importlib.util,json,os,subprocess,sys,tempfile,unittest,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
spec=importlib.util.find_spec('firmware_transaction')
if spec:
 import firmware_transaction as tx
else:tx=None

class Contract(unittest.TestCase):
 def test_engine_implemented(self):self.assertIsNotNone(tx,'missing durable firmware transaction generator')

@unittest.skipUnless(os.environ.get('ZX300_TEST_ADB') and tx,'explicit USB test opt-in required')
class Device(unittest.TestCase):
 def setUp(self):
  self.adb=[os.environ['ZX300_TEST_ADB'],'-s',os.environ['ZX300_TEST_SERIAL']]
  self.busybox=os.environ.get('ZX300_TEST_BUSYBOX','/xbin/busybox')
  self.assertIn(self.busybox,('/xbin/busybox','/tmp/fw-recovery-bb-check/busybox'))
  if self.busybox!='/xbin/busybox':
   self.assertEqual(self.digest(self.busybox),'4c21e10a81a05827d4c9c503b4617c325db616fc031160c8b5b0e9d33994c808')
  self.root='/tmp/ft'+uuid.uuid4().hex[:10]
  self.local=tempfile.TemporaryDirectory();self.addCleanup(self.local.cleanup)
  self.files=[{'path':'a','before':hashlib.sha256(b'old-a').hexdigest(),'after':hashlib.sha256(b'new-a').hexdigest(),'size':5,'mode':'644'}, {'path':'b','before':hashlib.sha256(b'old-b').hexdigest(),'after':hashlib.sha256(b'new-b').hexdigest(),'size':5,'mode':'755'}]
  self.sh('mkdir '+self.root+' && mkdir '+self.root+'/sys '+self.root+'/tx '+self.root+'/tx/new; printf old-a > '+self.root+'/sys/a; printf old-b > '+self.root+'/sys/b; printf new-a > '+self.root+'/tx/new/a; printf new-b > '+self.root+'/tx/new/b')
 def sh(self,cmd):
  p=subprocess.run(self.adb+['shell',cmd+'; rc=$?; echo TEST_RC:$rc'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
  s=p.stdout.decode().replace('\r','');body,code=s.rsplit('TEST_RC:',1);return int(code.strip()),body.strip()
 def run_engine(self,hook=None,mode='apply'):
  code=tx.engine(self.files,system=self.root+'/sys',transaction=self.root+'/tx',checkpoint=hook,mode=mode)
  code=code.replace('B=/xbin/busybox','B='+self.busybox)
  p=Path(self.local.name)/'test.sh';p.write_text(code,encoding='utf-8',newline='\n')
  subprocess.run(self.adb+['push',str(p),self.root+'/test.sh'],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  return self.sh(self.busybox+' sh '+self.root+'/test.sh')
 def digest(self,p):return self.sh('/xbin/busybox sha256sum '+p)[1].split()[0]
 def test_commit_and_idempotence(self):
  self.assertEqual(self.run_engine()[0],0)
  for f in self.files:self.assertEqual(self.digest(self.root+'/sys/'+f['path']),f['after'])
  self.assertEqual(self.run_engine()[0],0)
 def test_corrupt_payload_rejected_before_backup(self):
  self.sh('printf bad > '+self.root+'/tx/new/b')
  self.assertNotEqual(self.run_engine()[0],0)
  self.assertEqual(self.digest(self.root+'/sys/a'),self.files[0]['before'])
 def test_interruption_restores_both_files(self):
  self.assertNotEqual(self.run_engine('write-0')[0],0)
  self.assertEqual(self.digest(self.root+'/sys/a'),self.files[0]['after'])
  self.assertEqual(self.run_engine()[0],10)
  for f in self.files:self.assertEqual(self.digest(self.root+'/sys/'+f['path']),f['before'])
  self.assertEqual(self.run_engine()[0],10)
 def test_corrupt_backup_stops_recovery(self):
  self.run_engine('write-0');self.sh('printf bad > '+self.root+'/tx/backup/1')
  self.assertNotEqual(self.run_engine()[0],0)
  self.assertEqual(self.digest(self.root+'/sys/a'),self.files[0]['after'])
 def test_unknown_target_stops_recovery(self):
  self.run_engine('write-0');self.sh('printf foreign > '+self.root+'/sys/b')
  self.assertNotEqual(self.run_engine()[0],0)
  self.assertEqual(self.sh('cat '+self.root+'/sys/b')[1],'foreign')
 def test_unknown_state_refused(self):
  self.sh('printf foreign > '+self.root+'/tx/state')
  self.assertNotEqual(self.run_engine()[0],0)
  self.assertEqual(self.digest(self.root+'/sys/a'),self.files[0]['before'])
 def test_unknown_temporary_file_refused(self):
  ident=hashlib.sha256(json.dumps(self.files,sort_keys=True).encode()).hexdigest()[:12]
  self.sh('printf foreign > '+self.root+'/sys/a.fw-'+ident)
  self.assertNotEqual(self.run_engine()[0],0)
 def test_interrupted_rollback_can_repeat(self):
  self.run_engine('write-1')
  self.assertNotEqual(self.run_engine('restore-0')[0],0)
  self.assertEqual(self.run_engine()[0],10)
  for f in self.files:self.assertEqual(self.digest(self.root+'/sys/'+f['path']),f['before'])
 def test_backup_interruption_can_finish(self):
  self.run_engine('backup-0');self.assertEqual(self.run_engine()[0],0)
 def test_before_rename_interruption_restores(self):
  self.run_engine('before-rename-0');self.assertEqual(self.run_engine()[0],10)
  for f in self.files:self.assertEqual(self.digest(self.root+'/sys/'+f['path']),f['before'])
 def test_new_file_removed_on_rollback(self):
  self.files[1]['before']=None;self.sh('/xbin/busybox rm '+self.root+'/sys/b')
  self.run_engine('write-1');self.assertEqual(self.run_engine()[0],10)
  self.assertNotEqual(self.sh('test -e '+self.root+'/sys/b')[0],0)
 def test_explicit_rollback_of_committed_update(self):
  self.assertEqual(self.run_engine()[0],0)
  self.assertEqual(self.run_engine(mode='rollback')[0],10)
  for f in self.files:self.assertEqual(self.digest(self.root+'/sys/'+f['path']),f['before'])
 def test_rollback_without_commit_rejected(self):
  self.assertNotEqual(self.run_engine(mode='rollback')[0],0)
  self.assertEqual(self.digest(self.root+'/sys/a'),self.files[0]['before'])
 def tearDown(self):
  # Test fixtures only; keep interrupted journals on the device for diagnosis.
  print('fixture retained:',self.root)

if __name__=='__main__':unittest.main()
