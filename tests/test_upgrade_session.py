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
                session.RESTORE: "accepted", "cat /proc/sys/kernel/random/boot_id": "current"}[cmd]

    def resume(self, *states):
        self.status.update(network="", panOwned=False, panAudioStatus="")
        readings = iter([self.status, *[dict(self.status, **s) for s in states]])
        return session.restore_verified(self.shell, lambda: next(readings), self.before,
                                        self.proof, samples=len(states), sleep=lambda _: None)

    def test_combined_handoff_is_private_and_needs_both_links(self):
        session.suspend(self.shell, self.status, self.before)
        connected = dict(network="connected", panOwned=True)
        report = self.resume(connected, dict(connected, panAudioStatus="ready"))
        self.assertEqual(report, dict(action="connected", preferencesRetained=True,
                                      hotspot=True, headset=True))
        self.assertNotIn("private", str((report, self.before)))
        self.assertEqual(self.calls.count(session.SUSPEND), 1)
        self.assertEqual(self.calls.count(session.RESTORE), 1)
        self.assertNotIn(" disconnect", str(self.calls))

    def test_started_is_not_confirmed(self):
        result = self.resume(dict(network="connected", panOwned=True, panAudioStatus="reconnecting"))
        self.assertTrue(result["hotspot"])
        self.assertFalse(result["headset"])
        self.assertEqual(result["action"], "unconfirmed")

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
            self.assertEqual(self.resume()["action"], "no-previous-pan")
        self.assertNotIn(session.SUSPEND, self.calls)
        self.assertNotIn(session.RESTORE, self.calls)

    def test_wait_for_verified_current_boot_and_unchanged_preferences(self):
        for key, value in [("boot", "previous"), ("receipt", "pending"),
                           ("confirmed", False), ("system", "rw")]:
            original = self.proof[key]
            self.proof[key] = value
            with self.assertRaises(RuntimeError):
                self.resume()
            self.proof[key] = original
        self.inventory = "0 1 1 1"
        self.assertFalse(self.resume()["preferencesRetained"])
        self.inventory = "1 1 1 1"
        self.status["autoConnect"] = False
        self.assertFalse(self.resume()["preferencesRetained"])
        self.assertNotIn(session.RESTORE, self.calls)

    def test_no_interruption_if_user_returns(self):
        for extra in [dict(active=True), dict(busy=True), dict(player={"running": True}),
                      dict(outputSwitching=True), dict(batch={"running": True})]:
            with self.assertRaises(RuntimeError):
                session.suspend(self.shell, dict(self.status, **extra), self.before)
        self.status["active"] = True
        self.assertEqual(self.resume()["action"], "already-managed")
        self.assertNotIn(session.RESTORE, self.calls)
        self.assertNotIn(session.SUSPEND, self.calls)


if __name__ == "__main__":
    unittest.main()
