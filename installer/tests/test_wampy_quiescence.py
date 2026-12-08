"""Run generated device transactions in a filesystem fixture, never against ADB.

The fixture models the kernel refusing remount,ro while a replaced executable
is held open. All other file copies, checksums and shell control flow are real.
Git for Windows sh can run these tests as well as Linux CI.
"""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'installer'))
from first_install import layout, transaction
import remix_uninstall


def digest(data):
    return hashlib.sha256(data).hexdigest()


def shell_path(path):
    path = path.resolve().as_posix()
    return '/' + path[0].lower() + path[2:] if os.name == 'nt' else path


BB = r'''#!/bin/sh
set -eu
cmd=$1; shift
case "$cmd" in
 id) echo 0 ;;
 flock) touch "$TEST_ROOT/locked" ;;
 sync|usleep) : ;;
 readlink) cat "$1.target" ;;
 mount)
   echo "$*" >> "$TEST_ROOT/mount.log"
   if test "$2" = remount,ro && test -f "$TEST_ROOT/held-inode"; then
     echo 'mount: Device or resource busy' >&2; exit 1
   fi ;;
 mv)
   case "$2" in
    "$TEST_ROOT/system/vendor/unknown321/bin/wampy")
     if test -f "$TEST_ROOT/proc/123/exe"; then touch "$TEST_ROOT/held-inode"; fi
     if test -f "$TEST_ROOT/fail-rename"; then rm "$TEST_ROOT/fail-rename"; exit 1; fi ;;
   esac
   mv "$@" ;;
 *) exec "$cmd" "$@" ;;
esac
'''

GETPROP = r'''#!/bin/sh
test "$1" = init.svc.wampy || exit 2
cat "$TEST_ROOT/service"
'''

STOP = r'''#!/bin/sh
set -eu
test "$1" = wampy
test -f "$TEST_ROOT/locked"
echo 'stop wampy' >> "$TEST_ROOT/service.log"
test ! -f "$TEST_ROOT/stop-fails"
if test ! -f "$TEST_ROOT/stuck"; then
 echo stopped > "$TEST_ROOT/service"
 rm -f "$TEST_ROOT/proc/123/exe" "$TEST_ROOT/proc/123/exe.target" "$TEST_ROOT/held-inode"
fi
'''


@unittest.skipUnless(shutil.which('sh') and shutil.which('sha256sum'), 'requires POSIX sh and coreutils (Git for Windows supported)')
class WampyTransactions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.posix = shell_path(self.root)
        self.original = b'pinned fixture executable'
        self.config = b'command: HgrmMediaPlayerApp\n'
        for path, data in [(layout.WAMPY, self.original), (layout.APPCFG, self.config),
                           ('proc/cmdline', b'icx_pm_helper.icx_modelid=0x23000004\n'),
                           ('proc/asound/card0/pcm0p/sub0/status', b'closed\n')]:
            self.put(path, data)
        for name, text in [('busybox', BB), ('getprop', GETPROP), ('stop', STOP)]:
            self.put('bin/' + name, text.encode()).chmod(0o755)
        self.put('init.wampy.rc', b'service wampy /bin/logwrapper /system/vendor/unknown321/bin/wampy\n  oneshot\n')
        self.put('interface', b'API')
        self.put('service', b'running\n')
        self.holder()
        self.stage = self.root / 'contents/stage'
        self.put('contents/stage/receipt.json', b'{}')
        names = [n + '/fixture' for n in layout.ROOTS] + layout.SYSTEM_FILES + [layout.WAMPY]
        self.manifest = {'files': {n: {'sha256': digest(b'new'), 'size': 3, 'mode': 0o755} for n in names}}
        for name in names:
            self.put('contents/stage/payload/' + name, b'new')
        self.put('contents/stage/payload.sha256', ''.join(digest(b'new') + '  payload/' + n + '\n' for n in names).encode())
        (self.root / 'tmp').mkdir()
        (self.root / 'data').mkdir()
        (self.root / 'system/vendor/sony/lib').mkdir(parents=True)

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def holder(self, deleted=False, suffix='', data=None):
        self.put('proc/123/exe', self.original if data is None else data)
        target = self.posix + '/' + layout.WAMPY + suffix + (' (deleted)' if deleted else '')
        self.put('proc/123/exe.target', target.encode())

    def generated(self, rollback=False):
        with patch.object(transaction, 'HASHES', {'/interface': digest(b'API')}), patch.object(transaction, 'RADIO_MD5', {}), patch.object(transaction, 'WAMPY_SHA256', digest(self.original)):
            # The shared service helper has its own pinned digest.
            try:
                from first_install import services
            except ImportError:
                return transaction.script('/contents/stage', '/contents/backup', self.manifest, rollback)
            with patch.object(services, 'WAMPY_SHA256', digest(self.original)):
                return transaction.script('/contents/stage', '/contents/backup', self.manifest, rollback)

    def run_script(self, script):
        # Isolate every production filesystem root, preserving relative payload paths.
        script = script.replace(transaction.B, '__BB__').replace('/payload/system', '/payload/__SYS__').replace('/payload/contents', '/payload/__CONT__')
        roots = ['/system', '/contents', '/data', '/proc', '/tmp', '/init.wampy.rc', '/interface']
        for i, name in enumerate(roots):
            script = script.replace(name, f'__ROOT{i}__')
        for i, name in enumerate(roots):
            script = script.replace(f'__ROOT{i}__', self.posix + name)
        script = script.replace('__BB__', self.posix + '/bin/busybox').replace('__SYS__', 'system').replace('__CONT__', 'contents')
        # Service config is device input; map it to the same isolated path too.
        self.put('init.wampy.rc', ('service wampy /bin/logwrapper ' + self.posix + '/' + layout.WAMPY + '\n  oneshot\n').encode())
        target = self.put('transaction.sh', script.encode())
        env = dict(os.environ, TEST_ROOT=self.posix)
        env['PATH'] = str(self.root / 'bin') + os.pathsep + env['PATH']
        return subprocess.run(['sh', shell_path(target)], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)

    def assert_success(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('remount,ro', (self.root / 'mount.log').read_text())
        self.assertFalse((self.root / 'held-inode').exists())

    def test_running_bootstrap_is_stopped_before_replacement(self):
        result = self.run_script(self.generated())
        self.assert_success(result)
        self.assertTrue((self.root / 'data/zx300-remix-first/complete').exists())
        self.assertEqual((self.root / 'service.log').read_text().splitlines(), ['stop wampy'])
        self.assertEqual((self.root / 'contents/backup/wampy').read_bytes(), self.original)

    def test_deleted_pinned_executable_is_stopped(self):
        self.holder(deleted=True)
        self.assert_success(self.run_script(self.generated()))

    def test_rollback_stops_original_copy_before_removing_it(self):
        # First install with the service already stopped, then model a running original.
        self.put('service', b'stopped\n')
        (self.root / 'proc/123/exe').unlink()
        self.assert_success(self.run_script(self.generated()))
        self.put('service', b'running\n')
        self.holder(suffix='.zx300-original')
        self.assert_success(self.run_script(self.generated(rollback=True)))
        self.assertEqual((self.root / layout.WAMPY).read_bytes(), self.original)
        self.assertTrue((self.root / 'data/zx300-remix-first/rolled-back').exists())

    def test_failed_stop_and_unknown_service_never_mount_writable(self):
        for mode in ('stop-fails', 'stuck', 'unknown', 'orphan', 'wrong-hash'):
            with self.subTest(mode=mode):
                self.put('service', b'stopped\n' if mode == 'orphan' else b'unknown\n' if mode == 'unknown' else b'running\n')
                self.holder(data=b'foreign executable' if mode == 'wrong-hash' else None)
                if mode in ('stop-fails', 'stuck'):
                    self.put(mode, b'')
                result = self.run_script(self.generated())
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse((self.root / 'mount.log').exists())
                self.assertFalse((self.root / 'data/zx300-remix-first').exists())
                self.assertEqual((self.root / layout.WAMPY).read_bytes(), self.original)
                if mode in ('stop-fails', 'stuck'):
                    (self.root / mode).unlink()

    def test_bad_model_or_interface_does_not_stop_service(self):
        self.put('proc/cmdline', b'icx_pm_helper.icx_modelid=0x10000000\n')
        self.assertNotEqual(self.run_script(self.generated()).returncode, 0)
        self.put('proc/cmdline', b'icx_pm_helper.icx_modelid=0x23000004\n')
        self.put('interface', b'wrong')
        self.assertNotEqual(self.run_script(self.generated()).returncode, 0)
        self.assertFalse((self.root / 'service.log').exists())
        self.assertFalse((self.root / 'mount.log').exists())

    def test_write_failure_restores_entry_and_readonly(self):
        self.put('fail-rename', b'')
        result = self.run_script(self.generated())
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.root / layout.WAMPY).read_bytes(), self.original)
        self.assertEqual((self.root / layout.APPCFG).read_bytes(), self.config)
        self.assertFalse((self.root / 'data/zx300-remix-first/complete').exists())
        self.assertFalse((self.root / 'held-inode').exists())
        self.assertIn('remount,ro', (self.root / 'mount.log').read_text())

    def test_uninstall_releases_wampy_before_restoring_entry(self):
        from first_install import services
        token = '1' * 32
        remote = 'contents/ZX300-Remix-Uninstall/' + token
        self.put(remote + '/token', token.encode())
        self.put(remote + '/wampy', self.original)
        self.put(remote + '/appcfg', self.config)
        with patch.object(services, 'WAMPY_SHA256', digest(self.original)):
            script = remix_uninstall.removal_script(token, {'wampy': digest(self.original), 'appcfg': digest(self.config)})
        self.assert_success(self.run_script(script))
        self.assertTrue((self.root / remote / 'removed').exists())
        self.assertEqual((self.root / layout.WAMPY).read_bytes(), self.original)


if __name__ == '__main__':
    unittest.main()
