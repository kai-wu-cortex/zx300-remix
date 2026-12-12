"""Exercise PAN admission and HTTPS initialization separately, without USB."""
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

    def test_full_controller_with_mock_radio(self):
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
  fuser) exit 1;;
  ln) cp "$3" "$4";;  # Git Bash lacks native symlinks on some hosts
  setsid) shift; exec "$@";;
  usleep) sleep 0.03;;
  *) exec "$@";;
esac
""",
            "bin/state": """#!/bin/sh
test "$1" = init || exit 2
if test "$MODE" = seed; then echo seed_init_failed >&2;exit 3;fi
touch run/entropy-ready
if test "$MODE" = clock; then echo clock_unavailable >&2;exit 4;fi
echo state_ready
""",
            "bin/service.sh": """#!/bin/sh
test "$1" = connect || exit 3
echo connected > run/status
echo mock > run/active
"""}
        for mode in ("clock", "seed", "ok"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as td:
                work = Path(td)
                for name in ("bin", "prefs", "run"):
                    (work/name).mkdir()
                (work/"bin/ca.pem").touch()
                (work/"prefs/phone").write_text("fixture")
                for name, text in scripts.items():
                    (work/name).write_bytes(text.encode())
                    (work/name).chmod(0o700)
                result = subprocess.run([SHELL, "control", "connect"], cwd=work, timeout=15,
                                        env=dict(os.environ, MODE=mode), capture_output=True, text=True)
                self.assertEqual(result.returncode, 3 if mode=="seed" else 0, result.stderr)
                self.assertEqual((work/"run/active").exists(), mode!="seed")
                if mode!="seed":
                    self.assertEqual((work/"run/status").read_text().strip(), "connected")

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
