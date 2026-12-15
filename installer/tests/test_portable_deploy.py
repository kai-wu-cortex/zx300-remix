"""No USB. Exercise the generated transaction under a private test directory."""
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'))
import portable_deploy as app
from first_install import layout, services

SHA = app.archive.sha
IDENT = 'f' * 16
REQUEST = ('RX1\n'+IDENT+'\n').encode()
OLD = b'original'
CONFIG = b'name: Sony\ncommand: HgrmMediaPlayerApp\n'
TARGET = CONFIG.replace(b'HgrmMediaPlayerApp', b'ZX300NativeUI')
SH = shutil.which('sh') or 'C:/Program Files/Git/usr/bin/dash.exe'
TAG = '20261214-120000-abcdef01'
FIRST = dict(schema=2, transaction=TAG, model_id='0x23000004', device_sha256=SHA(b'player1'),
             bundle_sha256=app.COMPACT_SHA, backup='/contents/ZX300-Remix-Backups/'+TAG,
             originals={'wampy':SHA(OLD),'appcfg':SHA(CONFIG)})
RAW = json.dumps(FIRST,sort_keys=True,separators=(',',':')).encode()


def spec(data):
    return {'mode':0o755, 'sha256':SHA(data), 'size':len(data)}


class Transport(unittest.TestCase):
    def test_capacity_accounts_for_fat_and_rejects_unknown_geometry(self):
        m = {'files':{'contents/.wiliwili-zx300/a':spec(b'x')}}
        self.assertGreater(app.space_required(m, 65536), app.space_required(m, 8192))
        prior = app.space_required(m, 65536)
        m['files']['contents/.wiliwili-zx300/a']['size'] = 65537
        self.assertEqual(app.space_required(m, 65536) - prior, 65536)
        for size in (0,-1,3000,131072,True):
            with self.assertRaises(ValueError):
                app.space_required(m, size)

    def test_bounded_regular_tar_groups_and_direct_large_file(self):
        members = {'contents/.wiliwili-zx300/'+n: b'v'*size for n, size in
                   [('a',12288), ('b',4021), ('c',9000), ('large',82300)]}
        files = {n:spec(v) for n,v in members.items()}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            for name, data in members.items():
                z.writestr('payload/'+name, data)
        actual = {}
        with zipfile.ZipFile(buf) as z, patch.object(app, 'BLOCK', 32*1024):
            groups = list(app._groups(files))
            self.assertEqual(len(groups), 3)
            for raw, names in groups:
                data = app._block(z, files, raw, names)
                if raw:
                    self.assertEqual(names, ['contents/.wiliwili-zx300/large'])
                    actual[names[0]] = data
                else:
                    self.assertLessEqual(len(data), app.BLOCK)
                    with tarfile.open(fileobj=io.BytesIO(data),mode='r:') as t:
                        for m in t:
                            self.assertTrue(m.isfile())
                            actual[m.name] = t.extractfile(m).read()
            self.assertEqual(actual, members)
            files[names[0]] = spec(b'tamper')
            with self.assertRaisesRegex(ValueError, 'Payload changed'):
                app._block(z, files, raw, names)

    def test_reject_unowned_case_collision_and_ambiguous_fat_name(self):
        base = 'contents/.wiliwili-zx300/'
        for names in (['contents/MUSIC/a'], [base+'X',base+'x'],
                      [base+'a./b'], [base+'../foreign']):
            with self.assertRaises(ValueError):
                app._plan({n:spec(b'x') for n in names}, [(False,names)])

    def test_refuse_wrong_bundle_before_any_device_access(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td)/'not-approved.zip'
            f.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError, 'Unknown application'):
                app.deploy(None, f, Path(td), IDENT, SHA(CONFIG))

    def test_host_backup_must_match_and_cannot_be_overwritten(self):
        class Device:
            def pull(self, remote, dest):
                dest.write_bytes({'/'+layout.WAMPY:OLD, '/'+layout.APPCFG:CONFIG}[remote])
        with tempfile.TemporaryDirectory() as td, patch.object(layout,'WAMPY_SHA256',SHA(OLD)), \
                patch.object(app,'WAMPY_SIZE',len(OLD)):
            root = Path(td)
            self.assertEqual(app._host_originals(Device(),root,SHA(CONFIG)), SHA(TARGET))
            with self.assertRaises(FileExistsError):
                app._host_originals(Device(),root,SHA(CONFIG))
            self.assertEqual((root/'originals/0').read_bytes(), OLD)
            self.assertEqual((root/'originals/1').read_bytes(), CONFIG)
            fresh = root/'another'
            fresh.mkdir()
            with self.assertRaisesRegex(ValueError,'backup digest mismatch'):
                app._host_originals(Device(),fresh,SHA(b'changed'))

    def test_new_receipt_canonical_bytes_and_host_originals(self):
        with tempfile.TemporaryDirectory() as td, patch.object(layout,'WAMPY_SHA256',SHA(OLD)):
            work = Path(td)
            originals = work/'originals'
            originals.mkdir()
            (originals/'0').write_bytes(OLD)
            (originals/'1').write_bytes(CONFIG)
            raw = app._first_bytes(FIRST,SHA(CONFIG))
            self.assertEqual(raw,RAW)
            app._save_first(work,raw,SHA(CONFIG))
            root = work/'first-originals'
            self.assertEqual((root/'receipt.json').read_bytes(),RAW)
            self.assertEqual((root/'wampy').read_bytes(),OLD)
            self.assertEqual((root/'appcfg').read_bytes(),CONFIG)
            self.assertEqual((root/'originals.sha256').read_bytes(),
                             (SHA(OLD)+'  wampy\n'+SHA(CONFIG)+'  appcfg\n').encode())
            with self.assertRaises(FileExistsError):
                app._save_first(work,raw,SHA(CONFIG))

    def test_reject_forged_or_unbound_first_receipt(self):
        with patch.object(layout,'WAMPY_SHA256',SHA(OLD)):
            for values in ({'transaction':IDENT}, {'model_id':'0x23000007'}, {'schema':True},
                           {'backup':'/contents/foreign'}, {'bundle_sha256':'0'*64},
                           {'device_sha256':'bad'}, {'prior':'old'},
                           {'originals':{'wampy':SHA(OLD),'appcfg':'1'*64}}):
                with self.subTest(values=values), self.assertRaises(ValueError):
                    app._first_bytes(dict(FIRST,**values),SHA(CONFIG))


# The shell script runs only with fixture-relative paths. The stub emulates
# service status, flock, mounted volumes and a single injected write error.
STUB = r'''
set -eu
getprop() { if test "$1" = init.svc.wampy; then echo stopped; fi; }
box() {
 command_name=$1
 shift
 case "$command_name" in
  id) echo 0;;
  flock|sync|usleep) true;;
  df) echo 'fs 2000000 0 2000000';;
  mount)
   case "$2" in remount,rw) mode=rw;; remount,ro) mode=ro;; *) exit 60;; esac
   printf 's ./system ext4 %s,relatime 0 0\nc ./contents vfat rw,relatime 0 0\n' "$mode" > ./proc/mounts
   ;;
  mv)
   if test "$FAIL" = final && test "$2" = "$TX/state" && test "$(cat "$1")" = committed; then exit 65; fi
   if test "$2" = "$FAIL" && test ! -f failed; then touch failed; return 61; fi
   mv "$@";;
  mkdir)
   if test "$1" = -m; then test "$2" = 755; shift 2; fi
   mkdir "$@";;
  chmod)
   case "$1" in 755|644|600) test -f "$2";; 700) test -d "$2";; *) exit 64;; esac;;
  dd)
   test "$1" = if=/dev/urandom
   test "$2" = of=./data/rockbox-zx300/network/random-seed
   test "$3" = bs=64
   test "$4" = count=1
   if test "$FAIL" = seed; then exit 63; fi
   dd "$@";;
  cp|cmp|cat|sha256sum|grep|cut|find|awk|stat|printf|sed|readlink|tar)
   command "$command_name" "$@";;
  rm) test "$1" = "$TX/block-0.tar"; command rm "$1";;
  *) echo "Unexpected operation $command_name"; exit 62;;
 esac
}
'''


@unittest.skipUnless(Path(SH).is_file(), 'Requires a POSIX shell with coreutils')
class DeviceTransaction(unittest.TestCase):
    def setUp(self):
        self.fixture()

    def fixture(self,first=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.tx = self.root / ('contents/RX' + IDENT)
        self.tx.mkdir(parents=True)
        self.files = {n:b'new-'+n.encode() for n in [p+'/a' for p in layout.ROOTS]
                      + layout.SYSTEM_FILES + [layout.WAMPY]}
        manifest = {'files':{n:spec(data) for n,data in self.files.items()}}
        self.specs = manifest['files']
        self.plan = app._plan(self.specs, [(False,list(self.files))])
        self.staged = app._checks(self.specs)
        self.installed = app._checks(self.specs, True)
        self.private = {'data/zx300-remix-first/complete':b'',
                        'data/zx300-remix-first/receipt.json':b'old-receipt',
                        'data/zx300-remix-native/pending':b'previous',
                        'data/rockbox-zx300/network/random-seed':b'existing-seed',
                        'data/rockbox-zx300/enabled':b'enabled',
                        'contents/.astrapod-zx300/cloud/a':b'existing'}
        if first:
            self.private={}
            (self.root/'data').mkdir()
            (self.tx/'first-receipt.json').write_bytes(RAW)
        for n,data in {**self.private,layout.WAMPY:OLD,layout.APPCFG:CONFIG,
                       'proc/asound/card0/pcm0p/sub0/status':b'closed\n',
                       'contents/.zx300-native-update.lock':b'',
                       'proc/cmdline':b'icx_pm_helper.icx_modelid=0x23000004 androidboot.serialno=player1 rest\n',
                       'init.wampy.rc':b'service wampy /bin/logwrapper ./'+layout.WAMPY.encode()+b'\n',
                       'proc/mounts':b's ./system ext4 ro,relatime 0 0\nc ./contents vfat rw,relatime 0 0\n'}.items():
            p = self.root/n
            p.parent.mkdir(exist_ok=True,parents=True)
            p.write_bytes(data)
        for n,data in {'request.txt':REQUEST, 'system-backup-policy':b'full',
                       'recovery-boot-id':b'prior', 'deploy.plan':self.plan,
                       'staged.sha256':self.staged,'installed.sha256':self.installed}.items():
            (self.tx/n).write_bytes(data)
        (self.root/'system/vendor/sony/lib').mkdir(parents=True)
        # Restored installations may still have an empty tree.
        if not first:
            (self.root/layout.CONTENT_ROOTS[0]/'empty').mkdir(parents=True)
        with patch.multiple(layout, HASHES={}, RADIO_MD5={},WAMPY_SHA256=SHA(OLD)), \
                patch.object(services,'WAMPY_SHA256',SHA(OLD)):
            script=app._script(IDENT,manifest,SHA(self.plan),SHA(CONFIG),SHA(TARGET),SHA(REQUEST),1,
                               **({'first':first} if first else {})).decode()
        script = script.replace('B='+app.B,'B=box').replace('(cd /;', '(cd .;')
        script = script.replace('(cd "$NEW";', '(TX=$PWD/$TX; cd "$NEW";')
        script = script.replace('"$NEW$W"', '"$NEW/${W#./}"')
        script = re.sub(r'(?<![A-Za-z0-9.$_])/(?=(?:proc|contents|system|data|tmp|init\.wampy\.rc|\$dir|\$path)(?:/|\b))',
                        './', script)
        self.script = self.root/'mock.sh'
        self.script.write_bytes((STUB+script).encode())
        self.failure = ''

    def run_stage(self,*args,success=True):
        env = dict(os.environ, FAIL=self.failure)
        env['PATH'] = os.path.dirname(SH)+os.pathsep+env['PATH']
        proc = subprocess.run([SH,'-ex','mock.sh',*args], cwd=self.root, env=env,
                              capture_output=True, timeout=90)
        self.assertEqual(proc.returncode == 0,success,proc.stderr[-1500:])

    def stage(self):
        self.run_stage('prepare')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            for n,data in self.files.items():
                z.writestr('payload/'+n,data)
        with zipfile.ZipFile(buf) as z:
            block = app._block(z,self.specs,False,list(self.files))
        (self.tx/'block-0.tar').write_bytes(block)
        self.run_stage('block','0','tar',SHA(block))
        self.assertFalse((self.tx/'block-0.tar').exists())

    def assert_preserved(self):
        self.assertIn(b'ext4 ro,', (self.root/'proc/mounts').read_bytes())
        for n,data in self.private.items():
            self.assertEqual((self.root/n).read_bytes(), data)
        for i,data in enumerate((OLD,CONFIG)):
            self.assertEqual((self.tx/'backup'/str(i)).read_bytes(),data)

    def test_same_volume_commit_and_no_replay(self):
        self.stage()
        self.run_stage('commit',SHA(self.staged),SHA(self.installed))
        self.assertEqual((self.tx/'state').read_bytes(),b'committed\n')
        self.assertEqual((self.root/layout.APPCFG).read_bytes(), TARGET)
        for name,data in self.files.items():
            self.assertEqual((self.root/name).read_bytes(), data)
            if name.startswith('contents/'):
                self.assertFalse((self.tx/'new'/name).exists())
        self.run_stage('prepare',success=False)
        self.assert_preserved()

    def test_interrupted_entry_replacement_restores_both_originals(self):
        self.stage()
        self.failure='./'+layout.WAMPY
        self.run_stage('commit',SHA(self.staged),SHA(self.installed),success=False)
        self.assertTrue((self.root/'failed').exists())
        self.assertEqual((self.root/layout.APPCFG).read_bytes(), CONFIG)
        self.assertEqual((self.root/layout.WAMPY).read_bytes(), OLD)
        self.assertEqual((self.tx/'state').read_bytes(),b'installing\n')
        self.assert_preserved()

    def test_conflicting_target_rechecked_before_commit(self):
        self.stage()
        collision = self.root/layout.CONTENT_ROOTS[0]/'a'
        collision.write_bytes(b'foreign')
        self.run_stage('commit',SHA(self.staged),SHA(self.installed),success=False)
        self.assertEqual(collision.read_bytes(),b'foreign')
        self.assertFalse((self.tx/'backup').exists())
        self.assertEqual((self.root/layout.APPCFG).read_bytes(),CONFIG)

    def test_other_or_ambiguous_model_never_stages(self):
        cmdline = self.root/'proc/cmdline'
        for ids in (['0x23000006'], ['0x23000004', '0x23000004']):
            cmdline.write_bytes(' '.join('icx_pm_helper.icx_modelid='+n for n in ids).encode())
            self.run_stage('prepare',success=False)
            self.assertFalse((self.tx/'new').exists())

    def test_clean_first_commit_initializes_new_receipt_and_originals(self):
        self.fixture(FIRST)
        self.stage()
        self.assertFalse((self.root/'data/zx300-remix-first').exists())
        self.run_stage('commit',SHA(self.staged),SHA(self.installed))
        state = self.root/'data/zx300-remix-first'
        saved = self.root/FIRST['backup'].lstrip('/')
        self.assertEqual((state/'receipt.json').read_bytes(),RAW)
        self.assertEqual((state/'backup').read_text().strip().lstrip('.'),FIRST['backup'])
        self.assertEqual((state/'prepared').read_bytes(),b'')
        self.assertEqual((state/'complete').read_bytes(),b'')
        self.assertEqual((saved/'wampy').read_bytes(),OLD)
        self.assertEqual((saved/'appcfg').read_bytes(),CONFIG)
        self.assertEqual((saved/'originals.sha256').read_bytes(),
                         (SHA(OLD)+'  wampy\n'+SHA(CONFIG)+'  appcfg\n').encode())
        private = self.root/'data/rockbox-zx300'
        seed = (private/'network/random-seed').read_bytes()
        self.assertEqual(len(seed),64)
        self.assertEqual((private/'enabled').read_bytes(),b'')
        self.assertEqual((self.tx/'state').read_bytes(),b'committed\n')
        self.run_stage('commit',SHA(self.staged),SHA(self.installed),success=False)
        self.assertEqual((private/'network/random-seed').read_bytes(),seed)
        self.assert_preserved()

    def test_clean_first_refuses_history_and_swapped_receipt_before_write(self):
        for name in ('data/zx300-remix-first/receipt.json','data/rockbox-zx300/enabled',
                     'contents/ZX300-Remix-Backups/old','data/zx300-remix-native/pending',
                     'contents/RX'+IDENT+'/first-receipt.json'):
            with self.subTest(name=name):
                self.fixture(FIRST)
                target = self.root/name
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(b'foreign')
                self.run_stage('prepare',success=False)
                self.assertFalse((self.tx/'state').exists())
                self.assertEqual(target.read_bytes(),b'foreign')

    def test_clean_first_rechecks_history_on_commit(self):
        self.fixture(FIRST)
        self.stage()
        previous = self.root/'data/zx300-remix-first'
        previous.mkdir()
        self.run_stage('commit',SHA(self.staged),SHA(self.installed),success=False)
        self.assertEqual(list(previous.iterdir()),[])
        self.assertFalse((self.tx/'backup').exists())

    def test_clean_first_failures_never_leave_enabled_or_complete(self):
        for fault in ('./'+layout.WAMPY,'seed','final'):
            with self.subTest(fault=fault):
                self.fixture(FIRST)
                self.stage()
                self.failure=fault
                self.run_stage('commit',SHA(self.staged),SHA(self.installed),success=False)
                self.assertFalse((self.root/'data/rockbox-zx300/enabled').exists())
                self.assertFalse((self.root/'data/zx300-remix-first/complete').exists())
                if fault=='final':
                    self.assertTrue((self.root/'data/rockbox-zx300/enabled.interrupted').is_file())
                    self.assertTrue((self.root/'data/zx300-remix-first/complete.interrupted').is_file())
                self.assertEqual((self.tx/'state').read_bytes(),b'installing\n')
                self.assertEqual((self.root/layout.APPCFG).read_bytes(),CONFIG)
                self.assertEqual((self.root/layout.WAMPY).read_bytes(),OLD)
                self.assert_preserved()


if __name__ == '__main__':
    unittest.main()
