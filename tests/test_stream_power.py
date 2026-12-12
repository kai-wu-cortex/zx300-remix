"""Exercise the PAN stream power policy against disposable sysfs files."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/pan/stream_power.sh"


def shell_path(path):
    text = Path(path).as_posix()
    return "/" + text[0].lower() + text[2:] if os.name == "nt" else text


class StreamPower(unittest.TestCase):
    def setUp(self):
        self.shell = shutil.which("sh")
        if os.name == "nt":
            candidate = Path("C:/Program Files/Git/bin/bash.exe")
            self.shell = str(candidate) if candidate.is_file() else None
        if not self.shell:
            self.skipTest("POSIX shell is unavailable")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.session = self.base / "session"
        self.session.mkdir()
        sysfs = self.base / "sys"
        self.hotplug = sysfs / "devices/system/cpu/cpufreq/hotplug/is_cpu_hotplug_disable"
        self.limit = sysfs / "devices/system/cpu/cpufreq/hotplug/cpu_num_limit"
        self.governor = sysfs / "devices/system/cpu/cpu0/cpufreq/scaling_governor"
        self.cpu1 = sysfs / "devices/system/cpu/cpu1/online"
        self.wake = sysfs / "power/wake_lock"
        self.unwake = sysfs / "power/wake_unlock"
        for path, value in ((self.hotplug, "0\n"), (self.limit, "2\n"),
                            (self.governor, "hotplug\n"),
                            (self.cpu1, "0\n"), (self.wake, ""), (self.unwake, "")):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value)
        self.env = dict(os.environ, ZX300_STREAM_SYS=shell_path(sysfs),
                        STREAM_SCRIPT=shell_path(SCRIPT), SESSION=shell_path(self.session),
                        B="/usr/bin/env")

    def run_policy(self, active):
        command = 'set -eu; . "$STREAM_SCRIPT"; stream_cpu_update "$SESSION" ' + str(int(active))
        subprocess.run([self.shell, "-c", command], env=self.env, check=True,
                       capture_output=True, text=True)

    def test_stream_keeps_second_core_then_restores_governor(self):
        self.run_policy(True)
        self.assertEqual(self.hotplug.read_text().strip(), "1")
        self.assertEqual(self.cpu1.read_text().strip(), "1")
        self.assertEqual(self.wake.read_text(), "zx300_pan_stream 5000000000")
        self.assertTrue((self.session / "stream-hotplug-before").exists())
        self.run_policy(False)
        self.assertEqual(self.hotplug.read_text().strip(), "0")
        self.assertEqual(self.unwake.read_text(), "zx300_pan_stream")
        self.assertFalse((self.session / "stream-hotplug-before").exists())

    def test_unsupported_governor_never_changes_cpu_policy(self):
        self.governor.write_text("ondemand\n")
        self.run_policy(True)
        self.assertEqual(self.hotplug.read_text().strip(), "0")
        self.assertEqual(self.cpu1.read_text().strip(), "0")
        self.assertFalse((self.session / "stream-hotplug-before").exists())
        self.run_policy(False)
        self.assertEqual(self.unwake.read_text(), "zx300_pan_stream")

    def test_recovery_restores_owned_hotplug_change(self):
        self.run_policy(True)
        subprocess.run([self.shell, "-c", 'set -eu; . "$STREAM_SCRIPT"; stream_cpu_release "$SESSION"'],
                       env=self.env, check=True, capture_output=True, text=True)
        self.assertEqual(self.hotplug.read_text().strip(), "0")
        self.assertFalse((self.session / "stream-wake-owned").exists())

    def test_existing_disabled_governor_is_not_overwritten(self):
        self.hotplug.write_text("1\n")
        self.run_policy(True)
        self.run_policy(False)
        self.assertEqual(self.hotplug.read_text().strip(), "1")
        self.assertEqual(self.cpu1.read_text().strip(), "0")

    def test_one_core_limit_blocks_boost_and_releases_existing_boost(self):
        self.limit.write_text("1\n")
        self.run_policy(True)
        self.assertEqual(self.hotplug.read_text().strip(), "0")
        self.assertEqual(self.cpu1.read_text().strip(), "0")
        self.limit.write_text("2\n")
        self.run_policy(True)
        self.assertEqual(self.hotplug.read_text().strip(), "1")
        self.limit.write_text("1\n")
        self.run_policy(True)
        self.assertEqual(self.hotplug.read_text().strip(), "0")
        self.assertFalse((self.session / "stream-hotplug-before").exists())

    def test_restore_failure_keeps_record_for_watchdog_retry(self):
        self.run_policy(True)
        self.hotplug.unlink()
        result = subprocess.run([self.shell, "-c",
                                 'set -eu; . "$STREAM_SCRIPT"; stream_cpu_release "$SESSION"'],
                                env=self.env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.session / "stream-hotplug-before").exists())
        self.hotplug.write_text("1\n")
        self.run_policy(False)
        self.assertEqual(self.hotplug.read_text().strip(), "0")


if __name__ == "__main__":
    unittest.main()
