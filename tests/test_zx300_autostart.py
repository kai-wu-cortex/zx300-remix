"""Exercise the actual boot shell script in a redirected device filesystem."""
from pathlib import Path
import os
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AutostartTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='zx300-boot-', dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ('system/vendor/rockbox-zx300', 'system/xbin',
                     'data/rockbox-zx300', 'contents', 'tmp', 'dev/graphics',
                     'proc/asound/card0/pcm1p/sub0'):
            (self.root/name).mkdir(parents=True)
        self.write('data/rockbox-zx300/enabled', '')
        self.write('data/rockbox-zx300/autostart', '')
        self.write('dev/graphics/fb0', '')
        self.write('proc/mounts', '/dev/storage /contents vfat rw 0 0\n')
        self.write('proc/asound/card0/pcm1p/sub0/status', 'closed\n')
        # Only fixed device paths are redirected; no test switches in firmware.
        script = (ROOT/'tools/zx300_autostart.sh').read_text()
        script = re.sub(r'/(?:system|data|tmp|proc|contents|dev)/',
                        lambda m: str(self.root)+m[0], script)
        self.write('autostart.sh', script)
        self.write('system/vendor/rockbox-zx300/run.sh', '''#!/bin/sh
echo launched >> "$TEST_ROOT/launches"
exit "${SESSION_RESULT:-0}"
''')
        fake = '''#!/bin/sh
tick=0
test ! -f "$TEST_ROOT/ticks" || read -r tick < "$TEST_ROOT/ticks"
case "$1" in
sleep)
    tick=$((tick + 1))
    echo "$tick" > "$TEST_ROOT/ticks"
    test "$tick" != "${DISABLE_AT:--1}" || : > "$TEST_ROOT/contents/ROCKBOX_DISABLE"
    test "$tick" != "${MANUAL_AT:--1}" || mkdir "$TEST_ROOT/tmp/zx300-launch-session"
    test "$tick" != "${IDLE_AT:--1}" || echo closed > "$TEST_ROOT/proc/asound/card0/pcm1p/sub0/status"
    test "$tick" != "${BUSY_AT:--1}" || echo RUNNING > "$TEST_ROOT/proc/asound/card0/pcm1p/sub0/status"
    exit 0;;
pidof)
    test "$tick" -ge "${SONY_AT:-0}"
    exit $?;;
esac
exec "$@"
'''
        p = self.write('system/xbin/busybox', fake)
        p.chmod(0o755)

    def write(self, path, value):
        p = self.root/path
        p.write_text(value)
        return p

    def run_boot(self, **options):
        return subprocess.run(['sh', str(self.root/'autostart.sh')],
                              env={**os.environ, 'TEST_ROOT':str(self.root), **options},
                              capture_output=True, text=True, timeout=30)

    def launches(self):
        p = self.root/'launches'
        return len(p.read_text().splitlines()) if p.exists() else 0

    def test_one_launch_per_boot_even_after_return_or_service_restart(self):
        self.assertEqual(self.run_boot().returncode, 0)
        self.assertEqual(self.launches(), 1)
        self.assertGreaterEqual(int((self.root/'ticks').read_text()), 15)
        self.assertEqual(self.run_boot().returncode, 0)
        self.assertEqual(self.launches(), 1)

    def test_failed_session_not_retried(self):
        self.assertEqual(self.run_boot(SESSION_RESULT='7').returncode, 7)
        self.run_boot()
        self.assertEqual(self.launches(), 1)

    def test_disabled_file_prevents_launch(self):
        self.write('contents/ROCKBOX_DISABLE', '')
        self.run_boot()
        self.assertEqual(self.launches(), 0)

    def test_missing_enable_flag(self):
        (self.root/'data/rockbox-zx300/autostart').unlink()
        self.run_boot()
        self.assertEqual(self.launches(), 0)
        self.assertFalse((self.root/'tmp/zx300-autostart-once').exists())

    def test_disable_while_waiting(self):
        self.run_boot(DISABLE_AT='3')
        self.assertEqual(self.launches(), 0)

    def test_manual_session_consumes_automatic_opportunity(self):
        self.run_boot(MANUAL_AT='3')
        (self.root/'tmp/zx300-launch-session').rmdir()
        self.run_boot()
        self.assertEqual(self.launches(), 0)

    def test_busy_audio_waits_for_five_idle_samples(self):
        self.write('proc/asound/card0/pcm1p/sub0/status', 'RUNNING\n')
        self.run_boot(IDLE_AT='20')
        self.assertEqual(self.launches(), 1)
        self.assertEqual(int((self.root/'ticks').read_text()), 24)

    def test_readiness_resets_when_audio_becomes_busy(self):
        self.run_boot(SONY_AT='14', BUSY_AT='17', IDLE_AT='21')
        self.assertEqual(self.launches(), 1)
        self.assertEqual(int((self.root/'ticks').read_text()), 25)

    def test_missing_sony_times_out(self):
        self.run_boot(SONY_AT='999')
        self.assertEqual(self.launches(), 0)
        self.assertEqual(int((self.root/'ticks').read_text()), 120)

    def test_missing_audio_endpoint_does_not_count_as_idle(self):
        (self.root/'proc/asound/card0/pcm1p/sub0/status').unlink()
        self.run_boot()
        self.assertEqual(self.launches(), 0)

    def test_storage_unmounted_does_not_launch(self):
        self.write('proc/mounts', '')
        self.run_boot()
        self.assertEqual(self.launches(), 0)
