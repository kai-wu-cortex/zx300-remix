#!/usr/bin/env python3
"""Apple Clang adapter for Rockbox's GCC dependency parser.

Xcode 26+ may prepend SDKSettings.json before the C source in -MM output.
Rockbox's addtargetdir.pl expects the source first. Remove only that SDK
metadata dependency; ordinary source/header dependencies remain intact.
"""
import subprocess
import sys

# Clang supplies compiler-rt itself; the target's Linux linker switches
# have no Mach-O equivalent in a native desktop simulator.
args = []
for arg in sys.argv[1:]:
    if arg in ("-lgcc", "-lasound", "-lrt", "-no-pie", "-funit-at-a-time", "-Wimplicit-fallthrough=0"):
        continue
    if arg.startswith("-Wl,"):
        flags = [f for f in arg[4:].split(",")
                 if f not in ("--as-needed", "--enable-new-dtags")]
        if not flags:
            continue
        arg = "-Wl," + ",".join(flags)
    args.append(arg)
if "-MM" not in args:
    raise SystemExit(subprocess.call(["/usr/bin/clang", *args]))
result = subprocess.run(["/usr/bin/clang", *args], stdout=subprocess.PIPE)
for line in result.stdout.splitlines(keepends=True):
    if line.lstrip().startswith(b"/") and b"/SDKSettings.json" in line:
        continue
    sys.stdout.buffer.write(line)
raise SystemExit(result.returncode)
