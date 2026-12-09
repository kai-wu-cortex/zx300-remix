import importlib.util,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
spec=importlib.util.find_spec('firmware_package')
if spec:import firmware_package as pkg
else:pkg=None
def manifest():
 return dict(schema=2,id='0123456789abcdef',route='installed-remix-file-upgrade',model_id='0x23000004',system_backup='explicit-skip',device_sha256='a'*64,history_sha256='b'*64,
  guards={p:'c'*64 for p in ('/bin/nvpflag','/bin/nvpstr','/bin/fwpchk','/emmc@bootimg','/emmc@recovery','/install_update_script/icx_start_update.sh','/data/zx300-remix-first/receipt.json')},
  recovery_guards={p:('c' if p=='/emmc@recovery' else 'd')*64 for p in ('/emmc@recovery','/xbin/busybox','/bin/nvpflag','/bin/nvpstr','/bin/fwpchk','/install_update_script/icx_start_update.sh')},
  files=[dict(path=p,before=None if p=='firmware-updater.json' else 'e'*64,after='f'*64,size=1,mode='644') for p in sorted(pkg.OWNED)])
class Package(unittest.TestCase):
 def test_package_builder_exists(self):self.assertIsNotNone(pkg,'missing recovery wrapper/package builder')
 @unittest.skipUnless(spec,'builder not implemented')
 def test_ownership_rejects_system_library_and_traversal(self):
  for p in ('../lib.so','/system/lib/lib.so','network/../../boot','network/cookie','launcher.fw-temp'):
   with self.assertRaises(ValueError):pkg.owned(p)
 @unittest.skipUnless(spec,'builder not implemented')
 def test_owned_public_files(self):
  for p in ('launcher','sony-cloud-body.js','network/cloud-music','network/cloud-player','firmware-updater.json'):pkg.owned(p)
 def test_recovery_uses_separate_tool_hashes(self):
  m=manifest();normal=pkg.identity_guards(m);recovery=pkg.identity_guards(m,recovery=True)
  self.assertIn(' = '+'d'*64,recovery);self.assertNotIn(' = '+'d'*64,normal)
  self.assertNotIn('662be9356f538c6acb8152cd4fa98f5283bff1517d9a0507c38fda74c7632750',recovery)
 def test_mounted_normal_tools_are_checked_under_system(self):
  s=pkg.guards(manifest(),recovery=True)
  self.assertIn('sha256sum /system/bin/fwpchk',s)
  self.assertNotIn('sha256sum /bin/fwpchk | $B cut -d " " -f1)" = '+'c'*64,s)
  self.assertIn('sha256sum /install_update_script/icx_start_update.sh | $B cut -d " " -f1)" = '+'d'*64,s)
 def test_missing_or_unbound_recovery_rejected(self):
  for change in ('missing','different'):
   m=manifest()
   if change=='missing':m.pop('recovery_guards')
   else:m['recovery_guards']['/emmc@recovery']='1'*64
   with self.assertRaises(ValueError):pkg.validate_manifest(m)
 def test_normal_tool_bindings_cannot_be_omitted(self):
  m=manifest();m['guards'].pop('/bin/fwpchk')
  with self.assertRaises(ValueError):pkg.validate_manifest(m)
 def test_legacy_schema_is_rejected(self):
  m=manifest();m['schema']=1
  with self.assertRaises(ValueError):pkg.validate_manifest(m)
if __name__=='__main__':unittest.main()
