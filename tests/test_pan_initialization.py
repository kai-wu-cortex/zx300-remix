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
                                ("/tmp/zx300-wiliwili/active", "./run/wili-active"),
                                ("/tmp/zx300-launch-session", "./run/pod-active"),
                                ("/tmp/zx300-sony-dispatch.lock", "./run/sony-active"),
                                ("/data/rockbox-zx300/network", "./prefs"),
                                ("/contents/.astrapod-zx300/cloud", "./cloud")]:
            ctl = ctl.replace(original, local)
        scripts = {
            "control": ctl,
            "bb": """#!/bin/sh
case "$1" in
  flock)
    test "$MODE" != busy || exit 1
    if command -v flock >/dev/null; then exec "$@"; fi
    test "$2" = -n && test -n "$3";; # Git Bash has no flock
  sleep)
    if test -f run/session-11-22/stop; then
      if test "$MODE" = stuck; then exit 0; fi
      if test "$MODE" = changed; then echo 00:11:22:33:44:BB > prefs/phone; fi
      echo disconnected > run/status
      rm -f run/active
      rmdir run/lock
    else
      exec "$@"
    fi;;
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

    def test_controller_keeps_android_properties_for_radio_and_drops_only_lock(self):
        # Old Android exposes getprop via an inherited FD, including fd 8 on
        # Sony 2.02. Assert that the service can actually read it after exec.
        for propfd in (8, 9):
            with self.subTest(propfd=propfd), self.mock_controller() as (work, _):
                self.saved_network(work)
                (work/"property").write_bytes(b"chip-ready\n")
                (work/"bin/service.sh").write_bytes(b"""#!/bin/sh
case "$ANDROID_PROPERTY_WORKSPACE" in
  8,*) read -r ready <&8 || exit 12;;
  9,*) read -r ready <&9 || exit 12;;
  *) exit 13;;
esac
test "$ready" = chip-ready || exit 14
if command -v flock >/dev/null; then
    # A long-lived service must not prevent the next control request.
    for fd in 7 9; do
        if test -e "/proc/$$/fd/$fd" && test "/proc/$$/fd/$fd" -ef run/phone-control.lock; then exit 15; fi
    done
fi
echo "$1" >>run/accepted
test "$1" != connect || echo mock >run/active
""")
                for verb in ("scan", "connect", "restore"):
                    active = work/"run/active"
                    active.unlink(missing_ok=True)
                    script = f'exec {propfd}<property; export ANDROID_PROPERTY_WORKSPACE={propfd},32768; exec sh control {verb}'
                    result = subprocess.run([SHELL, "-c", script], cwd=work, timeout=15,
                                            env=dict(os.environ, MODE="ok"), capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, (verb, result.stderr))
                self.assertEqual((work/"run/accepted").read_text().splitlines(), ["scan","connect","connect"])

    def test_missing_chip_property_fails_before_driver_or_rf_switch(self):
        with self.mock_controller() as (work, _):
            self.saved_network(work)
            reader = work/"bin/getprop"
            reader.write_bytes(b"#!/bin/sh\nexit 1\n")
            reader.chmod(0o700)
            for verb in ("scan", "connect"):
                script = 'export PATH=./bin:$PATH ANDROID_PROPERTY_WORKSPACE=8,32768; exec sh control '+verb
                result = subprocess.run([SHELL, "-c", script], cwd=work, timeout=10,
                                        env=dict(os.environ, MODE="occupied"), capture_output=True, text=True)
                self.assertEqual(result.returncode, 5)
                self.assertIn("radio_properties_unavailable", result.stderr)
                self.assertFalse((work/"run/radio-switched").exists())
                self.assertFalse((work/"run/active").exists())

    def active_phone(self, work, mode="connect"):
        self.saved_network(work)
        (work/"prefs/phone-info").write_bytes(b"00:11:22:33:44:aa\nTest Phone\n")
        (work/"run/lock").mkdir()
        (work/"run/active").write_bytes(b"./run/session-11-22\n")
        (work/"run/session-11-22").mkdir()
        (work/"run/session-11-22/mode").write_bytes(mode.encode()+b"\n")

    def test_forget_stops_only_the_selected_phone_and_preserves_bonds(self):
        with self.mock_controller() as (work, call):
            self.active_phone(work)
            prefs = work/"prefs"
            for name in ("headphone", "headphone-info", "pan-audio", "balanced-audio"):
                (prefs/name).write_bytes(b"kept")
            result = call("forget-phone", "00:11:22:33:44:aa")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertTrue((work/"run/session-11-22/stop").exists())
            self.assertFalse((work/"run/lock").exists())
            for name in ("phone", "phone-info", "autoconnect"):
                self.assertFalse((prefs/name).exists())
            self.assertEqual((prefs/"keys.tlv").read_bytes(), b"fixture")
            for name in ("headphone", "headphone-info", "pan-audio", "balanced-audio"):
                self.assertEqual((prefs/name).read_bytes(), b"kept")
            self.assertEqual(call("restore").returncode, 0)
            self.assertNotEqual(call("connect").returncode, 0)
            self.assertFalse((prefs/"autoconnect").exists())
            self.assertFalse((work/"run/active").exists())

    def test_forget_disconnected_phone_without_turning_on_rf(self):
        with self.mock_controller() as (work, call):
            self.saved_network(work)
            (work/"prefs/sony-audio").touch()
            (work/"prefs/autoconnect").unlink()
            result = call("forget-phone", "00:11:22:33:44:AA", mode="occupied")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((work/"prefs/sony-audio").exists())
            self.assertFalse((work/"run/radio-switched").exists())
            self.assertFalse((work/"prefs/phone").exists())
            self.assertTrue((work/"prefs/keys.tlv").exists())

    def test_forget_rejects_wrong_peer_or_unsafe_state_before_stop(self):
        for case, error in (("different", "phone_changed"), ("invalid", "phone_changed"),
                            ("missing", "phone_changed"), ("scan", "phone_busy"), ("busy", "phone_busy"),
                            ("traversal", "phone_forget_failed"), ("directory", "phone_forget_failed"),
                            ("orphan", "phone_busy"),
                            ("wili-active", "phone_busy"), ("pod-active", "phone_busy"), ("sony-active", "phone_busy")):
            with self.subTest(case=case), self.mock_controller() as (work, call):
                self.active_phone(work, "scan" if case=="scan" else "connect")
                if case.endswith("-active"):
                    (work/"run"/case).touch()
                if case == "orphan":
                    (work/"run/active").unlink()
                    (work/"run/lock").rmdir()
                    (work/"run/status").write_bytes(b"connected\n")
                if case == "traversal":
                    (work/"run/active").write_bytes(b"./run/session-11-22/../../prefs\n")
                    (work/"prefs/mode").write_bytes(b"connect\n")
                if case == "directory":
                    (work/"prefs/phone-info").unlink()
                    (work/"prefs/phone-info").mkdir()
                addr = {"different": "00:11:22:33:44:BB", "invalid": "00:11:22:33:44:AA\n x", "missing": ""}
                result = call("forget-phone", addr.get(case, "00:11:22:33:44:AA"), mode=case)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stderr.strip(), error)
                self.assertFalse((work/"run/session-11-22/stop").exists())
                self.assertFalse((work/"prefs/stop").exists())
                self.assertEqual((work/"prefs/phone").read_bytes(), b"00:11:22:33:44:AA\n")
                self.assertTrue((work/"prefs/autoconnect").exists())

    def test_forget_does_not_follow_links(self):
        with self.mock_controller() as (work, call):
            self.active_phone(work)
            target = work/"prefs/keys.tlv"
            # Windows may withhold symlink privileges. A non-file there must
            # also be rejected, and Linux CI always exercises the symlink.
            stop = work/"run/session-11-22/stop"
            try:
                stop.symlink_to(target)
            except OSError:
                if os.name != "nt":
                    raise
                stop.mkdir()
            previous = target.stat().st_mtime_ns
            result = call("forget-phone", "00:11:22:33:44:AA")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(target.stat().st_mtime_ns, previous)
            self.assertTrue((work/"prefs/phone").exists())

    def test_forget_rechecks_phone_after_service_stop(self):
        for case, error in (("stuck", "phone_stop_failed"), ("changed", "phone_changed")):
            with self.subTest(case=case), self.mock_controller() as (work, call):
                self.active_phone(work)
                result = call("forget-phone", "00:11:22:33:44:AA", mode=case)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stderr.strip(), error)
                addr = b"00:11:22:33:44:AA\n" if case=="stuck" else b"00:11:22:33:44:BB\n"
                self.assertEqual((work/"prefs/phone").read_bytes(), addr)
                self.assertTrue((work/"prefs/phone-info").exists())
                self.assertTrue((work/"prefs/autoconnect").exists())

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
