"""Exercise the offline builder with synthetic files and the actual path policy."""
import hashlib
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import public_payload as pp
import portable_release_payload as portable


class ReviewedUI(unittest.TestCase):
    def test_bundle_rebuilds_from_reviewed_qml_and_rejects_drift(self):
        self.assertEqual(hashlib.sha256(portable.reviewed_ui()).hexdigest(),portable.UI_SHA)
        with mock.patch.object(portable, 'UI_SHA', '0'*64):
            with self.assertRaisesRegex(ValueError, 'Unexpected cloud UI bundle'):
                portable.reviewed_ui()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path, entries):
    with zipfile.ZipFile(path, "x") as archive:
        for name, (mode, data) in entries.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | mode) << 16
            archive.writestr(info, data)


class PublicPayload(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.base, self.patch, self.out = root / "base.zip", root / "overlay.zip", root / "result"
        directories = set(pp.layout.REQUIRED) - {pp.POWER}
        runtime = {"packages": {}, "files": {n: {"sha256": sha(b"runtime")}
                                             for n in pp.archive.RUNTIME_REQUIRED}}
        lock = root / "runtime.json"
        lock.write_text(json.dumps(runtime), encoding="utf-8")
        data = {n: b"base" for n in directories}
        data.update({n: b"runtime" for n in runtime["files"]})
        files = {n: pp.metadata(b, 0o755) for n, b in data.items()}
        old = pp.manifest(files, runtime, pp.BASE_CORE)
        old["version"] = "0.4.0"
        old["ignored-local-metadata"] = "fixture"
        base = {"payload/" + n: (0o755, b) for n, b in data.items()}
        base["manifest.json"] = (0o644, json.dumps(old).encode())
        write(self.base, base)
        self.overlay = {"payload/" + n: (0o755, n.encode()) for n in pp.OVERLAY}
        write(self.patch, self.overlay)
        files.update({n: pp.metadata(n.encode(), 0o755) for n in pp.OVERLAY})
        files[pp.DESCRIPTION] = pp.metadata(pp.release_description(), 0o644)
        files[pp.CHECKS] = pp.metadata(pp.checksums(files), 0o644)
        # Only the input fingerprints, runtime fixture and reference inventory
        # differ from production. Do not patch inspect, allowed or REQUIRED.
        pins = mock.patch.multiple(pp, BASE_SHA=sha(self.base.read_bytes()),
                                   OVERLAY_SHA=sha(self.patch.read_bytes()),
                                   RUNTIME_LOCK=lock, INVENTORY_SHA=sha(pp.canonical(files)))
        pins.start()
        self.addCleanup(pins.stop)

    def test_repeatable_complete_inventory_and_fresh_core(self):
        with self.assertRaisesRegex(ValueError, "Missing/extra"):
            pp.archive.inspect(self.base)
        report = pp.build(self.base, self.patch, self.out)
        self.assertFalse(report["flashable"])
        second = self.out.parent / "second"
        self.assertEqual(pp.build(self.base, self.patch, second), report)
        for name in ("full.zip", "core.zip", "report.json"):
            self.assertEqual((self.out / name).read_bytes(), (second / name).read_bytes())
        full = pp.archive.inspect(self.out / "full.zip")
        core = pp.archive.inspect(self.out / "core.zip", False)
        self.assertEqual(full["source_core_sha256"], sha((self.out / "core.zip").read_bytes()))
        self.assertNotEqual(full["source_core_sha256"], pp.BASE_CORE)
        self.assertEqual(set(full["files"]) - set(core["files"]), set(full["runtime"]["files"]))
        self.assertNotIn("ignored-local-metadata", full)
        self.assertIn(pp.POWER, full["files"])
        with zipfile.ZipFile(self.out / "full.zip") as source:
            description = json.loads(source.read("payload/" + pp.DESCRIPTION))
            self.assertEqual(description, {"version": pp.VERSION, "schema": 2,
                                           "source_commit": pp.SOURCE, "kind": "application-release"})
            rows = source.read("payload/" + pp.CHECKS).decode().splitlines()
            names = sorted(set(full["files"]) - {pp.CHECKS})
            self.assertEqual(rows, [sha(source.read("payload/" + n)) + "  /" + n for n in names])

    def test_reject_changed_inputs_without_partial_result(self):
        for path in (self.base, self.patch):
            data = path.read_bytes()
            path.write_bytes(data + b"x")
            with self.assertRaisesRegex(ValueError, "input ZIP digest"):
                pp.build(self.base, self.patch, self.out)
            self.assertFalse(self.out.exists())
            path.write_bytes(data)

    def test_overlay_rejects_unowned_or_missing_members(self):
        for path in ("../bad", "payload/" + pp.DESCRIPTION, "payload/" + pp.CHECKS,
                     "payload/" + pp.BASE + "network/preferences", None):
            entries = self.overlay.copy()
            if path is None:
                del entries["payload/" + pp.POWER]
            else:
                entries[path] = (0o644, b"unknown")
            self.patch.unlink()
            write(self.patch, entries)
            with mock.patch.object(pp, "OVERLAY_SHA", sha(self.patch.read_bytes())):
                with self.assertRaisesRegex(ValueError, "overlay members"):
                    pp.build(self.base, self.patch, self.out)
            self.assertFalse(self.out.exists())

    def test_incorrect_mode_or_new_content_fails_inner_inventory(self):
        for modified in ((0o600, pp.POWER.encode()), (0o644, pp.POWER.encode()), (0o755, b"x")):
            entries = self.overlay.copy()
            entries["payload/" + pp.POWER] = modified
            self.patch.unlink()
            write(self.patch, entries)
            with mock.patch.object(pp, "OVERLAY_SHA", sha(self.patch.read_bytes())):
                with self.assertRaises(ValueError):
                    pp.build(self.base, self.patch, self.out)
            self.assertFalse(self.out.exists())

    def test_runtime_drift_refused(self):
        pp.RUNTIME_LOCK.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "runtime"):
            pp.build(self.base, self.patch, self.out)

    def test_no_overwrite_and_tamper_detection(self):
        pp.build(self.base, self.patch, self.out)
        with self.assertRaises(FileExistsError):
            pp.build(self.base, self.patch, self.out)
        with zipfile.ZipFile(self.out / "core.zip", "a") as z:
            z.comment = b"extra metadata"
        with self.assertRaises(ValueError):
            pp.verify(self.out)

    def test_forged_manifest_rejected_even_when_inspect_accepts(self):
        pp.build(self.base, self.patch, self.out)
        path = self.out / "full.zip"
        with zipfile.ZipFile(path) as src:
            entries = {f.filename: (stat.S_IMODE(f.external_attr >> 16), src.read(f))
                       for f in src.infolist()}
        doc = json.loads(entries["manifest.json"][1])
        doc["unexpected"] = "fixture"
        entries["manifest.json"] = (0o644, pp.canonical(doc) + b"\n")
        path.unlink()
        write(path, entries)
        pp.archive.inspect(path)
        with self.assertRaisesRegex(ValueError, "metadata"):
            pp.verify(self.out)

    def test_unlisted_trailing_bytes_rejected(self):
        pp.build(self.base, self.patch, self.out)
        path = self.out / "full.zip"
        with path.open("ab") as fp:
            fp.write(b"unlisted data")
        pp.archive.inspect(path)
        with self.assertRaisesRegex(ValueError, "Unaccounted"):
            pp.verify(self.out)


if __name__ == "__main__":
    unittest.main()
