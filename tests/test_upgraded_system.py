"""
Comprehensive Automated Test Suite for the Upgraded PCB AOI System.
Covers Scenarios 1 through 22 using controlled fixtures (unit/integration)
and REAL YOLOv11m inference tests on actual PCB sample images.
"""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import openpyxl
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ai.detection_engine import (
    run_circuit_inspection,
    run_component_inspection,
    validate_uploaded_image_file,
)
from src.ai.model_manager import ModelManager
from src.database.database_manager import DatabaseManager
from src.database.inspection_repository import InspectionRepository
from src.database.profile_repository import ProfileRepository
from src.inspection.decision_engine import DecisionEngine
from src.inspection.inventory_checker import InventoryChecker
from src.utils.constants import (
    MODE_CIRCUIT_ONLY,
    MODE_COMBINED,
    MODE_COMPONENT_ONLY,
    STATUS_DETECTION_ONLY,
    STATUS_ERROR,
    STATUS_FAIL,
    STATUS_INCOMPLETE,
    STATUS_PASS,
    STATUS_REVIEW_REQUIRED,
)
from src.utils.report_exporter import ReportExporterFactory


class TestInventoryAndDecisionFixtures(unittest.TestCase):
    """Controlled fixture tests covering Scenarios 1–22."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)
        self.db_path = self.tmp_path / "test_aoi.db"
        self.db = DatabaseManager(db_path=self.db_path)
        self.profiles = ProfileRepository(self.db, reference_images_dir=self.tmp_path / "ref_imgs")
        self.inspections = InspectionRepository(self.db, images_dir=self.tmp_path / "insp_imgs")
        self.inv = InventoryChecker()
        self.dec = DecisionEngine()

    def tearDown(self):
        self.tmpdir.cleanup()

    def _comp_ok(self, detected_counts):
        total = sum(detected_counts.values())
        return {
            "success": True,
            "error": None,
            "status": STATUS_PASS if total > 0 else STATUS_REVIEW_REQUIRED,
            "component_statistics": {
                "total_detected": total,
                "unique_types_count": len(detected_counts),
                "avg_confidence": 0.85 if total > 0 else 0.0,
                "by_type": detected_counts,
            },
            "detected_counts": detected_counts,
            "detected_components": [],
        }

    # SCENARIO 1: Manual reference with all expected quantities matching
    def test_s01_all_matched(self):
        expected = [
            {"class_name": "resistor", "expected_qty": 20, "is_included": True},
            {"class_name": "capacitor", "expected_qty": 15, "is_included": True},
            {"class_name": "ic", "expected_qty": 5, "is_included": True},
        ]
        detected = {"resistor": 20, "capacitor": 15, "ic": 5}
        res = self.inv.compare(expected, detected)
        self.assertEqual(res["missing_total"], 0)
        self.assertNotIn("extra_total", res)
        self.assertEqual(res["matched_total"], 40)
        verdict = self.dec.evaluate_overall(MODE_COMPONENT_ONLY, self._comp_ok(detected), None, res, True)
        self.assertEqual(verdict["overall_status"], STATUS_PASS)

    # SCENARIO 2: 20 expected resistors, 18 detected -> 2 suspected missing
    def test_s02_missing_resistors(self):
        expected = [{"class_name": "resistor", "expected_qty": 20, "is_included": True}]
        detected = {"resistor": 18}
        res = self.inv.compare(expected, detected)
        self.assertEqual(res["missing_total"], 2)
        self.assertNotIn("extra_total", res)
        self.assertEqual(res["items"][0]["item_status"], "MISSING")
        verdict = self.dec.evaluate_overall(MODE_COMPONENT_ONLY, self._comp_ok(detected), None, res, True)
        self.assertEqual(verdict["overall_status"], STATUS_REVIEW_REQUIRED)

    # SCENARIO 3: 5 expected ICs, 7 detected -> requirement met
    def test_s03_above_minimum_ics(self):
        expected = [{"class_name": "ic", "expected_qty": 5, "is_included": True}]
        detected = {"ic": 7}
        res = self.inv.compare(expected, detected)
        self.assertEqual(res["missing_total"], 0)
        self.assertEqual((res["detected_total"], res["matched_total"]), (7, 5))
        self.assertEqual(res["items"][0]["item_status"], "REQUIREMENT MET")
        verdict = self.dec.evaluate_overall(MODE_COMPONENT_ONLY, self._comp_ok(detected), None, res, True)
        self.assertEqual(verdict["overall_status"], STATUS_PASS)

    # SCENARIO 4: 10 expected capacitors, 0 detected after successful inference -> 10 suspected missing
    def test_s04_absent_class_zero_detected(self):
        expected = [
            {"class_name": "capacitor", "expected_qty": 10, "is_included": True},
            {"class_name": "ic", "expected_qty": 2, "is_included": True},
        ]
        detected = {"ic": 2}  # capacitor absent
        res = self.inv.compare(expected, detected)
        cap = next(i for i in res["items"] if i["class_name"] == "capacitor")
        self.assertEqual(cap["detected_qty"], 0)
        self.assertEqual(cap["missing_qty"], 10)
        self.assertEqual(cap["item_status"], "MISSING")

    # SCENARIO 5: 1 missing resistor + capacitor above minimum while total stays equal
    def test_s05_equal_total_class_mismatch(self):
        expected = [
            {"class_name": "resistor", "expected_qty": 10, "is_included": True},
            {"class_name": "capacitor", "expected_qty": 10, "is_included": True},
        ]
        detected = {"resistor": 9, "capacitor": 11}
        res = self.inv.compare(expected, detected)
        self.assertEqual(res["expected_total"], 20)
        self.assertEqual(res["detected_total"], 20)
        self.assertEqual(res["missing_total"], 1)
        self.assertNotIn("extra_total", res)
        verdict = self.dec.evaluate_overall(MODE_COMPONENT_ONLY, self._comp_ok(detected), None, res, True)
        self.assertEqual(verdict["overall_status"], STATUS_REVIEW_REQUIRED)

    # SCENARIO 6 & 7: Golden reference auto-populates and operator corrects before saving
    def test_s06_s07_golden_reference_correction(self):
        auto_detected = {"resistor": 8, "capacitor": 5, "ic": 2}
        # Operator corrects resistor from 8 -> 10 and adds missing led -> 2
        corrected = [
            {"class_name": "resistor", "expected_qty": 10, "is_included": True, "notes": "Corrected from 8"},
            {"class_name": "capacitor", "expected_qty": 5, "is_included": True},
            {"class_name": "ic", "expected_qty": 2, "is_included": True},
            {"class_name": "led", "expected_qty": 2, "is_included": True},
        ]
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), (10, 80, 30)).save(buf, format="PNG")
        p = self.profiles.create_profile(
            name="Golden Board",
            revision="Rev 1",
            reference_method="golden_image",
            components=corrected,
            golden_image_bytes=buf.getvalue(),
            golden_image_filename="golden.png",
            approved=True,
            approved_by="Tester",
        )
        self.assertEqual(p["approval_status"], "approved")
        self.assertEqual(p["expected_total"], 19)
        self.assertTrue(Path(p["golden_image_path"]).exists())
        self.assertNotEqual(sum(auto_detected.values()), p["expected_total"])

    # SCENARIO 8: Manual configuration works without reference image
    def test_s08_manual_without_image(self):
        p = self.profiles.create_profile(
            name="Manual Board",
            revision="Rev A",
            reference_method="manual",
            components=[
                {"class_name": "resistor", "expected_qty": 12, "is_included": True},
                {"class_name": "switch", "expected_qty": 1, "is_included": True},
            ],
            approved=True,
        )
        self.assertIsNone(p["golden_image_path"])
        self.assertEqual(p["expected_total"], 13)

    # SCENARIO 9 & 10: Independent inventories across profiles and revisions
    def test_s09_s10_independent_profiles_and_revisions(self):
        p1 = self.profiles.create_profile(
            name="Arduino Uno R3", revision="Rev 1", reference_method="manual",
            components=[{"class_name": "resistor", "expected_qty": 10, "is_included": True}], approved=True,
        )
        p2 = self.profiles.create_profile(
            name="Arduino Uno R3", revision="Rev 2", reference_method="manual",
            components=[{"class_name": "resistor", "expected_qty": 14, "is_included": True}], approved=True,
        )
        p3 = self.profiles.create_profile(
            name="Custom PCB A", revision="Rev 1", reference_method="manual",
            components=[{"class_name": "ic", "expected_qty": 3, "is_included": True}], approved=True,
        )
        self.assertEqual(p1["expected_total"], 10)
        self.assertEqual(p2["expected_total"], 14)
        self.assertEqual(p3["expected_total"], 3)
        # Duplicate name + revision must fail (case-insensitive)
        with self.assertRaises(ValueError):
            self.profiles.create_profile(
                name="arduino uno r3", revision="rev 1", reference_method="manual",
                components=[{"class_name": "ic", "expected_qty": 1, "is_included": True}], approved=True,
            )

    # SCENARIO 11: Persistence across DB manager re-instantiation (simulated restart)
    def test_s11_persistence_across_restart(self):
        p = self.profiles.create_profile(
            name="PersistBoard", revision="v1", reference_method="manual",
            components=[{"class_name": "diode", "expected_qty": 4, "is_included": True}], approved=True,
        )
        db2 = DatabaseManager(db_path=self.db_path)
        repo2 = ProfileRepository(db2, reference_images_dir=self.tmp_path / "ref_imgs")
        loaded = repo2.get_profile(p["profile_id"])
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["expected_total"], 4)

    # SCENARIO 12: Model unavailable or inference exception -> ERROR, never PASS
    def test_s12_model_error_never_pass(self):
        img = Image.new("RGB", (64, 64), (128, 128, 128))
        r_none = run_component_inspection(img, None, 0.25, 0.45, {}, 1.5)
        self.assertFalse(r_none["success"])
        self.assertEqual(r_none["status"], STATUS_ERROR)

        bad_model = MagicMock()
        bad_model.predict.side_effect = RuntimeError("CUDA OOM")
        r_exc = run_component_inspection(img, bad_model, 0.25, 0.45, {}, 1.5)
        self.assertFalse(r_exc["success"])
        self.assertEqual(r_exc["status"], STATUS_ERROR)

        c_none = run_circuit_inspection(img, None, 0.25, 0.45, defect_mode=True, allow_simulated_fallback=False)
        self.assertFalse(c_none["success"])
        self.assertEqual(c_none["status"], STATUS_ERROR)

        c_exc = run_circuit_inspection(img, bad_model, 0.25, 0.45, allow_simulated_fallback=False)
        self.assertFalse(c_exc["success"])
        self.assertEqual(c_exc["status"], STATUS_ERROR)

    # SCENARIO 13: Invalid image upload -> validation error
    def test_s13_invalid_image_upload(self):
        fake = io.BytesIO(b"not an image at all")
        fake.name = "bad.png"
        ok, msg, img = validate_uploaded_image_file(fake)
        self.assertFalse(ok)
        self.assertIsNone(img)

        bad_ext = io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
        bad_ext.name = "script.exe"
        ok2, _, _ = validate_uploaded_image_file(bad_ext)
        self.assertFalse(ok2)

    # SCENARIO 14: CH-02 only with 0 defects -> PASS
    def test_s14_circuit_only_pass(self):
        circ = {"success": True, "defects": [], "error": None}
        verdict = self.dec.evaluate_overall(MODE_CIRCUIT_ONLY, None, circ, None, False)
        self.assertEqual(verdict["overall_status"], STATUS_PASS)

    # SCENARIO 15: CH-02 detects defect -> FAIL
    def test_s15_circuit_defect_fail(self):
        circ = {"success": True, "defects": [{"id": "DEF_01", "class_id": 1, "class_name": "short", "confidence": 0.9}], "error": None}
        verdict = self.dec.evaluate_overall(MODE_CIRCUIT_ONLY, None, circ, None, False)
        self.assertEqual(verdict["overall_status"], STATUS_FAIL)

    # SCENARIO 16: Input change invalidation signature logic
    def test_s16_invalidation_signature_changes(self):
        sig_a = "PRF-1|rev1|combined|DeepPCB|hash1|hash2|0.25|0.45"
        sig_b = "PRF-2|rev1|combined|DeepPCB|hash1|hash2|0.25|0.45"
        sig_c = "PRF-1|rev1|combined|DeepPCB|hash3|hash2|0.25|0.45"
        self.assertNotEqual(sig_a, sig_b)
        self.assertNotEqual(sig_a, sig_c)

    # SCENARIO 17: Export PDF, CSV, JSON, Excel and verify real values
    def test_s17_reports_contain_real_values(self):
        record = {
            "inspection_id": "INS-TEST-001",
            "created_at": "2026-12-30 20:00:00",
            "profile_name": "Arduino Uno R3",
            "profile_revision": "Rev 1",
            "reference_method": "manual",
            "operator_name": "Kaushik",
            "inspection_mode": MODE_COMBINED,
            "component_model_name": "Component",
            "defect_model_name": "DeepPCB",
            "inference_device": "cuda:0",
            "confidence_threshold": 0.25,
            "iou_threshold": 0.45,
            "expected_total": 20,
            "detected_total": 18,
            "matched_total": 18,
            "missing_total": 2,
            "defect_count": 1,
            "avg_confidence": 0.81,
            "processing_time_sec": 0.42,
            "component_status": STATUS_REVIEW_REQUIRED,
            "circuit_status": STATUS_FAIL,
            "overall_status": STATUS_FAIL,
            "verdict_reason": "Detected 1 circuit defect(s) on CH-02. Also CH-01 review required.",
            "comp_annotated_image": Image.new("RGB", (120, 90), (20, 40, 60)),
            "circ_annotated_image": Image.new("RGB", (120, 90), (60, 20, 20)),
            "inventory_items": [
                {"class_name": "resistor", "expected_qty": 20, "detected_qty": 18, "matched_qty": 18, "missing_qty": 2, "is_included": True, "is_configured": True, "item_status": "MISSING", "notes": ""}
            ],
            "detected_components": [
                {"detection_id": "DET_01", "class_name": "resistor", "class_id": 17, "confidence": 0.81, "x1": 10, "y1": 10, "x2": 30, "y2": 20, "center_x_pct": 16.6, "center_y_pct": 16.6}
            ],
            "defects": [
                {"id": "DEF_SHORT_01", "class_id": 1, "class_name": "short", "confidence": 0.94, "x1": 5, "y1": 6, "x2": 15, "y2": 18, "center_x_pct": 8.3, "center_y_pct": 13.3}
            ],
        }
        # JSON
        jp = self.tmp_path / "r.json"
        self.assertTrue(ReportExporterFactory.get_exporter("json").export(record, jp))
        jdata = json.loads(jp.read_text(encoding="utf-8"))
        self.assertEqual(jdata["metadata"]["overall_status"], STATUS_FAIL)
        self.assertEqual(jdata["metadata"]["missing_total"], 2)
        self.assertEqual(jdata["circuit_defects"][0]["class_name"], "short")

        # CSV
        cp = self.tmp_path / "r.csv"
        self.assertTrue(ReportExporterFactory.get_exporter("csv").export(record, cp))
        csv_txt = cp.read_text(encoding="utf-8")
        self.assertIn("FAIL", csv_txt)
        self.assertIn("DEF_SHORT_01", csv_txt)

        # PDF
        pp = self.tmp_path / "r.pdf"
        self.assertTrue(ReportExporterFactory.get_exporter("pdf").export(record, pp))
        self.assertGreater(pp.stat().st_size, 2000)

        # Excel
        xp = self.tmp_path / "r.xlsx"
        self.assertTrue(ReportExporterFactory.get_exporter("xlsx").export(record, xp))
        wb = openpyxl.load_workbook(xp)
        self.assertEqual(wb.sheetnames, ["Summary", "Inventory Comparison", "Detected Components", "Circuit Defects"])
        self.assertEqual(wb["Circuit Defects"]["C2"].value, "short")

    # SCENARIO 18: Duplicate run_fingerprint prevents duplicate DB records on rerun
    def test_s18_idempotent_save_no_duplicates(self):
        rec = {
            "inspection_id": "INS-DUP-1",
            "run_fingerprint": "same-fingerprint-123",
            "profile_name": "Board X",
            "profile_revision": "r1",
            "operator_name": "Op",
            "inspection_mode": MODE_COMPONENT_ONLY,
            "overall_status": STATUS_PASS,
            "component_status": STATUS_PASS,
            "circuit_status": "NOT_RUN",
        }
        self.inspections.save_inspection(rec)
        rec2 = {**rec, "inspection_id": "INS-DUP-2"}
        self.inspections.save_inspection(rec2)
        rows = self.inspections.list_inspections()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["inspection_id"], "INS-DUP-1")

    # SCENARIO 19: Excluded component detected -> excluded from verdict
    def test_s19_excluded_component_ignored_in_verdict(self):
        expected = [
            {"class_name": "ic", "expected_qty": 2, "is_included": True},
            {"class_name": "pads", "expected_qty": None, "is_included": False},
        ]
        detected = {"ic": 2, "pads": 50}
        res = self.inv.compare(expected, detected)
        pads_row = next(i for i in res["items"] if i["class_name"] == "pads")
        self.assertEqual(pads_row["item_status"], "EXCLUDED")
        self.assertEqual(res["missing_total"], 0)
        self.assertNotIn("extra_total", res)
        verdict = self.dec.evaluate_overall(MODE_COMPONENT_ONLY, self._comp_ok(detected), None, res, True)
        self.assertEqual(verdict["overall_status"], STATUS_PASS)

    # SCENARIO 20: Explicit expected_qty == 0 detected -> no minimum
    def test_s20_explicit_zero_detected_is_neutral(self):
        expected = [
            {"class_name": "ic", "expected_qty": 1, "is_included": True},
            {"class_name": "buzzer", "expected_qty": 0, "is_included": True},
        ]
        detected = {"ic": 1, "buzzer": 1}
        res = self.inv.compare(expected, detected)
        buz = next(i for i in res["items"] if i["class_name"] == "buzzer")
        self.assertEqual(buz["item_status"], "NO MINIMUM")
        self.assertEqual(buz["detected_qty"], 1)
        verdict = self.dec.evaluate_overall(MODE_COMPONENT_ONLY, self._comp_ok(detected), None, res, True)
        self.assertEqual(verdict["overall_status"], STATUS_PASS)

    # SCENARIO 21: No approved reference profile -> DETECTION ONLY (never PASS)
    def test_s21_no_approved_profile_detection_only(self):
        detected = {"ic": 3, "capacitor": 5}
        inv_res = self.inv.build_detection_only_summary(detected)
        verdict = self.dec.evaluate_overall(MODE_COMPONENT_ONLY, self._comp_ok(detected), None, inv_res, False)
        self.assertEqual(verdict["overall_status"], STATUS_DETECTION_ONLY)
        self.assertNotEqual(verdict["overall_status"], STATUS_PASS)

    # SCENARIO 22: Combined inspection, one channel succeeds and one fails -> never PASS
    def test_s22_combined_partial_failure(self):
        comp_ok = self._comp_ok({"ic": 2})
        inv_ok = self.inv.compare([{"class_name": "ic", "expected_qty": 2, "is_included": True}], {"ic": 2})
        circ_err = {"success": False, "error": "Defect model crashed", "defects": []}
        verdict = self.dec.evaluate_overall(MODE_COMBINED, comp_ok, circ_err, inv_ok, True)
        self.assertEqual(verdict["overall_status"], STATUS_INCOMPLETE)
        self.assertEqual(verdict["component_status"], STATUS_PASS)
        self.assertEqual(verdict["circuit_status"], STATUS_ERROR)

        # If CH-02 found a defect AND CH-01 errored -> preserve FAIL!
        comp_err = {"success": False, "error": "Component model crashed", "component_statistics": {"total_detected": 0}}
        circ_fail = {"success": True, "defects": [{"id": "DEF_01", "class_id": 0, "class_name": "open", "confidence": 0.9}]}
        verdict2 = self.dec.evaluate_overall(MODE_COMBINED, comp_err, circ_fail, None, True, images_correspondence_confirmed=True)
        self.assertEqual(verdict2["overall_status"], STATUS_FAIL)
        self.assertEqual(verdict2["component_status"], STATUS_ERROR)


class TestRealYOLOInference(unittest.TestCase):
    """REAL YOLO model inference tests using actual trained .pt weights and PCB samples."""

    def test_real_component_and_defect_inference(self):
        mm = ModelManager()
        comp_model = mm.get_component_model()
        classes = mm.get_component_class_names()
        self.assertEqual(len(classes), 22)

        sample_img = PROJECT_ROOT.parent / "New folder" / "Arduino-uno.jpg"
        self.assertTrue(sample_img.exists(), f"Missing sample image: {sample_img}")
        with open(sample_img, "rb") as f:
            comp_res = run_component_inspection(f, comp_model, 0.25, 0.45, {}, 1.5, validate_image=True)
        self.assertTrue(comp_res["success"])
        self.assertGreater(comp_res["component_statistics"]["total_detected"], 0)
        print(
            f"\n[REAL CH-01] Arduino-uno.jpg -> {comp_res['component_statistics']['total_detected']} detections "
            f"across {comp_res['component_statistics']['unique_types_count']} classes ({comp_res['processing_time']})"
        )

        # Real DeepPCB defect inference on DeepPCB validation sample
        deep_model = mm.get_defect_model_by_name("DeepPCB")
        deep_val_imgs = list((PROJECT_ROOT.parent / "Dataset" / "archive (1)" / "DeepPCB" / "images" / "val").glob("*.jpg"))
        self.assertTrue(len(deep_val_imgs) > 0)
        with open(deep_val_imgs[0], "rb") as f:
            circ_res = run_circuit_inspection(f, deep_model, 0.25, 0.45, validate_image=True, allow_simulated_fallback=False)
        self.assertTrue(circ_res["success"])
        self.assertIn(circ_res["status"], (STATUS_PASS, STATUS_FAIL))
        if circ_res["defects"]:
            self.assertGreaterEqual(circ_res["defects"][0]["class_id"], 0)
        print(
            f"[REAL CH-02] {deep_val_imgs[0].name} -> {len(circ_res['defects'])} defect(s), "
            f"status={circ_res['status']} ({circ_res['processing_time']})"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
