"""Exercise the actual shell and rollback engine against an isolated fake device."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "installer"))
import source_engine as eng

IDENT = "abcdef1234567890"
SHA = lambda b: hashlib.sha256(b).hexdigest()
SHELL = "C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else shutil.which("bash")
ROWS = [dict(path=p, before=SHA(b"before"), before_mode=0o644, before_size=6,
             after=SHA(b"after"), mode=0o644, size=5) for p in eng.PATHS]
PAN_ROWS = ROWS[:4] + [dict(ROWS[0], path=eng.BASE+"network/"+name, before_mode=0o755, mode=0o755)
                       for name in ("client", "client-audio")] + ROWS[4:]


class Generation(unittest.TestCase):
    def test_rebuild_legacy_engine_exactly(self):
        # Existing resume-staged checks the original byte stream.
        for rollback, digest in [(False, '1ee4de280a116d375675fbdf44520d6c6d66526d7d3862f045dd5706ef739062'),
                                 (True, '4f785314486b59ad9eea48d4076dcd9c99da8b54487bdf6f9b95321bd0d9c219')]:
            self.assertEqual(SHA(eng.generate(IDENT, ROWS, "true", SHA(b"pending"), rollback)), digest)

    def test_client_pair_cannot_be_partial_reordered_or_nonexecutable(self):
        self.assertIn(b"network/client-audio", eng.generate(IDENT, PAN_ROWS, "true", SHA(b"pending")))
        entry = dict(PAN_ROWS[4], path=eng.ENTRY)
        for legacy in (ROWS, PAN_ROWS):
            updated = legacy[:-2]+[entry]+legacy[-2:]
            for rollback in (True, False):
                self.assertIn(b"sony-cloud-entry.sh", eng.generate(IDENT,updated,"true",SHA(b"pending"),rollback))
            with self.assertRaises(ValueError):
                eng.generate(IDENT,legacy[:-2]+[dict(entry,mode=0o644)]+legacy[-2:],"true",SHA(b"pending"))
        for bad in (PAN_ROWS[:5]+PAN_ROWS[6:], PAN_ROWS[:4]+PAN_ROWS[4:6][::-1]+PAN_ROWS[6:],
                    PAN_ROWS[:4]+[dict(PAN_ROWS[4], before_mode=0o644)]+PAN_ROWS[5:],
                    PAN_ROWS[:5]+[dict(PAN_ROWS[5], mode=0o644)]+PAN_ROWS[6:]):
            with self.assertRaises(ValueError):
                eng.generate(IDENT, bad, "true", SHA(b"pending"))

    def test_binding(self):
        code = eng.generate(IDENT, ROWS, "true", SHA(b"pending"))
        self.assertNotIn(b"/bin/nvpflag", code)
        self.assertNotIn(b"reboot", code)
        self.assertEqual([line.strip() for line in code.splitlines() if b"kill " in line],
                         [b'$B kill -15 "$pid"'])
        self.assertEqual(code.count(b"B=/system/xbin/busybox"), 3)
        old = eng.transaction.script(ROWS, transaction="/tmp/test")
        self.assertIn("B=/xbin/busybox\n", old)
        with self.assertRaises(ValueError):
            eng.transaction.script(ROWS, transaction="/tmp/test", busybox="/tmp/injected")
        for broken in (ROWS[::-1], ROWS[:-1], [dict(ROWS[0], before=None)]+ROWS[1:],
                       [dict(ROWS[0], before_mode=0o777)]+ROWS[1:],
                       [dict(ROWS[0], path="system/other")]+ROWS[1:]):
            with self.assertRaises(ValueError):
                eng.generate(IDENT, broken, "true", SHA(b"pending"))
        for bad in (("x"+IDENT, "true", SHA(b"pending")), (IDENT, "", SHA(b"pending")),
                    (IDENT, "true", "-"), (IDENT, "x\ry", SHA(b"pending"))):
            with self.assertRaises(ValueError):
                eng.generate(bad[0], ROWS, bad[1], bad[2])


# The fake never runs mount, sync or id, and rejects unknown applets. In the
# fixture the stat owner is always root. File sizes and digests are real.
BB = r"""
bb() {
 local op=$1
 shift
 case "$op" in
  id) echo 0;;
  sync) :;;
  flock) echo "$2" >> locks; test ! -e "locked-$2";;
  pidof)
   case "$1" in
    client|client-audio) test -e "running-$1" || return 1; echo 501; return 0;;
   esac
   test "$1" = launcher || return 98
   test -e running || return 1
   cat running;;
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
    %a:%u:%h) echo 600:0:1;;
    %d) echo 1;;
    %s:%a:%u:%h)
     case "$3" in
      */network/client|*/network/client-audio|*/backup/4|*/backup/5)
       if test -e pan-layout; then printf '%s:755:0:1\n' "$(stat -c %s "$3")"; return; fi;;
     esac
     printf '%s:644:0:1\n' "$(stat -c %s "$3")";;
    %s) stat -c %s "$3";;
    *) return 98;;
   esac;;
  df) echo 'unit 0 0 900000';;
  mount)
   test "$3" = ./device/system || return 96
   case "$2" in
    remount,rw) test -f ./device/data/zx300-remix-source-abcdef1234567890/enabled.saved || return 97
                test ! -e ./device/data/rockbox-zx300/enabled || return 97
                test ! -e running || return 97
                echo '/emmc@android ./device/system ext4 rw,noatime' > ./device/proc/mounts;;
    remount,ro) echo '/emmc@android ./device/system ext4 ro,noatime' > ./device/proc/mounts;;
    *) return 95;;
   esac;;
  mv)
   if test -e fail-pan && test "$2" = ./device/system/vendor/rockbox-zx300/network/client-audio; then
    command mv fail-pan fault-exercised
    return 84
   fi
   if test -e fail-write && test "$2" = ./device/system/vendor/rockbox-zx300/launcher; then
    command mv fail-write fault-exercised
    return 84
   fi
   command mv "$@";;
  cp|chmod|sha256sum|awk|cat|cut|mkdir|printf) command "$op" "$@";;
  *) echo "Unexpected applet $op" >&2; return 99;;
 esac
}
"""


@unittest.skipUnless(SHELL and Path(SHELL).exists(), "requires bash")
class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.device = self.root / "device"
        self.tx = self.device / eng.BASE / ("source-" + IDENT)
        self.stage = self.device / "tmp" / ("zx-source-" + IDENT)
        self.private = self.device / "data" / ("zx300-remix-source-" + IDENT)
        self.enabled = self.device / "data/rockbox-zx300/enabled"
        self.saved = self.private / "enabled.saved"
        self.mounts = self.device / "proc/mounts"
        for filename, data in (
            ("contents/.zx300-native-update.lock", b""),
            ("data/zx300-remix-first.lock", b""),
            ("tmp/zx300-launcher.lock", b""),
            ("proc/asound/card0/pcm0p/sub0/status", b"closed\n"),
            ("sys/class/android_usb/android0/f_mass_storage/lun/file", b""),
            ("proc/mounts", b"/emmc@android ./device/system ext4 ro,noatime\n"),
            (self.private / "pending", b"pending"),
            (self.enabled, b"marker"),
        ):
            path = self.device / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.rows = ROWS
        for name in (r["path"] for r in PAN_ROWS):
            for path, data in ((self.device / name, b"before"), (self.stage / "new" / name, b"after")):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)

    def launch(self):
        proc = self.device / "proc/4242"
        proc.mkdir(exist_ok=True)
        (proc / "exe").write_bytes((self.device / eng.PATHS[3]).read_bytes())
        (proc / "stat").write_bytes(b"4242 (launcher) S " + b"0 "*18 + b"1234\n")
        (self.root / "exe-path").write_bytes(("./device/" + eng.PATHS[3] + "\n").encode())
        (self.device / "tmp/zx300-launcher.pid").write_bytes(b"4242\n")
        (self.root / "running").write_bytes(b"4242\n")

    def execute(self, rollback=False, guards="test -f locks", interrupt=False):
        code = eng.generate(IDENT, self.rows, guards, SHA(b"pending"), rollback).decode()
        # Redirect all device paths, including the engine's absolute ROOT
        # expansion. Only the fixture overrides BusyBox and places fault stops.
        code = code.replace("B=/system/xbin/busybox", "B=bb")
        code = re.sub(r"(?<![\w.$/-])/(system|contents|tmp|sys|proc|data)\b", r"./device/\1", code)
        code = code.replace("ROOT=\n", "ROOT=./device\n")
        if interrupt:
            trigger = ' "$ROOT/' + eng.PATHS[1] + '"\n$B sync\n'
            self.assertIn(trigger, code)
            head, tail = code.rsplit(trigger, 1)
            code = head + trigger + "exit 85\n" + tail
            code = code.replace("trap cleanup EXIT", "trap - EXIT")
        code = BB + code.replace("$B sh -s <<'ZX_ENGINE_EOF'\n",
                                  "bash -s <<'ZX_ENGINE_EOF'\n" + BB)
        result = subprocess.run([SHELL, "-s"], cwd=self.root, input=code,
                                text=True, capture_output=True, timeout=90)
        self.assertNotIn("Unexpected applet", result.stderr)
        return result

    def assert_safe(self, expected):
        self.assertIn(" ext4 ro,", self.mounts.read_text())
        self.assertFalse(self.saved.exists())
        self.assertEqual(self.enabled.read_bytes(), b"marker")
        for row in self.rows:
            self.assertEqual((self.device / row["path"]).read_bytes(), expected)

    def test_pan_quiescence_and_partial_write_rollback(self):
        self.rows = PAN_ROWS
        (self.root / "pan-layout").touch()
        self.launch()
        for name in ("running-client", "running-client-audio", "device/tmp/zx300-pan-r22/lock"):
            blocker = self.root / name
            blocker.parent.mkdir(exist_ok=True)
            blocker.touch()
            self.assertNotEqual(self.execute().returncode, 0)
            self.assertFalse((self.root / "signals").exists())
            self.assertFalse(self.tx.exists())
            self.assert_safe(b"before")
            blocker.unlink()
        (self.root / "fail-pan").touch()
        p = self.execute()
        self.assertNotEqual(p.returncode, 0)
        self.assertTrue((self.root / "fault-exercised").exists(), p.stderr)
        self.assertEqual((self.tx / "state").read_text().strip(), "rolled-back")
        self.assert_safe(b"before")

    def test_pan_commit_and_rollback(self):
        self.rows = PAN_ROWS
        (self.root / "pan-layout").touch()
        p = self.execute()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assert_safe(b"after")
        for i in range(8):
            self.assertEqual((self.tx / "backup" / str(i)).read_bytes(), b"before")
        p = self.execute(rollback=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assert_safe(b"before")

    def test_commit_and_rollback_without_stage(self):
        self.launch()
        p = self.execute()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("SOURCE_COMMITTED", p.stdout)
        self.assertEqual((self.tx / "state").read_bytes(), b"committed\n")
        self.assertEqual((self.root / "locks").read_text().splitlines(), ["7", "6", "4", "9"])
        self.assertEqual((self.root / "signals").read_text().splitlines(), ["-15 4242"])
        self.assert_safe(b"after")
        self.assertNotEqual(self.execute().returncode, 0)
        self.stage.rename(self.stage.with_name("discarded-stage"))
        (self.device / "proc/exited").rename(self.device / "proc/initial")
        self.launch()
        p = self.execute(rollback=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("SOURCE_ROLLED_BACK", p.stdout)
        self.assertEqual((self.tx / "state").read_bytes(), b"rolled-back\n")
        self.assert_safe(b"before")
        self.launch()
        self.assertEqual(self.execute(rollback=True).returncode, 0)
        self.assertEqual((self.root / "signals").read_text().splitlines(), ["-15 4242"] * 2)

    def test_launcher_identity_and_stop_fail_closed(self):
        for path, data in (
            ("running", b"4242 309\n"),
            ("device/tmp/zx300-launcher.pid", b"1\n"),
            ("device/proc/4242/exe", b"unexpected"),
            ("device/proc/self/fd/4", b"held"),
            ("exe-path", b"/foreign/launcher\n"),
            ("swapped", b"4242 (launcher) S " + b"0 "*18 + b"1235\n"),
        ):
            with self.subTest(path=path):
                self.launch()
                f = self.root / path
                f.parent.mkdir(exist_ok=True, parents=True)
                f.write_bytes(data)
                self.assertNotEqual(self.execute().returncode, 0)
                self.assertFalse((self.root / "signals").exists())
                f.unlink()
        self.launch()
        (self.device / "tmp/zx300-launcher.pid").unlink()
        self.assertNotEqual(self.execute().returncode, 0)
        self.assertFalse((self.root / "signals").exists())
        for fault in ("refuse", "linger"):
            self.launch()
            (self.root / fault).touch()
            self.assertNotEqual(self.execute().returncode, 0)
            (self.root / fault).unlink()
        self.assertEqual((self.root / "signals").read_text().splitlines(), ["-15 4242"] * 2)
        self.assertFalse(self.tx.exists())
        self.assert_safe(b"before")

    def test_reject_before_writes(self):
        self.assertNotEqual(self.execute(guards="false\ntrue").returncode, 0)
        for name in ("locked-7", "locked-6", "device/tmp/zx300-ui"):
            blocker = self.root / name
            blocker.touch()
            self.assertNotEqual(self.execute().returncode, 0)
            blocker.unlink()
        for path in [self.stage / "new" / eng.PATHS[2], self.private / "pending", self.device / eng.PATHS[1]]:
            data = path.read_bytes()
            path.write_bytes(b"foreign")
            self.assertNotEqual(self.execute().returncode, 0)
            path.write_bytes(data)
        self.assertFalse(self.tx.exists())
        self.assert_safe(b"before")

    def test_write_error_auto_rollback(self):
        (self.root / "fail-write").touch()
        self.assertNotEqual(self.execute().returncode, 0)
        self.assertTrue((self.root / "fault-exercised").exists())
        self.assertEqual((self.tx / "state").read_text().strip(), "rolled-back")
        self.assert_safe(b"before")

    def test_interrupted_and_corrupt_backup(self):
        self.assertNotEqual(self.execute(interrupt=True).returncode, 0)
        self.assertEqual((self.tx / "state").read_text().strip(), "writing")
        self.assertTrue(self.saved.exists())
        self.assertFalse(self.enabled.exists())
        self.mounts.write_bytes(b"/emmc@android ./device/system ext4 ro,noatime\n")
        self.stage.rename(self.stage.with_name("discarded-stage"))
        (self.tx / "backup/5").write_bytes(b"corrupt")
        self.assertNotEqual(self.execute(rollback=True).returncode, 0)
        self.assertTrue(self.saved.exists())
        self.assertFalse(self.enabled.exists())
        self.assertEqual((self.device / eng.PATHS[0]).read_bytes(), b"after")
        self.assertEqual((self.device / eng.PATHS[2]).read_bytes(), b"before")
        (self.tx / "backup/5").write_bytes(b"before")
        result = self.execute(rollback=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_safe(b"before")
