"""Exercise the PAN stream power policy against disposable sysfs files."""
import os
import shlex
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
    def test_playback_lease(self):
        exe = self.base / ("power.exe" if os.name == "nt" else "power")
        subprocess.run(shlex.split(os.environ.get("CC", "cc")) + [
            "-std=c11", "-UNDEBUG", str(ROOT / "tools/native-cloud/test_playback_power.c"),
            "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True, timeout=10)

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
        self.floor = self.limit.with_name("cpu_num_base")
        self.screen = sysfs / "class/leds/lcd-backlight/brightness"
        for path, value in ((self.hotplug, "0\n"), (self.limit, "2\n"),
                            (self.floor, "1\n"), (self.screen, "0\n"),
                            (self.governor, "hotplug\n"),
                            (self.cpu1, "0\n"), (self.wake, ""), (self.unwake, "")):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value.encode())
        self.env = dict(os.environ, ZX300_STREAM_SYS=shell_path(sysfs),
                        STREAM_SCRIPT=shell_path(SCRIPT), SESSION=shell_path(self.session),
                        B="/usr/bin/env")

    def run_policy(self, active=True):
        self.wake.write_bytes(b"powerservice_wake_lock " + (b"zx300_pan_stream" if active else b"zx300_cloud_playback") + b"\n")
        command = 'set -eu; . "$STREAM_SCRIPT"; stream_cpu_update "$SESSION"'
        subprocess.run([self.shell, "-c", command], env=self.env, check=True,
                       capture_output=True, text=True)

    def test_only_dark_stream_requests_two_cores_without_disabling_governor(self):
        for brightness, active, expected in [(30, True, 1), (0, False, 1), (0, True, 2),
                                             (0, True, 2), (20, True, 1), (0, True, 2), (0, False, 1)]:
            self.screen.write_bytes(f"{brightness}\n".encode())
            self.run_policy(active)
            self.assertEqual(self.floor.read_text().strip(), str(expected))
            self.assertEqual(self.hotplug.read_text().strip(), "0")
            self.assertEqual(self.cpu1.read_text().strip(), "0")
            self.assertEqual(self.unwake.read_text(), "")
            self.assertEqual((self.session / "stream-base-before").exists(), expected == 2)

    def test_existing_full_floor_is_not_ours_to_restore(self):
        self.floor.write_bytes(b"2\n")
        self.run_policy()
        self.run_policy(False)
        self.assertEqual(self.floor.read_text().strip(), "2")

    def test_missing_control_is_not_created(self):
        self.floor.unlink()
        self.run_policy()
        self.assertFalse(self.floor.exists())
        self.assertEqual(self.cpu1.read_text().strip(), "0")

    def test_full_restore_and_stale_watchdog(self):
        run = self.base / "run"
        run.mkdir()
        (run / "lock").mkdir()
        self.session = run / "session-test"
        self.session.mkdir()
        self.env["SESSION"] = shell_path(self.session)
        (self.session / "stop").touch()
        (run / "active").write_bytes((self.env["SESSION"]+"\n").encode())
        script = SCRIPT.with_name("network_restore.sh").read_text()
        script = script.replace("/tmp/zx300-pan-r22", shell_path(run)).replace(
            "/system/vendor/rockbox-zx300/network", shell_path(SCRIPT.parent)).replace(
            "/system/xbin/busybox", "/usr/bin/env")
        self.run_policy()
        self.assertEqual(self.floor.read_text().strip(), "2")
        def restore():
            subprocess.run([self.shell, "-c", script, "test", self.env["SESSION"]],
                           env=self.env, check=True, capture_output=True, text=True)
        restore()
        self.assertTrue((self.session / "done").exists())
        self.assertEqual(self.floor.read_text().strip(), "1")
        self.assertFalse((run / "lock").exists())
        (self.session / "done").unlink()
        (self.session / "restoring").rmdir()
        (run / "lock").mkdir()
        (run / "active").write_bytes(b"another-session\n")
        (self.session / "stream-base-before").write_bytes(b"1\n")
        self.floor.write_bytes(b"2\n")
        restore()
        self.assertTrue((run / "lock").exists())
        self.assertEqual(self.floor.read_text().strip(), "2")

    def test_missing_backlight_releases_our_override(self):
        self.run_policy()
        self.screen.unlink()
        self.run_policy()
        self.assertEqual(self.floor.read_text().strip(), "1")

    def test_unsupported_governor_never_changes_cpu_policy(self):
        self.governor.write_bytes(b"ondemand\n")
        self.run_policy(True)
        self.assertEqual(self.hotplug.read_text().strip(), "0")
        self.assertEqual(self.cpu1.read_text().strip(), "0")
        self.assertEqual(self.floor.read_text().strip(), "1")
        self.run_policy(False)
        self.assertEqual(self.unwake.read_text(), "")

    def test_recovery_restores_owned_floor(self):
        self.run_policy(True)
        subprocess.run([self.shell, "-c", 'set -eu; . "$STREAM_SCRIPT"; stream_cpu_release "$SESSION"'],
                       env=self.env, check=True, capture_output=True, text=True)
        self.assertEqual(self.hotplug.read_text().strip(), "0")
        self.assertEqual(self.floor.read_text().strip(), "1")
        self.assertFalse((self.session / "stream-base-before").exists())

    def test_existing_disabled_governor_is_not_overwritten(self):
        self.hotplug.write_bytes(b"1\n")
        self.run_policy(True)
        self.assertEqual(self.floor.read_text().strip(), "1")
        self.run_policy(False)
        self.assertEqual(self.hotplug.read_text().strip(), "1")
        self.assertEqual(self.cpu1.read_text().strip(), "0")

    def test_one_core_limit_blocks_boost_and_releases_existing_boost(self):
        self.limit.write_bytes(b"1\n")
        self.run_policy(True)
        self.assertEqual(self.hotplug.read_text().strip(), "0")
        self.assertEqual(self.cpu1.read_text().strip(), "0")
        self.limit.write_bytes(b"2\n")
        self.run_policy(True)
        self.assertEqual(self.floor.read_text().strip(), "2")
        self.limit.write_bytes(b"1\n")
        self.run_policy(True)
        self.assertEqual(self.hotplug.read_text().strip(), "0")
        self.assertEqual(self.floor.read_text().strip(), "1")
        self.assertFalse((self.session / "stream-base-before").exists())

    def test_restore_failure_keeps_record_for_watchdog_retry(self):
        self.run_policy(True)
        self.floor.unlink()
        result = subprocess.run([self.shell, "-c",
                                 'set -eu; . "$STREAM_SCRIPT"; stream_cpu_release "$SESSION"'],
                                env=self.env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.session / "stream-base-before").exists())
        self.floor.write_bytes(b"2\n")
        self.run_policy(False)
        self.assertEqual(self.floor.read_text().strip(), "1")


if __name__ == "__main__":
    unittest.main()
