# SPDX-License-Identifier: MIT
"""Check the opt-in ARM binaries against the device runtime."""
from pathlib import Path
import re
import subprocess
import sys

for path in map(Path, sys.argv[1:]):
    info = subprocess.check_output(["readelf", "--version-info", path], text=True)
    versions = {tuple(map(int, x.split("."))) for x in re.findall(r"\bGLIBC_(\d+(?:\.\d+)+)\b", info)}
    if not versions or any(x > (2, 23) for x in versions) or "GLIBC_PRIVATE" in info:
        sys.exit(f"Incompatible or missing glibc version information in {path}")
    deps = subprocess.check_output(["readelf", "-d", path], text=True)
    if "libgcc_s.so.1" in deps:
        sys.exit(f"Unexpected dynamic libgcc dependency in {path}")
    print(path, "maximum glibc version", ".".join(map(str, max(versions))))
