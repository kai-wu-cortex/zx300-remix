"""Offline, file-only simulation of the cloud installer. Never invokes ADB."""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from first_install import recovery as r, transaction as t
from first_install.layout import APPCFG, WAMPY, SYSTEM_ROOTS, SYSTEM_FILES

TAG = '20261222-095151-d1b1a2a3'
STAGE = '/contents/.zx300-remix-stage-' + TAG
BACKUP = '/contents/ZX300-Remix-Backups/' + TAG
UNDO = '/contents/.zx300-remix-rollback-0123456789abcdef'
APP = b'name: HgrmMediaPlayerApp\ncommand: HgrmMediaPlayerApp\n'
ORIGINAL = b'test bootstrap'
UPG = b'pre-existing, inactive UPG'
PAYLOAD = {WAMPY: b'new wrapper', SYSTEM_ROOTS[0]+'/launcher': b'launcher',
           SYSTEM_ROOTS[0]+'/network/cloud-player': b'player',
           SYSTEM_ROOTS[1]+'/NotoSansCJKsc-Regular.otf': b'font'}
PCM = '/proc/asound/card0/pcm0p/sub0/status'
IFACE = '/system/vendor/sony/plugins/platforms/libqeglfs.so'


class Cloud(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        for module in (t, r):
            stack.enter_context(patch.object(module, 'WAMPY_SHA256', r.sha(ORIGINAL)))
        stack.enter_context(patch.object(t, 'HASHES', {IFACE: r.sha(b'interface')}))
        stack.enter_context(patch('first_install.cloud_host.CODECS', {}))
        stack.enter_context(patch.object(t, 'RADIO_MD5', {}))
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.m = dict(profile=t.CLOUD_PROFILE, source_commit='b'*40,
                      files={n: dict(sha256=r.sha(data), size=len(data),
                                     mode=0o644 if n.endswith('.otf') else 0o755)
                             for n, data in sorted(PAYLOAD.items())})
        self.r = dict(schema=2, profile=t.CLOUD_PROFILE, model_id='0x23000004',
                      source_commit=self.m['source_commit'], transaction=TAG, backup=BACKUP,
                      install_boot_sha256=r.sha(b'original-boot'), system_backup='explicit-skip',
                      originals=dict(appcfg=r.sha(APP), wampy=r.sha(ORIGINAL)),
                      installed_sha256=r.installed_sha256(self.m), bundle_sha256=r.sha(b'test'),
                      upg_sha256=r.sha(UPG))

    def install(self):
        return t.script(STAGE, BACKUP, self.m, preflight=r.guards(STAGE, self.r, self.m))

    def rollback(self):
        return t.script(UNDO, BACKUP, {'profile':t.CLOUD_PROFILE}, rollback=True,
                        preflight=r.rollback_guards(self.r))

    def test_no_legacy_app_or_sony_control_writes(self):
        for script in (self.install(), self.rollback()):
            self.assertNotIn('rm -rf', script)
            self.assertNotIn('mv "$CFG', script)
            self.assertNotIn(' "$CFG"\n', '\n'.join(
                x for x in script.splitlines() if re.search(r'\b(mv|cp|rm|chmod|touch)\b', x))+'\n')
            self.assertNotIn('sed ', script)
            self.assertNotIn('nvpflag -s', script)
            self.assertLess(script.index('test ! -L /proc/self/fd/6'), script.index('exec 6>>"$LOCK"'))
            self.assertLess(script.index('$B flock -n 6'), script.index('CFG_HASH='))
            self.assertNotIn('exec 9', script)
            self.assertLess(script.index('CFG_HASH='), script.index('mount -o remount,rw'))
        self.assertIn('absent /'+SYSTEM_FILES[0], self.install())
        probe = t.cloud_probe(self.m, self.r)
        for forbidden in ('stop wampy', 'mount -o', 'exec 6', 'exec 9', '$B mkdir', '$B rm', '$B mv'):
            self.assertNotIn(forbidden, probe)
        self.assertLess(len(r.guards(STAGE, self.r, self.m).encode()) + 400, 4096)

    def test_strict_receipt_and_owners(self):
        with self.assertRaises(ValueError):
            t.script(STAGE, BACKUP, self.m)
        for key, value in [('source_commit','a'*40), ('model_id','0x00000000'),
                           ('backup', BACKUP+'-unexpected'), ('installed_sha256','d'*64),
                           ('upg_sha256','junk'), ('profile','legacy'), ('system_backup', None),
                           ('install_boot_sha256','invalid')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.guards(STAGE, dict(self.r, **{key:value}), self.m)
        for bad in (SYSTEM_FILES[0], APPCFG, 'contents/.wiliwili-zx300/file',
                    SYSTEM_ROOTS[0]+'/../outside', SYSTEM_ROOTS[0]+'/bad\nname'):
            with self.subTest(path=bad), self.assertRaises(ValueError):
                r.installed_sha256(dict(self.m, files={**self.m['files'],bad:self.m['files'][WAMPY]}))

    def test_completed_keeps_sony_config_and_inventory(self):
        (self.root/'appcfg').write_bytes(APP)
        d = Mock()
        d.shell.return_value = BACKUP
        with patch.object(r,'verify_files') as verify:
            r.completed(d, self.m, self.r, self.root)
        expected = verify.call_args.args[1]
        self.assertEqual(expected['/'+APPCFG], r.sha(APP))
        self.assertEqual(expected[r.STATE+'/installed.tsv'], self.r['installed_sha256'])
        self.assertEqual(expected['/'+WAMPY+'.zx300-original'], r.sha(ORIGINAL))
        self.assertTrue(any('stat -c %a:%s:%u:%h' in args[0][0] for args in d.shell.call_args_list))


# Absolute paths in the shell are relocated below TemporaryDirectory. The shell
# explicitly mocks hardware, ownership and mount state. Content hashing, path
# enumeration, copy, activation, cleanup and rollback execute on real files.
HARNESS = r'''
getprop() {
 case "$1" in sys.sony.config) echo adb;; init.svc.wampy) echo stopped;; *) return 1;; esac
}
nvpflag() {
 test "$1" = -x || return 1
 case "$2" in fup) echo 0xFFFFFFFF;; fur) echo 0x4C504D43;; *) return 1;; esac
}
mounts() {
 printf '/emmc@android %s/system ext4 %s,relatime 0 0\n/emmc@contents %s/contents vfat rw,relatime 0 0\n' \
   "$MOCK" "$1" "$MOCK" > "$MOCK/proc/mounts"
}
mounts ro
bb() {
 local cmd=$1 mode
 shift
 case "$cmd" in
  id) echo 0;;
  pidof) return 1;;
  df) echo 'disk 120000 1000 119000';;
  flock|sync) return 0;;
  mount) printf '%s\n' "$2" >> "$MOCK/mount.log"; mounts "@MOUNT_MODE@";;
  stat)
   case "$2" in
    %a:%s:%u:%h) mode=755; case "$3" in *.otf) mode=644;; esac
      printf '%s:%s:0:1\n' "$mode" "$(stat -c %s "$3")";;
    %a:%s) printf '600:%s\n' "$(stat -c %s "$3")";;
    %s:%u:%h) printf '%s:0:1\n' "$(stat -c %s "$3")";;
    *) return 1;;
   esac;;
  mv)
   mv "$@" || return 1
   if test "$FAIL_ACTIVATION" = 1 && test "$1" = "$ENTRY.remix-new"; then return 1; fi;;
  cp|rm|mkdir|rmdir|touch|cat|chmod|find|awk|cut|sha256sum|sort|grep|dd|cmp|readlink) command "$cmd" "$@";;
  *) echo "Unexpected command $cmd" >&2; return 1;;
 esac
}
'''.replace('@MOUNT_MODE@', '$'+'{2#remount,}')

GIT_BASH = Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Git/bin/bash.exe'
BASH = str(GIT_BASH) if GIT_BASH.is_file() else shutil.which('bash')


@unittest.skipUnless(BASH, 'Bash or Git Bash needed for offline shell simulation')
class Simulated(unittest.TestCase):
    setUp, install, rollback = Cloud.setUp, Cloud.install, Cloud.rollback

    def path(self, name):
        return self.root / name.lstrip('/')

    def put(self, path, data):
        p = self.path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def prepare(self):
        self.mock = subprocess.check_output([BASH,'-c','pwd'], cwd=self.root, text=True).strip()
        self.assertRegex(self.mock,r'^/[-_a-zA-Z0-9./]+$')
        for name in ('tmp','data','contents'):
            self.path(name).mkdir()
        self.put('/init.wampy.rc', ('service wampy /bin/logwrapper '+self.mock+'/'+WAMPY+'\n').encode())
        self.put('/proc/cmdline',b'icx_pm_helper.icx_modelid=0x23000004 rest\n')
        self.put('/proc/sys/kernel/random/boot_id',b'original-boot\n')
        self.put(PCM,b'closed\n')
        self.put(IFACE,b'interface')
        self.put('/sys/class/power_supply/usb/online',b'1\n')
        self.put('/sys/class/power_supply/battery/capacity',b'99\n')
        self.put('/sys/class/android_usb/android0/f_mass_storage/lun0/file',b'')
        self.put(WAMPY, ORIGINAL)
        self.put(APPCFG, APP)
        self.put('/contents/NW_WM_FW.UPG', UPG)

    def stage(self):
        self.put(STAGE+'/receipt.json',json.dumps(self.r).encode())
        self.put(STAGE+'/payload.sha256', ''.join(s['sha256']+'  payload/'+n+'\n'
                 for n,s in self.m['files'].items()).encode())
        for n,data in PAYLOAD.items():
            self.put(STAGE+'/payload/'+n,data)

    def execute(self, s, *, success=True, fail=False):
        s = re.sub('^export PATH=.*$', '', s, flags=re.M).replace('B='+t.B,'B=bb')
        s = s.replace('/bin/nvpflag ', 'nvpflag ').replace('-exec $B ', '-exec ')
        s = re.sub(r'(?<![\w./])/(system|data|contents|sys|proc|tmp|init\.wampy\.rc)\b',
                   lambda x:self.mock+x.group(), s)
        for var in ('n','ENTRY'):
            s = s.replace('$STAGE/payload$'+var, '$STAGE/payload$'+'{'+var+'#"$MOCK"}')
        listing = ''.join(STAGE+'/payload/'+n+'\n' for n in sorted(PAYLOAD))
        for source in (listing,t.installed_inventory(self.m)):
            adjusted = source.replace('/contents/',self.mock+'/contents/').replace('\t/system/','\t'+self.mock+'/system/')
            s = s.replace(r.sha(source.encode()),r.sha(adjusted.encode()))
        self.assertIn('ENTRY='+self.mock+'/'+WAMPY,s)
        self.assertIn('B=bb',s)
        env = dict(os.environ, MOCK=self.mock, FAIL_ACTIVATION='1' if fail else '0')
        result = subprocess.run([BASH,'-xs'],input=HARNESS+s,cwd=self.root,env=env,
                                capture_output=True,text=True,timeout=150)
        self.assertEqual(result.returncode==0,success,result.stderr[-2600:])
        self.assertEqual(self.path(APPCFG).read_bytes(), APP)
        self.assertEqual(self.path('/contents/NW_WM_FW.UPG').read_bytes(), UPG)
        return result.stdout

    def test_probe_install_rollback(self):
        self.prepare()
        self.assertIn('ZXREMIX_CLOUD_PROBE_OK',self.execute(t.cloud_probe(self.m,self.r)))
        self.assertFalse(self.path(r.STATE+'.lock').exists())
        self.stage()
        self.assertIn('ZXREMIX_INSTALL_COMPLETE_REBOOT_REQUIRED',self.execute(self.install()))
        self.assertEqual(self.path(WAMPY).read_bytes(),PAYLOAD[WAMPY])
        self.assertTrue(self.path(r.STATE+'/complete').is_file())
        self.put('data/rockbox-zx300/account',b'preserve')
        self.path(STAGE).rename(self.path('saved-stage'))
        self.path(UNDO).mkdir()
        self.assertIn('ZXREMIX_ROLLBACK_COMPLETE_REBOOT_REQUIRED',self.execute(self.rollback()))
        self.assertEqual(self.path(WAMPY).read_bytes(),ORIGINAL)
        self.assertEqual(self.path(BACKUP+'/appcfg').read_bytes(),APP)
        self.assertEqual(self.path(BACKUP+'/wampy').read_bytes(),ORIGINAL)
        self.assertEqual(self.path('data/rockbox-zx300/account').read_bytes(),b'preserve')
        self.assertTrue(self.path(r.STATE+'/rolled-back').is_file())
        for root in SYSTEM_ROOTS:
            self.assertFalse(self.path(root).exists())
        self.assertEqual(self.path('mount.log').read_text().splitlines(),['remount,rw','remount,ro']*2)

    def test_inherited_adb_descriptors_do_not_displace_lock(self):
        self.prepare()
        self.put('proc/self/fd/9',b'adb')
        prop='ANDROID_PROPERTY_WORKSPACE=8,32768\n'
        self.assertIn('ZXREMIX_CLOUD_PROBE_OK', self.execute(prop+t.cloud_probe(self.m, self.r)))
        self.stage()
        self.execute('ANDROID_PROPERTY_WORKSPACE=6,32768\n'+self.install(),success=False)
        self.assertFalse(self.path('mount.log').exists())
        self.assertIn('ZXREMIX_INSTALL_COMPLETE', self.execute(prop+self.install()))

    def test_activation_error_recovers_bootstrap(self):
        self.prepare()
        self.stage()
        self.execute(self.install(),success=False,fail=True)
        self.assertEqual(self.path(WAMPY).read_bytes(),ORIGINAL)
        self.assertTrue(self.path(r.STATE+'/prepared').is_file())
        self.assertFalse(self.path(r.STATE+'/complete').exists())
        self.assertFalse(self.path('/data/rockbox-zx300/enabled').exists())
        self.assertEqual(self.path('mount.log').read_text().splitlines(),['remount,rw','remount,ro'])

    def test_extra_payload_preserved_and_rejected_before_writes(self):
        self.prepare()
        self.stage()
        extra = STAGE+'/payload/'+SYSTEM_ROOTS[0]+'/extra'
        self.put(extra,b'extra')
        self.execute(self.install(),success=False)
        self.assertEqual(self.path(extra).read_bytes(),b'extra')
        self.assertFalse(self.path('mount.log').exists())
        self.assertFalse(self.path(BACKUP).exists())

    def test_playback_active_rejected_before_mount(self):
        self.prepare()
        self.stage()
        self.put(PCM,b'RUNNING\n')
        self.execute(self.install(),success=False)
        self.assertFalse(self.path('mount.log').exists())
        self.assertFalse(self.path(BACKUP).exists())

    def test_boot_changed_after_staging_rejected_before_mount(self):
        self.prepare()
        self.stage()
        self.put('/proc/sys/kernel/random/boot_id',b'new-boot\n')
        self.execute(self.install(),success=False)
        self.assertFalse(self.path('mount.log').exists())
        self.assertFalse(self.path(BACKUP).exists())
