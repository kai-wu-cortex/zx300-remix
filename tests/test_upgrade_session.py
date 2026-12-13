"""Mock only. No account data, USB, or real radio."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import upgrade_session as session


class UpgradeSession(unittest.TestCase):
    def setUp(self):
        self.status = dict(network="connected", panOwned=True, autoConnect=True,
                           active=False, audioOutput="pan-bluetooth", panAudioStatus="ready",
                           player={"running": False}, result="private", phone="private")
        self.calls = []
        self.inventory = "1 1 1 1"
        self.proof = dict(status="verified", receipt="RXR1 verified", confirmed=True,
                          system="ro", boot="current")
        self.before = session.snapshot(self.shell, self.status)

    def shell(self, cmd):
        self.calls.append(cmd)
        return {session.INVENTORY: self.inventory, session.SUSPEND: "",
                "cat /proc/sys/kernel/random/boot_id": "current"}[cmd]

    def check(self):
        return session.check_verified(self.shell, lambda: self.status, self.before, self.proof)

    def test_post_upgrade_only_reads_inventory_even_when_previously_connected(self):
        session.suspend(self.shell, self.status, self.before)
        self.assertEqual(self.calls.count(session.SUSPEND), 1)
        self.status.update(network="", panOwned=False, panAudioStatus="")
        self.calls.clear()
        report = self.check()
        self.assertEqual(report, dict(preferencesRetained=True, hotspot=False, headset=False))
        self.assertNotIn("private", str((report, self.before)))
        self.assertEqual(self.calls, ["cat /proc/sys/kernel/random/boot_id", session.INVENTORY])

    def test_report_observes_existing_connections_without_starting_them(self):
        self.status.update(panAudioStatus="reconnecting")
        result = self.check()
        self.assertTrue(result["hotspot"])
        self.assertFalse(result["headset"])
        self.status.update(panAudioStatus="ready")
        self.assertTrue(self.check()["headset"])

    def test_online_without_autoconnect_does_not_require_reconnect(self):
        self.status.update(autoConnect=False, audioOutput="wired")
        self.before = session.snapshot(self.shell, self.status)
        session.suspend(self.shell, self.status, self.before)
        self.status.update(network="disconnected", panOwned=False)
        session.verify_paused(self.shell, self.status, self.before)
        self.assertTrue(self.check()["preferencesRetained"])

    def test_paused_snapshot_requires_unchanged_login_and_bonds(self):
        with self.assertRaises(RuntimeError):
            session.verify_paused(self.shell, self.status, self.before)
        self.status.update(network="disconnected", panOwned=False)
        session.verify_paused(self.shell, self.status, self.before)
        for flags in ("0 1 1 1", "1 1 0 1", "1 1 1 0"):
            self.inventory = flags
            with self.assertRaises(RuntimeError):
                session.verify_paused(self.shell, self.status, self.before)

    def test_sony_manual_off_and_offline_are_preserved(self):
        for mode, auto in [("sony-bluetooth", False), ("wired", False), ("balanced", True)]:
            self.status.update(audioOutput=mode, autoConnect=auto, network="", panOwned=False)
            self.before = session.snapshot(self.shell, self.status)
            session.suspend(self.shell, self.status, self.before)
            self.assertTrue(self.check()["preferencesRetained"])
        self.assertNotIn(session.SUSPEND, self.calls)

    def test_wait_for_verified_current_boot_and_unchanged_preferences(self):
        for key, value in [("boot", "previous"), ("receipt", "pending"),
                           ("confirmed", False), ("system", "rw")]:
            original = self.proof[key]
            self.proof[key] = value
            with self.assertRaises(RuntimeError):
                self.check()
            self.proof[key] = original
        self.inventory = "0 1 1 1"
        self.assertFalse(self.check()["preferencesRetained"])
        self.inventory = "1 1 1 1"
        self.status["autoConnect"] = False
        self.assertFalse(self.check()["preferencesRetained"])

    def test_no_interruption_if_user_returns(self):
        for extra in [dict(active=True), dict(busy=True), dict(player={"running": True}),
                      dict(outputSwitching=True), dict(batch={"running": True})]:
            with self.assertRaises(RuntimeError):
                session.suspend(self.shell, dict(self.status, **extra), self.before)
        self.status["active"] = True
        self.assertTrue(self.check()["preferencesRetained"])
        self.assertNotIn(session.SUSPEND, self.calls)


if __name__ == "__main__":
    unittest.main()
