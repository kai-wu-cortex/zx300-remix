"""Exercise the two inlined QML objects, without a player or audio output."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "tools/build_sony_cloud_script.py"


class CatalogControlsBundle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)

    def bundle(self, lab):
        path = self.out / ("lab.js" if lab else "sony-cloud-body.js")
        args = [sys.executable, "-X", "utf8", str(BUILD), "--output", str(path)]
        subprocess.run(args + (["--sony-catalog-lab"] if lab else []), check=True)
        return path.read_text(encoding="utf-8")

    def test_default_has_no_player_signal_dispatch(self):
        for lab in (False, True):
            source = self.bundle(lab)
            for name in ("ZX300SonyPlaybackSession", "controls.playButtonClicked()", "playerPage.released("):
                self.assertEqual(name in source, lab, name)

    def run_scene(self, fixture_name, *tests, lab=True):
        source = self.bundle(lab)
        for obj, name in (("app", "NativeCloud"), ("analyzer", "SonyAnalyzerEntry")):
            marker = "var " + obj + "=Qt.createQmlObject("
            self.assertEqual(source.count(marker), 1)
            qml, _ = json.JSONDecoder().raw_decode(source.split(marker, 1)[1])
            (self.out / (name + ".qml")).write_text(qml, encoding="utf-8")
        fixture = (ROOT / "tests" / fixture_name).read_text(encoding="utf-8")
        if not lab:
            self.assertEqual(fixture.count("property bool catalogLab:true"), 1)
            fixture = fixture.replace("property bool catalogLab:true", "property bool catalogLab:false")
        fixture = fixture.replace('import "../resources/sony-cloud" as Cloud', 'import "." as Cloud')
        fixture = fixture.replace("property var shellAnalyzer:", "shellAnalyzer:")
        if "Cloud.SonyStartSong" in fixture:
            # The standalone picker exists for the older unit tests. The
            # selected cases use only the bridge's actual bundled picker.
            shutil.copyfile(ROOT / "resources/sony-cloud/SonyStartSong.qml", self.out / "SonyStartSong.qml")
        test = self.out / "tst_lab.qml"
        test.write_text(fixture, encoding="utf-8")
        runner = shutil.which("qmltestrunner")
        if runner:
            args = [runner]
        else:
            try:
                import PySide6.QtQuickTest
            except ImportError:
                self.skipTest("requires Qt Quick Test or PySide6")
            args = [sys.executable, "-c",
                    "import sys; from PySide6.QtGui import QGuiApplication; "
                    "from PySide6.QtQuickTest import QUICK_TEST_MAIN; "
                    "app=QGuiApplication([]); sys.exit(QUICK_TEST_MAIN('bundle',sys.argv))"]
        report = self.out / "report.txt"
        result = subprocess.run([*args, "-input", str(test), "-o", f"{report},txt", *tests],
                                env=dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software"),
                                timeout=30)
        output = report.read_text(encoding="utf-8") if report.exists() else ""
        self.assertEqual(result.returncode, 0, output[-2000:])
        return output

    def test_default_rejects_catalog_before_navigation(self):
        name = "SonyStartSong::test_stream_bridge_calls_real_picker_once"
        output = self.run_scene("tst_sony_start_song.qml", name, lab=False)
        self.assertIn(name + "()", output)

    def test_lab_objects(self):
        output = self.run_scene("tst_sony_online_controls.qml")
        self.assertIn("::test_pause_resume()", output)
        self.assertIn("::test_nonwired_page_blocks_jack_fallback()", output)
        self.assertIn("::test_seek()", output)
        self.assertIn("::test_end_needs_signal_and_clock_and_release()", output)
        self.assertIn("::test_changed_context_invalidates_paused_transfer()", output)

    def test_bundled_overlay_handoff(self):
        names = ("SonyStartSong::test_lyrics_grant_keeps_overlay",
                 "SonyStartSong::test_stream_late_folder_metadata",
                 "SonyStartSong::test_stream_duplicate_last_window",
                 "SonyStartSong::test_two_tracks_under_analyzer",
                 "SonyStartSong::test_overlay_change_and_return_reject_late_grant")
        output = self.run_scene("tst_sony_start_song.qml", *names)
        for name in names:
            self.assertIn(name + "()", output)

    def test_bundled_direct_release_window(self):
        names = ("SonyStartSong::test_direct_release_keeps_original_ticket",
                 "SonyStartSong::test_direct_release_rejects_changed_context",
                 "SonyStartSong::test_host_direct_release_from_lyrics",
                 "SonyStartSong::test_direct_missing_host")
        output = self.run_scene("tst_sony_start_song.qml", *names, lab=False)
        self.assertIn(names[0] + "()", output)
        self.assertIn(names[2] + "()", output)
        for case in ("uncovered", "replaced-token", "mutated-ticket", "changed-track", "changed-output"):
            self.assertIn(names[1] + "(" + case + ")", output)
        for case in ("missing-bridge-before-start", "missing-app-before-start",
                     "missing-bridge-during-release", "missing-app-during-release"):
            self.assertIn(names[3] + "(" + case + ")", output)


if __name__ == "__main__":
    unittest.main()
