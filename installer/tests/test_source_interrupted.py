"""Pending-only attempts must remain visible to the next upgrade and its successors."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import source_upgrade as up


SHELL = "C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else shutil.which("bash")
BASE = b"/data/zx300-remix-first\ndirectory\n"
PENDING = dict(id="12abcdef34567890", pending=up.sha(b"pending"))


def history(raw, entry):
    """Reproduce the sorted lines emitted by HISTORY_NATIVE on a fake device."""
    path = "/data/zx300-remix-source-" + entry["id"]
    lines = [path, "directory"]
    for name in ("pending", "result"):
        if name in entry:
            lines.append(entry[name] + "  " + path + "/" + name)
    return b"".join(sorted(raw.splitlines(keepends=True) + [(s + "\n").encode() for s in lines]))


def verified(raw, digit, **fields):
    entry = dict(id=digit * 16, pending=digit * 64, result=up.sha(digit.encode()), **fields)
    raw = history(raw, entry)
    entry["history"] = up.sha(raw)
    return raw, entry


class History(unittest.TestCase):
    def setUp(self):
        self.base = up.sha(BASE)
        self.old, self.first = verified(BASE, "1")
        self.raw = history(self.old, PENDING)

    def test_legacy_history_does_not_admit_unlinked_pending(self):
        self.assertEqual(up.source_history(self.old, self.base, [self.first], None), up.sha(self.old))
        with self.assertRaises(ValueError):
            up.source_history(self.raw, self.base, [self.first], None)

    def test_exact_interruption_returns_full_digest(self):
        self.assertEqual(up.source_history(self.raw, self.base, [self.first], None, PENDING),
                         up.sha(self.raw))

    def test_other_changes_are_not_explained_by_an_interruption(self):
        for case, raw in {
            "missing": self.old,
            "pending-hash": history(self.old, dict(PENDING, pending="0" * 64)),
            "forged-result": history(self.old, dict(PENDING, result="3" * 64)),
            "duplicated": history(self.raw, PENDING),
            "unknown": history(self.raw, dict(PENDING, id="a" * 16)),
            "base": self.raw.replace(b"-first\n", b"-other\n"),
            "prior-result": self.raw.replace(self.first["result"].encode(), b"f" * 64),
        }.items():
            with self.subTest(case=case), self.assertRaises(ValueError):
                up.source_history(raw, self.base, [self.first], None, PENDING)

    def test_successors_reconcile_each_interruption_at_its_own_boundary(self):
        second_raw, second = verified(self.raw, "2", interrupted=PENDING)
        third_raw, third = verified(second_raw, "3")
        chain = [self.first, second, third]
        self.assertEqual(up.source_history(third_raw, self.base, chain, None), up.sha(third_raw))
        newer = dict(id="b" * 16, pending="4" * 64)
        current = history(third_raw, newer)
        self.assertEqual(up.source_history(current, self.base, chain, None, newer), up.sha(current))
        bare = dict(second)
        del bare["interrupted"]
        for case, wrong in {
            "missing": [self.first, bare, third],
            "misplaced": [self.first, bare, dict(third, interrupted=PENDING)],
            "history": [self.first, dict(second, history="f" * 64), third],
        }.items():
            with self.subTest(case=case), self.assertRaises(ValueError):
                up.source_history(third_raw, self.base, wrong, None)

    def test_retained_rollback_and_interruption_are_distinct(self):
        retained = dict(id="9" * 16, pending="c" * 64)
        raw, first = verified(history(BASE, retained), "1")
        current = history(raw, PENDING)
        self.assertEqual(up.source_history(current, self.base, [first], retained, PENDING),
                         up.sha(current))
        with self.assertRaises(ValueError):
            up.source_history(current, self.base, [first], PENDING, retained)


class Guard(unittest.TestCase):
    def test_uses_only_verified_tokens(self):
        text = up.interrupted_guard(PENDING)
        self.assertEqual(up.interrupted_guard(dict(PENDING, folder="ignore;echo unexpected")), text)
        self.assertLessEqual(len(text.encode("ascii")), 3600)
        stage, state, tx = up.paths(PENDING["id"])
        for value in (state + "/pending", tx, stage, PENDING["pending"]):
            self.assertIn(value, text)
        for path in (stage, state, state + "/pending", tx):
            self.assertIn("test ! -L " + path, text)
        for field in ("id", "pending"):
            for value in ("", "A" * len(PENDING[field]), PENDING[field] + "\n", "a; echo test", None):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    up.interrupted_guard(dict(PENDING, **{field: value}))

    @unittest.skipUnless(SHELL and Path(SHELL).exists(), "requires bash")
    def test_guard_runs_against_isolated_files(self):
        # Only stat ownership/mode is simulated. Directory contents and hashes are real.
        script = """set -eu
B=bb
bb() {
    case "$1" in
        stat)
            test "$2" = -c && test "$3" = %a:%u:%h || exit 99
            if test -d "$4"; then echo 700:0:2; else echo 600:0:1; fi ;;
        find|sha256sum|cut) command "$@" ;;
        *) exit 99 ;;
    esac
}
""" + up.interrupted_guard(PENDING)
        for root in ("/system/", "/data/", "/tmp/"):
            script = script.replace(root, "./device" + root)
        stage, state, tx = up.paths(PENDING["id"])
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / ("device" + state)
            folder.mkdir(parents=True)
            pending = folder / "pending"
            pending.write_bytes(b"pending")

            def check(allowed):
                run = subprocess.run([SHELL, "--noprofile", "--norc", "-s"], cwd=temp,
                                     input=script.encode("ascii"), capture_output=True, timeout=10)
                self.assertEqual(run.returncode == 0, allowed, run.stderr)

            check(True)
            pending.write_bytes(b"modified")
            check(False)
            pending.write_bytes(b"pending")
            for name in ("enabled.saved", "result", ".hidden"):
                with self.subTest(name=name):
                    extra = folder / name
                    extra.touch()
                    check(False)
                    extra.unlink()
            for path in (stage, tx):
                with self.subTest(path=path):
                    directory = Path(temp) / ("device" + path)
                    directory.mkdir(parents=True)
                    check(False)
                    directory.rmdir()


if __name__ == "__main__":
    unittest.main()
