#!/usr/bin/env python3
"""Seed the test device's kernel CSPRNG from host OS randomness over USB.

Seed bytes are never logged. Owner-only staging files are deleted in finally.
Does not claim entropy credit with RNDADDENTROPY. The worker uses urandom only
after this successful seed step.
"""
import os
import pathlib
import subprocess
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: seed_entropy.py ZX300_ADB_SERIAL")
adb = "/opt/homebrew/bin/adb"
base = [adb, "-s", sys.argv[1]]
remote = "/tmp/zx300-pan-r22/entropy-ready"
# adb shell on this old daemon allocates a terminal: binary stdin is unsafe.
# Stage an octal-escaped seed, never pass it as a command-line argument or log.
seed = os.urandom(64)
escaped = "".join("\\0%03o" % b for b in seed)
script = ("umask 077\n/system/xbin/busybox printf '%b' '" + escaped +
          "' > /dev/urandom && /system/xbin/busybox touch " + remote + "\n")
import tempfile
import uuid
with tempfile.TemporaryDirectory(prefix="zx300-entropy-") as folder:
    # Transient owner-only script: removed immediately after execution on both
    # sides. ADB's legacy terminal cannot safely stream binary seed bytes.
    local = pathlib.Path(folder) / "seed.sh"
    local.write_text(script)
    local.chmod(0o600)
    target = "/tmp/zx300-pan-r22/seed-" + uuid.uuid4().hex + ".sh"
    try:
        subprocess.run(base + ["push", str(local), target], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        result = subprocess.run(base + ["shell", "chmod 600 " + target + "; sh " + target +
            "; status=$?; /system/xbin/busybox rm -f " + target + "; echo seed_status=$status"],
            capture_output=True, text=True, timeout=15, check=True)
        if "seed_status=0" not in result.stdout:
            raise SystemExit("Device seed step failed")
    finally:
        subprocess.run(base + ["shell", "/system/xbin/busybox rm -f " + target],
                       capture_output=True, timeout=10)
print("kernel CSPRNG seeded; secret bytes not logged; no entropy credit override")
