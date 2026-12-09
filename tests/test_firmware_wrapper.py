"""Run the generated recovery wrapper locally with fake privileged commands.

No ADB, device or NVP calls. Identity/stock interface guards are substituted;
the transaction dispatch, cleanup and exit logic are the generated real code.
"""
import hashlib,json,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import firmware_package as pkg
from test_firmware_package import manifest
BASH=Path('C:/Program Files/Git/bin/bash.exe')

def shpath(p):
 s=Path(p).resolve().as_posix()
 return '/'+s[0].lower()+s[2:] if len(s)>1 and s[1]==':' else s

@unittest.skipUnless(BASH.exists(),'Git Bash required for isolated wrapper execution')
class Wrapper(unittest.TestCase):
 def fixture(self,root,phase,deny=False,engine_rc=10):
  root=Path(root);payload=root/'payload';payload.mkdir();(payload/'network').mkdir()
  files=[]
  for name in sorted(pkg.OWNED):
   (payload/name).write_bytes(b'X');h=pkg.sha(b'X')
   files.append(dict(path=name,before=None if name=='firmware-updater.json' else h,after=h,size=1,mode='644'))
  m=manifest();m['files']=files
  package=pkg.build(m,payload,root/'bundle');wrapper=(root/'bundle/update.sh').read_text()
  wrapper=wrapper.replace(pkg.guards(m,recovery=True),': # mocked full device guard\n').replace(pkg.identity_guards(m,recovery=True),'false\n' if deny else ': # mocked early device guard\n')
  contents=root/'contents';contents.mkdir();tx=contents/('ZX300-FW-'+m['id']);tx.mkdir()
  for d in ('new','new/network','host-backup'):(tx/d).mkdir()
  for i,f in enumerate(files):
   if f['before']:(tx/'host-backup'/str(i)).write_bytes(b'X')
  (tx/'host-backup-complete').touch();(tx/'admission').write_text(package['manifest_sha256'])
  (tx/'state').write_text(phase);(tx/'package.bin').write_bytes(b'UPG');(contents/'NW_WM_FW.UPG').write_bytes(b'UPG')
  engine=b'#!/bin/sh\necho engine >> "'+shpath(root/'calls').encode()+b'"\nexit '+str(engine_rc).encode()+b'\n'
  (tx/'engine.sh').write_bytes(engine)
  wrapper=wrapper.replace(package['files']['engine.sh'],pkg.sha(engine))
  mock=root/'mock';mock.mkdir()
  def script(name,body):
   p=mock/name;p.write_text('#!/bin/sh\n'+body+'\n',newline='\n');return shpath(p)
  busy=script('busybox','cmd="$1"; shift\ncase "$cmd" in mount|umount) echo "$cmd $*" >> "'+shpath(root/'calls')+'"; exit 0;; pidof) exit 1;; sync) exit 0;; esac\nexec "$cmd" "$@"')
  nvp=script('nvpflag','echo "nvp $*" >> "'+shpath(root/'calls')+'"\nif test "$1" = -x; then echo 0x70555766; fi')
  nvpstr=script('nvpstr','echo NW_WM_FW')
  fwpchk=script('fwpchk','echo extraction >> "'+shpath(root/'calls')+'"\nexit 89')
  wrapper=wrapper.replace('B=/xbin/busybox','B="'+busy+'"').replace('/bin/nvpflag','"'+nvp+'"').replace('/bin/nvpstr','"'+nvpstr+'"').replace('/bin/fwpchk','"'+fwpchk+'"')
  wrapper=wrapper.replace('/contents',shpath(contents)).replace('/system',shpath(root/'system')).replace('/data',shpath(root/'data'))
  wrapper=wrapper.replace('set -eu','export PATH=/usr/bin:/bin\nset -eu',1)
  p=root/'wrapper.sh';p.write_text(wrapper,newline='\n');return p,tx
 def run_fixture(self,phase,deny=False,engine_rc=10):
  with tempfile.TemporaryDirectory(prefix='fwtest-') as root:
   p,tx=self.fixture(root,phase,deny,engine_rc)
   r=subprocess.run([str(BASH),shpath(p)],capture_output=True,text=True,timeout=30)
   calls=(Path(root)/'calls').read_text() if (Path(root)/'calls').exists() else ''
   result=(tx/'result').read_text() if (tx/'result').exists() else ''
   return r,calls,result
 def test_pending_recovery_ignores_unusable_extractor(self):
  for phase in ('prepared','writing','rolling-back'):
   with self.subTest(phase=phase):
    r,calls,result=self.run_fixture(phase)
    self.assertEqual(r.returncode,10,r.stderr);self.assertIn('engine',calls);self.assertNotIn('extraction',calls)
    self.assertEqual(result.strip(),'rolled-back:10');self.assertIn('nvp fup -1',calls)
 def test_identity_rejection_never_reads_or_writes_nvp(self):
  r,calls,result=self.run_fixture('writing',deny=True)
  self.assertNotEqual(r.returncode,0);self.assertNotIn('nvp',calls);self.assertNotIn('engine',calls);self.assertEqual(result,'')
 def test_extraction_failure_happens_before_rw_or_engine(self):
  r,calls,result=self.run_fixture('backing-up')
  self.assertNotEqual(r.returncode,0);self.assertIn('extraction',calls);self.assertNotIn('remount,rw',calls);self.assertNotIn('engine',calls)
  self.assertTrue(result.startswith('failed:'))
 def test_recovery_failure_is_explicit_and_system_restored_read_only(self):
  r,calls,result=self.run_fixture('writing',engine_rc=21)
  self.assertEqual(r.returncode,20,r.stderr);self.assertEqual(result.strip(),'recovery-required:20')
  self.assertEqual(calls.count('engine\n'),2);self.assertIn('remount,ro',calls)
 def test_failure_records_stage_in_durable_wrapper_log(self):
  with tempfile.TemporaryDirectory(prefix='fwtest-') as root:
   p,tx=self.fixture(root,'backing-up')
   r=subprocess.run([str(BASH),shpath(p)],capture_output=True,text=True,timeout=30)
   self.assertNotEqual(r.returncode,0)
   self.assertTrue((tx/'wrapper.log').is_file(),'missing recovery diagnostics')
   self.assertIn('stage=extract', (tx/'wrapper.log').read_text())

if __name__=='__main__':unittest.main()
