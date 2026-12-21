"""Run generated restore scripts only against synthetic files and a fake BusyBox.

No adb, real mounts, real process signals or device paths are used. Mode metadata
is simulated explicitly because Windows files cannot represent Unix 0600; cp -p,
chmod and mv update that metadata independently of file content.
"""
from copy import deepcopy
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import test_source_engine as shared
import source_reconcile_engine as engine

ID = shared.IDENT
SHA = lambda data: hashlib.sha256(data).hexdigest()
ROWS = [dict(path=p, before=SHA(('before%d' % i).encode()), before_size=7,
             before_mode=0o600 if i == 2 else 0o755,
             after=SHA(('after%d' % i).encode()), size=6, mode=engine.MODES[i])
        for i, p in enumerate(engine.PATHS)]


class Generation(unittest.TestCase):
    def test_fixed_roles_modes_and_namespaces(self):
        code = engine.generate(ID, ROWS, 'true', SHA(b'pending'), SHA(b'checks')).decode()
        self.assertIn('PRIVATE=/data/zx300-remix-restore-' + ID, code)
        self.assertIn('TX=/' + engine.BASE + 'restore-' + ID, code)
        self.assertIn('STAGE=/tmp/zx-restore-' + ID, code)
        self.assertNotIn('/source-', code)
        self.assertNotIn('reboot', code)
        self.assertNotIn('result.txt', code)
        self.assertIn('baseline_table\nrestore_enabled', code)
        self.assertIn('cloud-music cloud-player', code)
        self.assertIn('zx-sony-stream', code)
        self.assertEqual([s.strip() for s in code.splitlines() if 'kill ' in s], ['$B kill -15 "$pid"'])
        self.assertLess(code.index('$B flock -n 7'), code.index('\nadmit\n'))
        self.assertLess(code.index('$B flock -n 6'), code.index('\nadmit\n'))
        self.assertIn('$B cp -p "$TX/backup/2"', code)
        self.assertIn(' 7 600', code)
        for rows in (ROWS[:3], ROWS[::-1], ROWS + [ROWS[0]],
                     [dict(ROWS[0], path=engine.CHECKS)] + ROWS[1:],
                     ROWS[:2] + [dict(ROWS[2], before=None)] + ROWS[3:],
                     ROWS[:2] + [dict(ROWS[2], before_mode=0o777)] + ROWS[3:],
                     ROWS[:2] + [dict(ROWS[2], mode=0o600)] + ROWS[3:],
                     [dict(ROWS[0], before_mode=0o644)] + ROWS[1:],
                     [dict(ROWS[0], before_size=True)] + ROWS[1:]):
            with self.subTest(rows=rows):
                with self.assertRaises(ValueError):
                    engine.generate(ID, rows, 'true', SHA(b'pending'), SHA(b'checks'))
        for args in ((ID, '', SHA(b'pending'), SHA(b'checks')),
                     (ID, 'true', '-', SHA(b'checks')), (ID, 'true', SHA(b'pending'), '-'),
                     ('../' + ID, 'true', SHA(b'pending'), SHA(b'checks'))):
            with self.assertRaises(ValueError):
                engine.generate(args[0], ROWS, *args[1:])


BB = r'''
modefile() { printf 'mode-meta/%s' "${1#./}"; }
modeget() {
 local m=$(modefile "$1")
 if test -f "$m"; then cat "$m"; else echo 600; fi
}
modeset() {
 local m=$(modefile "$1")
 command mkdir -p "${m%/*}"
 printf '%s\n' "$2" > "$m"
}
bb() {
 local op=$1
 shift
 case "$op" in
  id) echo 0;;
  sync) :;;
  flock) echo "$2" >> locks; test ! -e "locked-$2";;
  pidof)
   case "$1" in
    client|client-audio|cloud-player|cloud-music|sony-stream-catalog-reader|sony-catalog-indexer)
     test -e "running-$1" || return 1; echo 501; return 0;;
    launcher) test -e running || return 1; cat running;;
    *) return 98;;
   esac;;
  readlink)
   test "$1" = ./device/proc/4242/exe || return 98
   if test -e swapped; then cat swapped > ./device/proc/4242/stat; fi
   cat exe-path;;
  kill)
   test "$1" = -15 && test "$2" = 4242 || return 99
   echo "$*" >> signals
   test ! -e refuse || return 1
   if test -e linger; then return 0; fi
   command mv ./device/proc/4242 ./device/proc/exited
   command mv ./device/tmp/zx300-launcher.pid old-pid
   command mv running stopped;;
  usleep) test "$1" = 100000;;
  stat)
   case "$2" in
    %a:%u:%h) printf '%s:0:1\n' "$(modeget "$3")";;
    %a:%u) echo 700:0;;
    %d) echo 1;;
    %s:%a:%u:%h) printf '%s:%s:0:1\n' "$(stat -c %s "$3")" "$(modeget "$3")";;
    %s) stat -c %s "$3";;
    *) return 98;;
   esac;;
  df) if test -e no-space; then echo 'unit 0 0 0'; else echo 'unit 0 0 900000'; fi;;
  mount)
   test "$3" = ./device/system || return 96
   echo "$2" >> remounts
   case "$2" in
    remount,rw)
     test -f ./device/data/zx300-remix-restore-abcdef1234567890/enabled.saved || return 97
     test ! -e ./device/data/rockbox-zx300/enabled || return 97
     test ! -e running || return 97
     echo '/emmc@android ./device/system ext4 rw,noatime' > ./device/proc/mounts;;
    remount,ro) echo '/emmc@android ./device/system ext4 ro,noatime' > ./device/proc/mounts;;
    *) return 95;;
   esac;;
  cp)
   local preserve=0
   if test "$1" = -p; then preserve=1; shift; fi
   command cp "$1" "$2" || return $?
   if test "$preserve" = 1; then modeset "$2" "$(modeget "$1")"; else modeset "$2" 600; fi;;
  chmod) modeset "$2" "$1";;
  mv)
   if test -e fail-write && test "$2" = ./device/system/vendor/rockbox-zx300/launcher; then
    command mv fail-write fault-exercised; return 84
   fi
   local m=$(modeget "$1")
   command mv "$@" || return $?
   modeset "$2" "$m";;
  sha256sum|awk|cat|cut|mkdir|printf) command "$op" "$@";;
  *) echo "Unexpected applet $op" >&2; return 99;;
 esac
}
'''


@unittest.skipUnless(shared.SHELL and Path(shared.SHELL).exists(), 'requires bash')
class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.device = self.root / 'device'
        stage, private, tx = engine.paths(ID)
        self.stage, self.private, self.tx = [self.device / p[1:] for p in (stage, private, tx)]
        self.enabled = self.device / 'data/rockbox-zx300/enabled'
        self.saved = self.private / 'enabled.saved'
        self.mounts = self.device / 'proc/mounts'
        self.rows = deepcopy(ROWS)
        self.put('contents/.zx300-native-update.lock', b'')
        self.put('data/zx300-remix-first.lock', b'')
        self.put('tmp/zx300-launcher.lock', b'')
        self.put('proc/asound/card0/pcm0p/sub0/status', b'closed\n')
        self.put('sys/class/android_usb/android0/f_mass_storage/lun/file', b'')
        self.put('proc/mounts', b'/emmc@android ./device/system ext4 ro,noatime\n')
        self.put(private[1:] + '/pending', b'pending')
        self.put('data/rockbox-zx300/enabled', b'marker')
        self.checks = b''
        for i, row in enumerate(self.rows):
            self.put(row['path'], ('before%d' % i).encode(), row['before_mode'])
            self.put(stage[1:] + '/new/' + row['path'], ('after%d' % i).encode())
            self.checks += (row['after'] + '  ./device/' + row['path'] + '\n').encode()
        self.put(engine.BASE + 'untouched', b'keep')
        self.checks += (SHA(b'keep') + '  ./device/' + engine.BASE + 'untouched\n').encode()
        self.put(engine.CHECKS, self.checks, 0o644)
        # Existing records must survive apply and undo byte-for-byte.
        self.put('data/zx300-remix-source-old/result', b'old source receipt')
        self.put('contents/RXold/result.txt', b'old firmware receipt')

    def modepath(self, p):
        return self.root / 'mode-meta' / p.relative_to(self.root)

    def mode(self, p):
        return int(self.modepath(p).read_text().strip(), 8)

    def put(self, name, data, mode=0o600):
        p = self.device / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        m = self.modepath(p)
        m.parent.mkdir(parents=True, exist_ok=True)
        m.write_text('%o\n' % mode)
        return p

    def launch(self):
        self.put('proc/4242/exe', (self.device / engine.PATHS[3]).read_bytes())
        self.put('proc/4242/stat', b'4242 (launcher) S ' + b'0 ' * 18 + b'1234\n')
        self.put('tmp/zx300-launcher.pid', b'4242\n')
        (self.root / 'exe-path').write_text('./device/' + engine.PATHS[3] + '\n')
        (self.root / 'running').write_text('4242\n')

    def execute(self, rollback=False, guards='test -f locks', interrupt=False):
        code = engine.generate(ID, self.rows, guards, SHA(b'pending'), SHA(self.checks), rollback).decode()
        code = code.replace('B=/system/xbin/busybox', 'B=bb')
        code = re.sub(r'(?<![\w.$/-])/(system|contents|tmp|sys|proc|data)\b', r'./device/\1', code)
        code = code.replace('ROOT=\n', 'ROOT=./device\n').replace(' cd /\n', ' :\n')
        if interrupt:
            trigger = ' "$ROOT/' + engine.PATHS[1] + '"\n$B sync\n'
            self.assertIn(trigger, code)
            head, tail = code.rsplit(trigger, 1)
            code = head + trigger + 'exit 85\n' + tail
            code = code.replace('trap cleanup EXIT', 'trap - EXIT')
        code = BB + code.replace("$B sh -s <<'ZX_ENGINE_EOF'\n", "bash -s <<'ZX_ENGINE_EOF'\n" + BB)
        result = subprocess.run([shared.SHELL, '-s'], cwd=self.root, input=code,
                                text=True, capture_output=True, timeout=90)
        self.assertNotIn('Unexpected applet', result.stderr)
        return result

    def assert_files(self, side):
        for i, row in enumerate(self.rows):
            p = self.device / row['path']
            self.assertEqual(p.read_bytes(), ((side + '%d') % i).encode())
            self.assertEqual(self.mode(p), row['before_mode' if side == 'before' else 'mode'])
        self.assertEqual((self.device / engine.CHECKS).read_bytes(), self.checks)
        self.assertEqual((self.device / 'data/zx300-remix-source-old/result').read_bytes(), b'old source receipt')
        self.assertEqual((self.device / 'contents/RXold/result.txt').read_bytes(), b'old firmware receipt')

    def assert_enabled(self):
        self.assertIn(' ext4 ro,', self.mounts.read_text())
        self.assertFalse(self.saved.exists())
        self.assertEqual(self.enabled.read_bytes(), b'marker')

    def test_commit_undo_without_staging_preserves_actual_modes(self):
        self.launch()
        p = self.execute()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('RESTORE_COMMITTED', p.stdout)
        self.assert_files('after');self.assert_enabled()
        self.assertEqual(self.mode(self.tx / 'backup/2'), 0o600)
        self.assertEqual((self.root / 'locks').read_text().splitlines(), ['7', '6', '4', '9'])
        self.assertEqual((self.root / 'signals').read_text().splitlines(), ['-15 4242'])
        self.assertNotEqual(self.execute().returncode, 0)
        self.stage.rename(self.stage.with_name('retained-stage'))
        p = self.execute(rollback=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('RESTORE_ROLLED_BACK', p.stdout)
        self.assert_files('before');self.assert_enabled()
        self.assertEqual(self.execute(rollback=True).returncode, 0)

    def test_failure_after_three_files_restores_bytes_and_0600(self):
        (self.root / 'fail-write').touch()
        p = self.execute()
        self.assertNotEqual(p.returncode, 0)
        self.assertTrue((self.root / 'fault-exercised').exists(), p.stderr)
        self.assertEqual((self.tx / 'state').read_text().strip(), 'rolled-back', p.stderr)
        self.assert_files('before');self.assert_enabled()

    def test_full_baseline_table_must_pass_before_enabled_is_restored(self):
        self.put(engine.BASE + 'untouched', b'foreign')
        p = self.execute()
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual((self.tx / 'state').read_text().strip(), 'rolled-back', p.stderr)
        self.assert_files('before');self.assert_enabled()

    def test_interrupted_write_recovery_retains_stage_independence(self):
        p = self.execute(interrupt=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual((self.tx / 'state').read_text().strip(), 'writing')
        self.assertTrue(self.saved.exists());self.assertFalse(self.enabled.exists())
        self.mounts.write_bytes(b'/emmc@android ./device/system ext4 ro,noatime\n')
        self.stage.rename(self.stage.with_name('retained-stage'))
        (self.tx / 'backup/2').write_bytes(b'corrupt')
        self.assertNotEqual(self.execute(rollback=True).returncode, 0)
        self.assertTrue(self.saved.exists());self.assertFalse(self.enabled.exists())
        (self.tx / 'backup/2').write_bytes(b'before2')
        p = self.execute(rollback=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assert_files('before');self.assert_enabled()

    def test_foreign_after_file_blocks_rollback_before_any_restore(self):
        self.assertEqual(self.execute().returncode, 0)
        target = self.device / engine.PATHS[2]
        target.write_bytes(b'foreign')
        p = self.execute(rollback=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual((self.tx / 'state').read_text().strip(), 'committed')
        self.assertEqual((self.device / engine.PATHS[0]).read_bytes(), b'after0')
        self.assertEqual(target.read_bytes(), b'foreign')

    def test_pan_audio_workers_and_storage_block_before_stop(self):
        self.launch()
        for name in ('running-client', 'running-client-audio', 'running-cloud-music', 'running-cloud-player',
                     'running-sony-stream-catalog-reader', 'running-sony-catalog-indexer',
                     'device/tmp/zx300-ui', 'device/tmp/zx300-launch-session',
                     'device/tmp/zx300-sony-dispatch.lock', 'device/tmp/zx300-pan-r22/lock'):
            with self.subTest(name=name):
                p = self.root / name;p.parent.mkdir(parents=True, exist_ok=True);p.touch()
                self.assertNotEqual(self.execute().returncode, 0)
                self.assertFalse((self.root / 'signals').exists());self.assertFalse(self.tx.exists())
                p.unlink()
        for name, content in (
            ('proc/asound/card0/pcm0p/sub0/status', b'RUNNING\n'),
            ('sys/class/android_usb/android0/f_mass_storage/lun/file', b'/dev/block/mmcblk0p27\n')):
            p = self.device / name;old = p.read_bytes();p.write_bytes(content)
            self.assertNotEqual(self.execute().returncode, 0)
            self.assertFalse((self.root / 'signals').exists());p.write_bytes(old)
        self.mounts.write_bytes(self.mounts.read_bytes() + b'zx-sony-stream /contents/MUSIC/ZXStream-123456 fuse ro 0 0\n')
        self.assertNotEqual(self.execute().returncode, 0)
        self.assertFalse((self.root / 'signals').exists());self.assertFalse(self.tx.exists())
        self.assert_files('before');self.assert_enabled()

    def test_admission_locks_checksums_and_space_reject_before_writes(self):
        self.assertNotEqual(self.execute(guards='false\ntrue').returncode, 0)
        for name in ('locked-7', 'locked-6', 'no-space'):
            p = self.root / name;p.touch()
            self.assertNotEqual(self.execute().returncode, 0);p.unlink()
        for p in (self.private / 'pending', self.device / engine.CHECKS,
                  self.device / engine.PATHS[0], self.stage / 'new' / engine.PATHS[1]):
            old = p.read_bytes();p.write_bytes(b'foreign')
            self.assertNotEqual(self.execute().returncode, 0);p.write_bytes(old)
        body_mode = self.modepath(self.device / engine.PATHS[2])
        body_mode.write_text('644\n')
        self.assertNotEqual(self.execute().returncode, 0)
        body_mode.write_text('600\n')
        self.assertFalse(self.tx.exists());self.assert_files('before');self.assert_enabled()

    def test_launcher_identity_and_failed_stop_do_not_write(self):
        self.launch()
        for name, wrong in (('running', b'4242 309\n'), ('exe-path', b'/foreign/launcher\n'),
                            ('device/proc/4242/exe', b'foreign'),
                            ('swapped', b'4242 (launcher) S ' + b'0 ' * 18 + b'1235\n')):
            p = self.root / name
            old = p.read_bytes() if p.exists() else None;p.write_bytes(wrong)
            self.assertNotEqual(self.execute().returncode, 0)
            self.assertFalse((self.root / 'signals').exists())
            if old is None:p.unlink()
            else:p.write_bytes(old)
            self.put('proc/4242/stat', b'4242 (launcher) S ' + b'0 ' * 18 + b'1234\n')
        for name in ('refuse', 'linger'):
            p = self.root / name;p.touch()
            self.assertNotEqual(self.execute().returncode, 0);p.unlink()
        self.assertFalse(self.tx.exists());self.assert_files('before');self.assert_enabled()


if __name__ == '__main__':
    unittest.main()
