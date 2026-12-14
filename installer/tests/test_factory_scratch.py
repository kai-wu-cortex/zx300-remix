"""Host-only recovery scratch checks. No mount, updater or device commands."""
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'installer'), str(ROOT/'tools')]
from portable_contract import MODEL, STOCK, RECOVERY, factory_guards, factory_scratch_guards
import stock_bootstrap

BASH = Path('C:/Program Files/Git/bin/bash.exe') if os.name == 'nt' else shutil.which('bash')
SOURCE = dict(id='1'*16, nonce='2'*64, policy='explicit-skip', model_id=MODEL,
              device_sha256='3'*64, usb_serial_sha256='4'*64)
MOUNT = 'tmpfs ./shm tmpfs rw,relatime,size=65536k 0 0\n'
DF = 'tmpfs 65536 0 65536 0% ./shm\n'


class FactoryScratch(unittest.TestCase):
    def test_factory_checks_scratch_before_creating_backups(self):
        for policy in ('full', 'explicit-skip'):
            guard = '\n'.join(factory_guards(dict(SOURCE, policy=policy)))
            self.assertIn('\n'.join(factory_scratch_guards(SOURCE['id'])), guard)
            self.assertNotIn('df -k /opt2', guard)
            self.assertLess(guard.index('df -k /dev/shm'), guard.index('mkdir "$TX/sony-before"'))
        with self.assertRaises(ValueError):
            factory_scratch_guards('../untrusted')

    @unittest.skipUnless(BASH and Path(BASH).is_file(), 'Bash required')
    def test_stock_recovery_layout_and_closed_failures(self):
        # Stock recovery creates a 64 MiB tmpfs, not /opt2. Use the actual
        # guard subshell on a private directory with simulated mount and df.
        lines = [line.replace('/dev/shm', './shm').replace('/proc/mounts', './mounts')
                 for line in factory_scratch_guards(SOURCE['id'])]
        shell = r'''PATH=/usr/bin:/bin:$PATH
B=bb
bb() {
    case "$1" in
        awk|printf) "$@" ;;
        df) test "$*" = 'df -k ./shm' && cat ./df && test ! -e ./df-error ;;
        *) exit 97 ;;
    esac
}
''' + stock_bootstrap.checked_guard(lines) + '\necho ALLOWED\n'
        for case, mounts, df in (
            ('ready', MOUNT, DF),
            ('missing-directory', MOUNT, DF),
            ('not-mounted', '', DF),
            ('wrong-fs', MOUNT.replace('tmpfs', 'ext4'), DF),
            ('noexec', MOUNT.replace('rw', 'rw,noexec'), DF),
            ('read-only', MOUNT.replace('rw', 'ro'), DF),
            ('duplicate', MOUNT + MOUNT, DF),
            ('wrong-device', MOUNT, DF.replace('./shm', '/dev')),
            ('short', MOUNT, 'tmpfs 65536 4 65532 0% ./shm\n'),
            ('invalid', MOUNT, 'tmpfs 65536 0 unknown 0% ./shm\n'),
            ('df-error', MOUNT, DF),
            ('collision', MOUNT, DF),
        ):
            with self.subTest(case=case), TemporaryDirectory() as tmp:
                root = Path(tmp)
                if case != 'missing-directory':
                    (root/'shm').mkdir()
                if case == 'collision':
                    (root/'shm'/('zx300-first-'+SOURCE['id'])).mkdir()
                if case == 'df-error':
                    (root/'df-error').touch()
                (root/'mounts').write_bytes(mounts.encode())
                (root/'df').write_bytes(df.encode())
                result = subprocess.run([str(BASH), '--noprofile', '--norc', '-c', shell],
                                        cwd=root, capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode == 0, case == 'ready', result.stderr)
                self.assertEqual('ALLOWED' in result.stdout, case == 'ready')

    @unittest.skipUnless(os.environ.get('ZX300_VERIFIED_KIT'), 'Verified local Windows kit required')
    def test_factory_only_relocates_bootstrap_and_embedded_backup_together(self):
        from portable_package import read_upstream
        raw = read_upstream(Path(os.environ['ZX300_VERIFIED_KIT'])/'bundle/nw-zx300.tar.gz')
        boot = ROOT/'installer/bootstrap'
        for factory in (SOURCE, None):
            with self.subTest(factory=factory is not None):
                _, data, script = stock_bootstrap.build(
                    raw, (boot/'run-stock.sh').read_bytes(), (boot/'enable-adb.sh').read_bytes(),
                    identity=SOURCE['id'], device_sha256=SOURCE['device_sha256'], recovery=RECOVERY,
                    stock=STOCK, history={}, factory=factory)
                with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                    run = archive.extractfile('run.sh').read().decode()
                workdir = ('/dev/shm' if factory else '/opt2')+'/zx300-first-'+SOURCE['id']
                self.assertIn('WORKDIR='+workdir+'\n', script)
                self.assertIn('$B cp '+workdir+'/boot "$BACKUP/boot-before.img"', run)
                self.assertIn('$B cmp '+workdir+'/boot "$BACKUP/boot-before.img"', run)
                self.assertIn('test ! -e /opt2/stock/conf_bk', script)
                self.assertEqual('mount -o remount,rw,noatime /opt2' in script, not factory)
                if factory:
                    self.assertNotIn('/opt2/workdir', run)
                    self.assertIn('(umask 077; ${MKDIR} "${WORKDIR}") || exit 41', script)
                    self.assertLess(script.index('df -k /dev/shm'), script.index('WORKDIR='+workdir))


if __name__ == '__main__':
    unittest.main()
