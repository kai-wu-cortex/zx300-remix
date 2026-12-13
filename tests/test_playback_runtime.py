"""Build and run the production playback policy against injected clocks and I/O."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "tools/native-cloud"


class PlaybackRuntime(unittest.TestCase):
    def run_native(self, name, *, cjson=False):
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / (name + (".exe" if os.name == "nt" else ""))
            cmd = shlex.split(os.environ.get("CC", "cc"))
            cmd += ["-std=c11", "-D_DEFAULT_SOURCE", "-O1", "-UNDEBUG", "-Wall", "-Wextra",
                    "-Werror", str(SRC / ("test_" + name + ".c"))]
            if cjson:
                deps = Path(os.environ.get("CJSON_DIR", ROOT / "build/audio-test-deps"))
                cmd += ["-I" + str(deps), str(deps / "cJSON.c"), "-lm"]
            if os.environ.get("ZX_TEST_SANITIZE") == "1":
                cmd += ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
            subprocess.run(cmd + ["-o", str(exe)], check=True, timeout=120)
            subprocess.run([str(exe)], check=True, timeout=90)

    def test_account_restore(self):
        self.run_native("account_session")

    def test_session(self):
        self.run_native("playback_session")

    def test_engine(self):
        self.run_native("playback_engine", cjson=True)

    def test_wired_pcm(self):
        self.run_native("wired_pcm")

    def test_analyzer_transport(self):
        self.run_native("analyzer_service", cjson=True)

    def test_output(self):
        self.run_native("output_policy")


if __name__ == "__main__":
    unittest.main()
