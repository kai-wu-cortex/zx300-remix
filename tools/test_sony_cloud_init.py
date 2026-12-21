#!/usr/bin/env python3
"""Replay the generated UI bundle in an offscreen Qt scene, without a device.

Run with Python 3 and qmltestrunner or PySide6. Node, when available, also
exercises failure injection and a changed bundle. No network is used.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tools/build_sony_cloud_script.py"
FIXTURE = ROOT / "tests/sony_cloud_init.qml"
STUB = ROOT / "tests/sony_cloud_init.cjs"


def build(path, *options):
    subprocess.run([sys.executable, "-X", "utf8", "-B", BUILDER, "--output", path, *options],
                   check=True, timeout=30)
    return path.read_bytes()


def check_build(folder, bundle):
    body = folder / "body.js"
    data = build(body)
    if build(folder / "repeat.js") != data:
        raise RuntimeError("Building the same UI twice produced different results")
    if bundle and bundle.read_bytes() != data:
        raise RuntimeError("The supplied bundle does not match this checkout")
    match = re.search(rb'var fingerprint="([a-f0-9]{64})";', data)
    if not match or data.count(match[1]) != 1:
        raise RuntimeError("Missing or ambiguous shell fingerprint")
    template = data.replace(match[1], b"__ZX300_SHELL_SHA256__")
    if hashlib.sha256(template).hexdigest() != match[1].decode():
        raise RuntimeError("Incorrect shell fingerprint")
    return body


def qt_trials(folder, body):
    runner = shutil.which("qmltestrunner")
    if runner:
        command = [runner]
    else:
        command = [sys.executable, "-c",
                   "import sys; from PySide6.QtGui import QGuiApplication; "
                   "from PySide6.QtQuickTest import QUICK_TEST_MAIN; "
                   "app=QGuiApplication([]); sys.exit(QUICK_TEST_MAIN('cloud',sys.argv))"]
    fixture = folder / "tst_cloud_init.qml"
    scene = FIXTURE.read_text(encoding="utf-8")
    fixture.write_text(scene.replace("/* dispatch */", body.read_text(encoding="utf-8")),
                       encoding="utf-8")
    report = folder / "qt.txt"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
               QML_DISABLE_DISK_CACHE="1")
    result = subprocess.run([*command, "-input", fixture, "-o", f"{report},txt"],
                            env=env, timeout=45)
    text = report.read_text(encoding="utf-8") if report.exists() else ""
    entries = re.findall(r"INIT_CASE ([a-z-]+) (\d+)", text)
    if result.returncode or len(entries) != 10 or not re.search(r"PASS.*::test_repeat\(\)", text):
        raise RuntimeError("Qt shell replay incomplete\n" + text[-2400:])
    version = re.search(r"QtTest library ([0-9.]+)", text)
    return {"version": version[1] if version else "unknown",
            "runs": [{"label": label, "created": int(count), "status": "PASS"}
                     for label, count in entries]}


def node_trials(folder, body, required):
    node = shutil.which("node")
    if not node:
        if required:
            raise RuntimeError("Node requested but unavailable")
        print("SKIP Node fault injection (node not found)")
        return []
    raw = body.read_bytes()
    if any(s in raw for s in (b"ZX300SonyWiliEntry.qml", b"wiliUrl", b"shellWithWili")):
        raise RuntimeError("Removed app is still reachable")
    changed = folder / "changed.js"
    # Exercise fingerprint replacement with an otherwise identical shell.
    changed.write_bytes(re.sub(rb'var fingerprint="[a-f0-9]{64}"',
                               b'var fingerprint="' + b'0' * 64 + b'"', raw, count=1))
    return json.loads(subprocess.check_output([node, STUB, body, changed], timeout=30))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, help="Require exact equality with this generated file")
    parser.add_argument("--report", type=Path, help="Write a JSON report on success")
    parser.add_argument("--require-node", action="store_true", help="Fail if Node tests cannot run")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        body = check_build(folder, args.bundle)
        stub = node_trials(folder, body, args.require_node)
        qt = qt_trials(folder, body)
        digest = hashlib.sha256(body.read_bytes()).hexdigest()
        print(f"PASS {len(stub)} Node, {len(qt['runs'])} Qt {qt['version']}, SHA-256 {digest}")
        if args.report:
            result = {"body_sha256": digest, "body_bytes": body.stat().st_size,
                      "reproducible": True, "bundle_checked": args.bundle is not None,
                      "status": "PASS", "stub": stub, "qt": qt,
                      "inputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in (BUILDER, Path(__file__), STUB, FIXTURE)}}
            args.report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
