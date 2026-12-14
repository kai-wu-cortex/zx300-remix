"""Synthetic, offline facts only. These fixtures are not compatibility data."""
import ast
from dataclasses import asdict, replace
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "installer"))
import distribution_admission as admission


MODEL = "0x23000004"
TX = "a" * 16


def hashes(paths):
    return {name: format(i + 1, "064x") for i, name in enumerate(sorted(paths))}


class DistributionAdmission(unittest.TestCase):
    def setUp(self):
        record = admission.Binding(
            MODEL, TX, usb_serial_sha256="1" * 64, device_sha256="2" * 64,
            history_sha256="3" * 64, installed_receipt_sha256="4" * 64,
            checks_sha256="5" * 64, request_sha256="6" * 64,
            result_sha256="7" * 64, backup_inventory_sha256="8" * 64,
        )
        self.upgrade = admission.Source(
            MODEL, "installed", hashes(admission.NORMAL), hashes(admission.RECOVERY),
            838860800, record.checks_sha256,
        )
        self.stock = replace(self.upgrade, kind="stock", normal=hashes(admission.STOCK),
                             checks_sha256=None)
        self.catalogue = [self.stock, self.upgrade]
        self.base = admission.Facts(
            1, MODEL, "NW-ZX300A", intent="none", unresolved=(), retained_ids=(),
            boot_model_id=MODEL, normal=dict(self.stock.normal),
            recovery=dict(self.stock.recovery), system_bytes=838860800,
        )
        self.installed = replace(
            self.base, normal=dict(self.upgrade.normal), retained_ids=("b" * 16, TX),
            observed=replace(record), expected=record, previous_id=TX,
            previous_state="committed", host_confirmed_sha256=record.result_sha256,
        )

    def check(self, facts, status, catalogue=None, **options):
        if catalogue is None:
            catalogue = self.catalogue
        decision = admission.classify(facts, catalogue, **options)
        self.assertEqual(decision.status, status, decision.reason)
        self.assertTrue(decision.reason)
        self.assertFalse(decision.can_write)
        self.assertFalse(decision.route_verified)
        self.assertEqual(decision.source_verified, status == "installed_source_known")
        return decision

    def test_contracts_follow_the_two_existing_routes(self):
        # Read only the literal sets; no dependency on any firmware tooling.
        tree = ast.parse((ROOT / "tools/native_recovery.py").read_text(encoding="utf-8"))
        keys = {"NORMAL_REQUIRED", "RECOVERY_REQUIRED"}
        paths = {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
                 if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                 and node.targets[0].id in keys}
        self.assertEqual(paths["NORMAL_REQUIRED"], admission.NORMAL)
        self.assertEqual(paths["RECOVERY_REQUIRED"], admission.RECOVERY)
        self.assertEqual(admission.STOCK, (admission.NORMAL - {
            "/system/xbin/busybox", "/emmc@bootimg"}) |
            {"/system/vendor/sony/bin/HgrmMediaPlayerApp.appcfg"})

    def test_source_known_is_not_permission_or_a_device_record(self):
        before = asdict(self.installed)
        report = self.check(self.installed, "installed_source_known")
        self.assertTrue(report.recognized_model)
        self.assertFalse(report.possible_stock)
        self.assertEqual(asdict(self.installed), before)
        for value in asdict(self.installed.observed).values():
            self.assertNotIn(value, repr(report))

    def test_backup_selection_is_explicit_and_per_call(self):
        self.assertEqual(self.check(self.installed, "installed_source_known",
                                    backup_choice="explicit-skip").backup_policy, "explicit-skip")
        self.assertEqual(self.check(self.installed, "installed_source_known").backup_policy, "full")
        for invalid in (True, False, "skip", None, ""):
            self.assertEqual(self.check(self.installed, "needs_preparation",
                                        backup_choice=invalid).backup_policy, "full")

    def test_active_intent_always_precedes_routing(self):
        old = replace(self.installed, intent="recorded", device_count=0,
                      unresolved=("staged",))
        self.check(old, "status_only", [])
        for state in (None, "unknown", "failed", "corrupted"):
            self.check(replace(self.installed, intent=state), "reconcile")

    def test_unresolved_history_and_ambiguous_selection(self):
        for records in (None, ("pending",), ("partial",), ("legacy",), ("wrong-player",)):
            self.check(replace(self.installed, unresolved=records), "reconcile")
        for ids in ((TX, TX), ("bad",), (), ("b" * 16,)):
            self.check(replace(self.installed, retained_ids=ids), "reconcile")
        for count in (0, 2, True):
            self.check(replace(self.installed, device_count=count), "needs_preparation")
        self.check(self.installed, "unsupported", self.catalogue + [self.upgrade])

    def test_stock_requires_positive_verification_outside_classifier(self):
        self.assertTrue(self.check(self.base, "needs_preparation").possible_stock)
        for key in ("boot_model_id", "system_bytes", "normal", "recovery"):
            missing = replace(self.base, **{key: None})
            self.assertTrue(self.check(missing, "needs_preparation").possible_stock)
        missing = replace(self.base, retained_ids=None)
        self.assertFalse(self.check(missing, "needs_preparation").possible_stock)
        self.check(replace(self.base, expected=self.installed.expected), "reconcile")

    def test_recognition_does_not_imply_sony_route_coverage(self):
        for model in ("0x23000006", "0x23000007"):
            facts = replace(self.base, product="NW-ZX300", model_id=model, boot_model_id=model)
            self.assertTrue(self.check(facts, "unsupported").recognized_model)
        for model in ("0x23000005", "0x23000004extra", ""):
            self.assertFalse(self.check(replace(self.base, model_id=model), "unsupported").recognized_model)
        self.check(replace(self.base, boot_model_id="0x23000006"), "unsupported")
        self.check(replace(self.base, product="NW-ZX300"), "unsupported")

    def test_every_required_interface_and_partition_must_match(self):
        for key in ("normal", "recovery"):
            originals = getattr(self.installed, key)
            for name in originals:
                changed = dict(originals)
                changed[name] = "9" * 64
                self.check(replace(self.installed, **{key: changed}), "unsupported")
                del changed[name]
                # Equal but incomplete fact and catalogue sets still fail.
                self.check(replace(self.installed, **{key: changed}), "unsupported",
                           [replace(self.upgrade, **{key: changed})])
        self.check(replace(self.installed, system_bytes=838860801), "unsupported")
        self.check(self.installed, "unsupported", [replace(self.upgrade, checks_sha256="f" * 64)])

    def test_each_local_binding_and_the_dual_receipt_are_required(self):
        for key in asdict(self.installed.observed):
            changed = replace(self.installed.observed, **{key: "9" * 64})
            self.check(replace(self.installed, observed=changed), "reconcile")
        blank = replace(self.installed.observed, history_sha256="")
        self.check(replace(self.installed, observed=blank, expected=blank), "reconcile")
        self.check(replace(self.installed, previous_state="prepared"), "reconcile")
        self.check(replace(self.installed, previous_id="b" * 16), "reconcile")
        self.check(replace(self.installed, host_confirmed_sha256="f" * 64), "reconcile")
        for key in ("expected", "observed"):
            self.check(replace(self.installed, **{key: None}), "needs_preparation")


if __name__ == "__main__":
    unittest.main()
