"""Integration checks using the local firmware backup and Linux cross tools."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
LIBS = PROJECT / "firmware/walkman-one-revert/boot-analysis/initrd/lib"
PROBE = PROJECT / "build/probe/zx300-probe-armhf"


@unittest.skipUnless(shutil.which("arm-linux-gnueabihf-gcc") and PROBE.exists() and LIBS.exists(),
                     "requires Linux cross tools, ARM probe and local firmware libraries")
class AbiAuditTests(unittest.TestCase):
    def audit(self, binary, libraries):
        result = subprocess.run([sys.executable, str(PROJECT / "tools/audit_arm_abi.py"),
                                 str(binary), "--libdir", str(libraries)],
                                capture_output=True, text=True)
        return result.returncode, json.loads(result.stdout)

    def test_probe_matches_firmware(self):
        code, report = self.audit(PROBE, LIBS)
        self.assertEqual(code, 0, report)
        self.assertTrue(report["passed"])

    def test_missing_library_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, report = self.audit(PROBE, tmp)
        self.assertEqual(code, 1)
        self.assertTrue(report["errors"])

    def test_newer_glibc_import_rejected(self):
        # getrandom() first appeared in glibc 2.25, later than this Sony image.
        # Compile only; this test program is never executed.
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "newabi.c"
            binary = Path(tmp) / "newabi"
            source.write_text("#include <sys/random.h>\n"
                              "int main(void) { char b; return getrandom(&b, 1, 0) < 0; }\n")
            subprocess.run(["arm-linux-gnueabihf-gcc", str(source), "-o", str(binary)], check=True)
            code, report = self.audit(binary, LIBS)
        self.assertEqual(code, 1)
        self.assertTrue(any(s["symbol"].startswith("getrandom@") for s in report["unresolved_symbols"]))


if __name__ == "__main__":
    unittest.main()
