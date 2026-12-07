#!/usr/bin/env python3
"""Check an ARM ELF's dependency closure against extracted firmware libraries.

This is a static link compatibility check, not a test of drivers or behavior.
Search roots are explicit; host libraries are never used to satisfy imports.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess


def readelf(tool, option, path):
    return subprocess.check_output([tool, "-W", option, str(path)], text=True)


def symbols(tool, path):
    exports, imports = set(), []
    for line in readelf(tool, "--dyn-syms", path).splitlines():
        fields = line.split()
        if len(fields) < 8 or not fields[0].rstrip(":").isdigit():
            continue
        name = fields[7].replace("@@", "@")
        if fields[6] == "UND":
            if fields[4] != "WEAK":
                imports.append(name)
        elif fields[4] in ("GLOBAL", "WEAK") and fields[5] in ("DEFAULT", "PROTECTED"):
            exports.add(name)
    return exports, imports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--libdir", action="append", required=True, type=Path)
    parser.add_argument("--readelf", default="arm-linux-gnueabihf-readelf")
    parser.add_argument("--shared", action="store_true", help="Require a DYN shared library without PT_INTERP")
    args = parser.parse_args()
    errors, objects, loaded = [], [], set()
    queue = [args.binary]
    program_headers = readelf(args.readelf, "-l", args.binary)
    match = re.search(r"Requesting program interpreter: ([^\]]+)", program_headers)
    interpreter = match.group(1) if match else None
    if args.shared:
        header = readelf(args.readelf, "-h", args.binary)
        if interpreter is not None or not re.search(r"Type:\s+DYN\b", header):
            errors.append("expected shared DYN object without interpreter")
    elif interpreter != "/lib/ld-linux-armhf.so.3":
        errors.append("unexpected interpreter: " + str(interpreter))
    if interpreter:
        queue.extend(path for root in args.libdir
                     if (path := root / Path(interpreter).name).is_file())
        if len(queue) == 1:
            errors.append("interpreter not found in supplied library roots")
    while queue:
        path = queue.pop(0).resolve()
        if path in loaded:
            continue
        loaded.add(path)
        header = readelf(args.readelf, "-h", path)
        if not re.search(r"Machine:\s+ARM\s*$", header, re.M) or "ELF32" not in header:
            errors.append(str(path) + ": not ARM ELF32")
        if "hard-float ABI" not in header:
            errors.append(str(path) + ": hard-float flag missing")
        needed = re.findall(r"\(NEEDED\).*\[([^\]]+)\]", readelf(args.readelf, "-d", path))
        for library in needed:
            candidate = next((root / library for root in args.libdir if (root / library).is_file()), None)
            if candidate is None:
                errors.append(str(path) + ": missing " + library)
            else:
                queue.append(candidate)
        exports, imports = symbols(args.readelf, path)
        objects.append((path, needed, exports, imports))
    all_exports = set().union(*(obj[2] for obj in objects))
    unversioned_exports = {name.split("@", 1)[0] for name in all_exports}
    missing = []
    for path, _, _, imports in objects:
        for name in imports:
            if name not in (all_exports if "@" in name else unversioned_exports):
                missing.append({"object": str(path), "symbol": name})
    report = {
        "binary": str(args.binary), "interpreter": interpreter,
        "objects": [{"path": str(path), "needed": needed} for path, needed, _, _ in objects],
        "errors": errors, "unresolved_symbols": missing,
        "passed": not errors and not missing,
        "limit": "Static ELF/ABI check only; no device execution, driver or timing validation.",
    }
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
