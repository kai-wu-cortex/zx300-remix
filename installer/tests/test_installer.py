import hashlib, importlib.util, json, os, subprocess, tempfile, unittest, zipfile
from pathlib import Path
SPEC=importlib.util.spec_from_file_location('remix',Path(__file__).resolve().parents[1]/'remix.py')
m=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(m)
class Bundles(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
 def tearDown(self):self.tmp.cleanup()
 def bundle(self, mutate=None, extra=None):
  payload={n:('new '+n).encode() for n in m.TARGETS}
  manifest={'schema':1,'kind':'existing-r15-ui-update','files':{n:{'target':m.TARGETS[n],'size':len(d),'sha256':m.sha(d)} for n,d in payload.items()}}
  if mutate:mutate(manifest,payload)
  p=self.root/'bundle.zip'
  with zipfile.ZipFile(p,'w') as z:
   z.writestr('manifest.json',json.dumps(manifest))
   for n,d in payload.items():z.writestr('payload/'+n,d)
   if extra:z.writestr(extra,'bad')
  return p
 def test_valid(self):self.assertEqual(len(m.read_bundle(self.bundle())[1]),6)
 def test_wrong_digest(self):
  with self.assertRaises(ValueError):m.read_bundle(self.bundle(lambda a,b:b.update({'sony-cloud-body.js':b'changed'})))
 def test_target_escape(self):
  def mutate(a,b):a['files']['sony-cloud-body.js']['target']='/system/bin/sh'
  with self.assertRaises(ValueError):m.read_bundle(self.bundle(mutate))
 def test_path_traversal(self):
  with self.assertRaises(ValueError):m.read_bundle(self.bundle(extra='../../outside'))
 def test_duplicate(self):
  p=self.bundle()
  import warnings
  with warnings.catch_warnings():
   warnings.simplefilter('ignore')
   with zipfile.ZipFile(p,'a') as z:z.writestr('manifest.json','{}')
  with self.assertRaises(ValueError):m.read_bundle(p)
 def test_missing_file(self):
  with self.assertRaises(ValueError):m.read_bundle(self.bundle(lambda a,b:b.pop('setting_zx300.xml')))
 def test_wrong_format(self):
  with self.assertRaises(ValueError):m.read_bundle(self.bundle(lambda a,b:a.update(kind='full-firmware')))
 def test_symlink(self):
  p=self.bundle()
  with zipfile.ZipFile(p,'a') as z:
   i=zipfile.ZipInfo('link');i.create_system=3;i.external_attr=0o120777<<16;z.writestr(i,'/etc/passwd')
  with self.assertRaises(ValueError):m.read_bundle(p)
 def test_bad_rollback_id(self):
  with self.assertRaises(ValueError):m.rollback(None,'../../system',False)

FAKE_BB=r'''#!/usr/bin/env python3
import os,sys,hashlib,subprocess
from pathlib import Path
cmd,*args=sys.argv[1:]
root=Path(os.environ['MOCK_ROOT']);assert root.is_dir()
if cmd=='id':print('0');sys.exit(0)
if cmd=='mount':
 with (root/'mounts.log').open('a') as f:f.write(' '.join(args)+'\n')
 sys.exit(0)
if cmd=='stat':print(oct(Path(args[-1]).stat().st_mode & 0o777)[2:]);sys.exit(0)
if cmd=='sync':sys.exit(0)
if cmd=='sha256sum':
 if args[0]=='-c':
  for line in Path(args[1]).read_text().splitlines():
   h,n=line.split('  ',1)
   if hashlib.sha256(Path(n).read_bytes()).hexdigest()!=h:sys.exit(1)
 else:
  for n in args:print(hashlib.sha256(Path(n).read_bytes()).hexdigest()+'  '+n)
 sys.exit(0)
if cmd=='mv' and os.environ.get('FAIL_AT')==args[-1] and not (root/'failure-injected').exists():
 (root/'failure-injected').touch();sys.exit(1)
assert cmd in {'grep','mkdir','cp','cmp','chmod','mv','touch','rmdir','cat','usleep'},cmd
sys.exit(subprocess.run([cmd]+args).returncode)
'''
class Transactions(unittest.TestCase):
 def run_case(self, failure=False):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);fake=root/'busybox';fake.write_text(FAKE_BB);fake.chmod(0o755)
   stage=root/'data/stage';stage.mkdir(parents=True)
   backup=root/'data/backups/test'
   (root/'proc/asound/card0/pcm0p/sub0').mkdir(parents=True)
   (root/'proc/asound/card0/pcm0p/sub0/status').write_text('closed\n')
   (root/'proc/cmdline').write_text('icx_pm_helper.icx_modelid=0x23000004 test\n')
   for n,target in m.TARGETS.items():
    t=root/target.lstrip('/');t.parent.mkdir(parents=True,exist_ok=True);t.write_text('old '+n);t.chmod(0o640)
    (stage/n).write_text('new '+n)
   (stage/'SHA256SUMS').write_text(''.join(m.sha((stage/n).read_bytes())+'  '+n+'\n' for n in m.TARGETS))
   # Production shell, with filesystem roots isolated and BusyBox emulated.
   # Avoid rewriting the /tmp prefix of already replaced paths.
   script=m.transaction('/data/stage','/data/backups/test')
   placeholders={p:f'__ROOT{i}__' for i,p in enumerate(['/system','/contents','/data','/proc','/tmp'])}
   script=script.replace(m.B,'__BUSYBOX__')
   for p,token in placeholders.items():script=script.replace(p,token)
   for p,token in placeholders.items():script=script.replace(token,str(root)+p)
   script=script.replace('__BUSYBOX__',str(fake))
   (root/'tmp').mkdir()
   env=dict(os.environ,MOCK_ROOT=str(root))
   if failure:env['FAIL_AT']=str(root/m.TARGETS['setting_zx300.xml'].lstrip('/'))
   proc=subprocess.run(['sh','-c',script],env=env,capture_output=True,text=True)
   self.assertEqual(proc.returncode==0,not failure,proc.stdout+proc.stderr)
   for n,target in m.TARGETS.items():
    self.assertEqual((root/target.lstrip('/')).read_text(),('old ' if failure else 'new ')+n)
    self.assertEqual((backup/n).read_text(),'old '+n)
   self.assertIn('remount,ro',(root/'mounts.log').read_text())
   self.assertFalse((root/'data/zx300-remix-install.lock').exists())
   self.assertEqual((backup/'complete').exists(),not failure)
 def test_install_keeps_backup_and_readonly(self):self.run_case()
 def test_failed_rename_restores_all_files(self):self.run_case(True)


class DeviceContract(unittest.TestCase):
 def test_old_adb_failure_trailer(self):
  from unittest.mock import patch
  d=m.Device('fixture-serial')
  result=subprocess.CompletedProcess([],0,stdout='failed\n__ZXREMIX_RC_1__\n',stderr='')
  with patch.object(m.subprocess,'run',return_value=result):
   with self.assertRaises(ValueError):d.shell('false')
 def test_old_adb_success_trailer(self):
  from unittest.mock import patch
  d=m.Device('fixture-serial')
  result=subprocess.CompletedProcess([],0,stdout='0\r\n__ZXREMIX_RC_0__\r\n',stderr='')
  with patch.object(m.subprocess,'run',return_value=result):self.assertEqual(d.shell(m.B+' id -u'),'0')
 def test_multi_device_refused(self):
  from unittest.mock import patch
  with patch.object(m.subprocess,'check_output',return_value='List of devices attached\na\tdevice\nb\tdevice\n'):
   with self.assertRaises(ValueError):m.Device()
 def test_preflight_uses_busybox_and_is_readonly(self):
  class Fake:
   def __init__(self):self.calls=[]
   def shell(self,cmd):
    self.calls.append(cmd)
    if cmd==m.B+' id -u':return '0'
    if cmd=='cat /proc/cmdline':return 'icx_pm_helper.icx_modelid=0x23000004 test'
    if cmd=='cat /proc/mounts':return '/emmc@android /system ext4 ro,relatime 0 0'
    if cmd.startswith(m.B+' sha256sum '):return m.REQUIRED[cmd.split()[-1]]+'  file'
    if cmd.startswith('test -f '):return ''
    raise AssertionError('Unexpected or mutating call: '+cmd)
  d=Fake();m.install(d,{},False)
  self.assertEqual(d.calls[0],m.B+' id -u')

if __name__=='__main__':unittest.main()
