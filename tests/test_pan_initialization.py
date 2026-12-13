"""Exercise PAN admission and HTTPS initialization separately, without USB."""
from contextlib import contextmanager
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PAN = ROOT / "tools/pan"
SHELL = "C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else "sh"


class PanInitialization(unittest.TestCase):
    def test_clock_policy(self):
        with tempfile.TemporaryDirectory() as path:
            work = Path(path)
            source = work / "time-test.c"
            source.write_text(r'''
#include "network_time.h"
#include <assert.h>
int main(void) {
    time_t local=1800000000, rtc=1800001000, last=1790000000;
    assert(network_clock_candidate(local,rtc,last)==local);
    assert(network_clock_candidate(0,rtc,last)==rtc);
    assert(network_clock_candidate(0,0,last)==last);
    assert(!network_clock_candidate(0,0,0));
    assert(!network_clock_ready(-1));
    assert(!network_clock_ready(1767225599));
    assert(!network_clock_ready(2145916800));
    assert(network_parse_epoch("1800000000\n")==local);
    assert(network_parse_epoch("1800000000")==local);
    assert(!network_parse_epoch("1800000000?"));
    assert(!network_parse_epoch("18000000000"));
    assert(!network_parse_epoch("6094967296"));
    assert(!network_parse_epoch("1700000000"));
    assert(!network_parse_epoch(""));
    return 0;
}
''')
            exe = work / ("time-test.exe" if os.name == "nt" else "time-test")
            cc = shlex.split(os.environ.get("CC", "cc"))
            subprocess.run(cc+["-std=c11", "-Wall", "-Werror", "-I"+str(PAN),
                                str(source), "-o", str(exe)], check=True, timeout=120)
            subprocess.run([str(exe)], check=True, timeout=15)

    @contextmanager
    def mock_controller(self):
        # Use the complete shell case dispatch. The fake service acknowledges
        # startup locally and never touches a radio or network interface.
        ctl = (PAN / "networkctl.sh").read_text()
        for original, local in [("/system/xbin/busybox", "./bb"),
                                ("/system/vendor/rockbox-zx300/network", "./bin"),
                                ("/tmp/zx300-pan-r22", "./run"),
                                ("/data/rockbox-zx300/network", "./prefs"),
                                ("/contents/.astrapod-zx300/cloud", "./cloud")]:
            ctl = ctl.replace(original, local)
        scripts = {
            "control": ctl,
            "bb": """#!/bin/sh
case "$1" in
  fuser)
    if test -e run/sony-off-request; then touch run/radio-switched; exit 1; fi
    if test "$MODE" = occupied; then echo 777; exit 0; fi
    exit 1;;
  cat) if test "$2" = /proc/777/comm; then echo mtkbt; else exec "$@"; fi;;
  ln) cp "$3" "$4";;  # Git Bash lacks native symlinks on some hosts
  setsid) shift; exec "$@";;
  usleep) sleep 0.03;;
  *) exec "$@";;
esac
""",
            "bin/state": """#!/bin/sh
test "$1" = init || exit 2
if test "$MODE" = seed; then echo seed_init_failed >&2;exit 3;fi
if test "$MODE" = cancel; then rm -f prefs/autoconnect; fi
touch run/entropy-ready
if test "$MODE" = clock; then echo clock_unavailable >&2;exit 4;fi
echo state_ready
""",
            "bin/service.sh": """#!/bin/sh
test "$1" = connect || exit 3
if test -f prefs/pan-audio; then echo ready > run/audio-status; fi
echo connected > run/status
echo mock > run/active
"""}
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            for name in ("bin", "prefs", "run"):
                (work/name).mkdir()
            (work/"bin/ca.pem").touch()
            for name, text in scripts.items():
                (work/name).write_bytes(text.encode())
                (work/name).chmod(0o700)

            def call(*args, mode="ok"):
                return subprocess.run([SHELL, "control", *args], cwd=work, timeout=15,
                                      env=dict(os.environ, MODE=mode), capture_output=True, text=True)
            yield work, call

    def test_full_controller_with_mock_radio(self):
        for mode in ("clock", "seed", "ok"):
            with self.subTest(mode=mode), self.mock_controller() as (work, call):
                (work/"prefs/phone").write_text("fixture")
                result = call("connect", mode=mode)
                self.assertEqual(result.returncode, 3 if mode=="seed" else 0, result.stderr)
                self.assertEqual((work/"run/active").exists(), mode!="seed")
                if mode!="seed":
                    self.assertEqual((work/"run/status").read_text().strip(), "connected")

    def saved_network(self, work):
        (work/"prefs/autoconnect").touch()
        (work/"prefs/phone").write_bytes(b"00:11:22:33:44:AA\n")
        (work/"prefs/keys.tlv").write_bytes(b"fixture")

    def test_passive_resume_never_switches_sony_radio(self):
        with self.mock_controller() as (work, call):
            self.saved_network(work)
            result = call("restore", mode="occupied")
            self.assertEqual(result.returncode, 5, result.stderr)
            self.assertEqual(result.stderr.strip(), "radio_reserved")
            for name in ("radio-switched", "sony-off-request", "active"):
                self.assertFalse((work/"run"/name).exists())
            # The same simulated Sony owner still accepts a manual handoff.
            result = call("connect", mode="occupied")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((work/"run/radio-switched").exists())
            self.assertFalse((work/"run/sony-off-request").exists())

    def test_passive_resume_after_reboot(self):
        with self.mock_controller() as (work, call):
            self.saved_network(work)
            (work/"prefs/pan-audio").touch()
            (work/"prefs/headphone").write_bytes(b"00:11:22:33:44:66\n")
            audio = work/"bin/client-audio"
            audio.write_bytes(b"#!/bin/sh\nexit 0\n")
            audio.chmod(0o700)
            before = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in (work/"prefs").iterdir()}
            result = call("restore", mode="clock")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((work/"run/status").read_text().strip(), "connected")
            self.assertEqual((work/"run/audio-status").read_text().strip(), "ready")
            self.assertEqual(before, {p.name: (p.stat().st_mtime_ns, p.read_bytes())
                                      for p in (work/"prefs").iterdir()})

    def test_passive_resume_admission(self):
        for case in ("manual-stop", "sony", "locked", "invalid-phone", "empty-keys",
                     "no-backend", "no-peer", "same-peer", "bad-peer", "seed", "cancel"):
            with self.subTest(case=case), self.mock_controller() as (work, call):
                self.saved_network(work)
                prefs = work/"prefs"
                if case == "manual-stop":
                    (prefs/"autoconnect").unlink()
                if case == "sony":
                    (prefs/"sony-audio").touch()
                if case == "locked":
                    (work/"run/lock").mkdir()
                if case == "invalid-phone":
                    (prefs/"phone").write_bytes(b"00:11:22:33:44:AA\ninvalid\n")
                if case == "empty-keys":
                    (prefs/"keys.tlv").write_bytes(b"")
                if case in ("no-backend", "no-peer", "same-peer", "bad-peer"):
                    (prefs/"pan-audio").touch()
                    if case != "no-backend":
                        audio = work/"bin/client-audio"
                        audio.write_bytes(b"#!/bin/sh\nexit 0\n")
                        audio.chmod(0o700)
                    if case != "no-peer":
                        peer = {"same-peer": "00:11:22:33:44:aa", "bad-peer": "invalid"}
                        (prefs/"headphone").write_bytes(peer.get(case, "00:11:22:33:44:66").encode())
                result = call("resume", "passive", mode=case)
                if case in ("manual-stop", "locked", "cancel"):
                    self.assertEqual(result.returncode, 0, result.stderr)
                else:
                    self.assertNotEqual(result.returncode, 0, result.stderr)
                self.assertFalse((work/"run/active").exists())
                self.assertEqual((prefs/"autoconnect").exists(), case not in ("manual-stop", "cancel"))
                if case in ("no-backend", "no-peer", "same-peer", "bad-peer"):
                    self.assertTrue((prefs/"pan-audio").exists())

    def test_connect_and_worker(self):
        ctl = (PAN / "networkctl.sh").read_text()
        start = ctl.index('    init_rc=0', ctl.index('\n connect|resume)'))
        admission = ctl[start:ctl.index("    trap '' HUP", start)]
        worker = (PAN / "worker.sh").read_text()
        guard = worker[worker.index('"$BASE/state" init'):worker.index('/system/xbin/busybox ln')]
        # Run the production blocks in an isolated shell. An unchanged state
        # binary might return an old diagnostic, so check the exit code too.
        with tempfile.TemporaryDirectory() as path:
            work = Path(path)
            fake = work / "state"
            fake.write_bytes(b'#!/bin/sh\nprintf "%s\\n" "$MSG" >&2\nexit "$RC"\n')
            fake.chmod(0o700)
            prefix = 'set -eu\nROOT=.\nBASE=.\nradio_prepare(){ echo radio; }\n'
            for code, message, seeded, radio in (
                    (0, "", True, True),
                    (4, "clock_unavailable", True, True),
                    (4, "clock_set_failed", True, True),
                    (4, "rtc_checkpoint_failed", True, True),
                    (4, "clock_unavailable", False, False),
                    (4, "clock_unavailable\nunexpected", True, False),
                    (3, "clock_unavailable", True, False),
                    (3, "seed_init_failed", False, False),
                    (4, "unexpected", True, False)):
                with self.subTest(message=message, code=code, seeded=seeded):
                    marker = work / "entropy-ready"
                    if seeded:
                        marker.touch()
                    elif marker.exists():
                        marker.unlink()
                    env = dict(os.environ, RC=str(code), MSG=message)
                    for block, expected in ((admission, radio), (guard+"echo worker\n", code == 0)):
                        result = subprocess.run([SHELL, "-c", prefix+block], cwd=work, env=env,
                                                capture_output=True, text=True, timeout=10)
                        self.assertEqual(result.returncode == 0, expected, result.stderr)
                        self.assertEqual(result.stdout.strip(), ("radio" if block==admission else "worker")
                                         if expected else "", result.stderr)


if __name__ == "__main__":
    unittest.main()
