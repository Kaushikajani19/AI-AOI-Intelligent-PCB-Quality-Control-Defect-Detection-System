"""
PCB AOI Suite V3 — Regression & Edge-Case Automated Test Suite.

Covers all 20 V3 verification scenarios using an isolated project-local temporary
SQLite database (D:\\PCB\\PCB_AOI\\data\\tmp_v3_tests) — NEVER modifies production
data or writes files to C:\\.
"""
import io
import json
import shutil
import sys
import uuid
from pathlib import Path

import openpyxl
import pytest
from PIL import Image

APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from src.ai.detection_engine import run_circuit_inspection, run_component_inspection
from src.ai.model_manager import ModelManager
from src.app.pages.pcb_profiles import (
    ZERO_DETECTION_WARNING,
    can_approve_golden_reference,
    compute_golden_reference_fingerprint,
    compute_inventory_signature,
)
from src.database.database_manager import DatabaseManager
from src.database.inspection_repository import InspectionRepository
from src.database.profile_repository import ProfileRepository
from src.inspection.decision_engine import DecisionEngine
from src.inspection.inventory_checker import InventoryChecker
from src.utils.constants import (
    MODE_COMBINED,
    MODE_COMPONENT_ONLY,
    STATUS_DETECTION_ONLY,
    STATUS_FAIL,
    STATUS_INCOMPLETE,
    STATUS_PASS,
    STATUS_REVIEW_REQUIRED,
)
from src.utils.report_exporter import ReportExporterFactory

TMP_ROOT = APP_ROOT / "data" / "tmp_v3_tests"
ARDUINO_SAMPLE = Path(r"D:\PCB\New folder\Arduino-uno.jpg")
DEEPPCB_SAMPLE = Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\images\val\00041028.jpg")


@pytest.fixture()
def isolated_env():
    run_dir = TMP_ROOT / f"run_{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    db = DatabaseManager(db_path=run_dir / "test_v3.db")
    profile_repo = ProfileRepository(db, reference_images_dir=run_dir / "golden")
    insp_repo = InspectionRepository(db, images_dir=run_dir / "insp_imgs")
    yield db, profile_repo, insp_repo, run_dir
    shutil.rmtree(run_dir, ignore_errors=True)


def _ok_comp_result(counts: dict):
    return {
        "success": True,
        "detected_counts": counts,
        "component_statistics": {
            "total_detected": sum(counts.values()),
            "unique_types_count": len(counts),
            "avg_confidence": 0.72 if counts else 0.0,
            "by_type": counts,
        },
        "detected_components": [],
    }


def _ok_circ_result(defects: list):
    return {"success": True, "defects": defects}


# ------------------------------------------------------------------
# 1. All classes excluded -> INCOMPLETE (fixes V2 0/0 false PASS!)
# ------------------------------------------------------------------
def test_01_all_classes_excluded_returns_incomplete():
    checker = InventoryChecker()
    engine = DecisionEngine()
    expected = [
        {"class_name": "resistor", "expected_qty": 10, "is_included": False, "notes": ""},
        {"class_name": "capacitor", "expected_qty": 5, "is_included": False, "notes": ""},
    ]
    inv = checker.compare(expected, {"resistor": 10, "capacitor": 5})
    res = engine.evaluate_overall(MODE_COMPONENT_ONLY, _ok_comp_result({"resistor": 10, "capacitor": 5}), None, inv, True)
    assert res["overall_status"] == STATUS_INCOMPLETE
    assert res["component_status"] == STATUS_INCOMPLETE
    assert "No component classes are configured for verification" in res["reason"]


# ------------------------------------------------------------------
# 2. All classes unconfigured -> INCOMPLETE
# ------------------------------------------------------------------
def test_02_all_classes_unconfigured_returns_incomplete():
    checker = InventoryChecker()
    engine = DecisionEngine()
    expected = [
        {"class_name": "resistor", "expected_qty": None, "is_included": True, "notes": ""},
        {"class_name": "ic", "expected_qty": None, "is_included": True, "notes": ""},
    ]
    inv = checker.compare(expected, {"resistor": 4})
    res = engine.evaluate_overall(MODE_COMPONENT_ONLY, _ok_comp_result({"resistor": 4}), None, inv, True)
    assert res["overall_status"] == STATUS_INCOMPLETE
    assert engine.count_eligible_classes(inv) == 0


# ------------------------------------------------------------------
# 3. Explicitly expected zero quantity remains valid but not eligible
# ------------------------------------------------------------------
def test_03_explicit_expected_zero_alone_is_ineligible():
    checker = InventoryChecker()
    engine = DecisionEngine()
    expected = [{"class_name": "relay", "expected_qty": 0, "is_included": True, "notes": "Not fitted"}]
    inv_zero = checker.compare(expected, {"relay": 2})
    assert engine.count_eligible_classes(inv_zero) == 0
    result = engine.evaluate_overall(MODE_COMPONENT_ONLY, _ok_comp_result({"relay": 2}), None, inv_zero, True)
    assert result["overall_status"] == STATUS_INCOMPLETE
    assert inv_zero["missing_total"] == 0

    # Case B: matching nonzero class + explicit zero absent -> PASS
    exp_mixed = [
        {"class_name": "resistor", "expected_qty": 3, "is_included": True, "notes": ""},
        {"class_name": "relay", "expected_qty": 0, "is_included": True, "notes": ""},
    ]
    inv_ok = checker.compare(exp_mixed, {"resistor": 3})
    assert engine.count_eligible_classes(inv_ok) == 1
    res_ok = engine.evaluate_overall(MODE_COMPONENT_ONLY, _ok_comp_result({"resistor": 3}), None, inv_ok, True)
    assert res_ok["overall_status"] == STATUS_PASS


# ------------------------------------------------------------------
# 4. Mixed excluded and configured classes
# ------------------------------------------------------------------
def test_04_mixed_excluded_and_configured_classes():
    checker = InventoryChecker()
    engine = DecisionEngine()
    expected = [
        {"class_name": "resistor", "expected_qty": 10, "is_included": True, "notes": ""},
        {"class_name": "pads", "expected_qty": 5, "is_included": False, "notes": "Ignore"},
    ]
    # pads=99 is excluded, resistor matches 10 -> PASS
    inv = checker.compare(expected, {"resistor": 10, "pads": 99})
    assert engine.count_eligible_classes(inv) == 1
    res = engine.evaluate_overall(MODE_COMPONENT_ONLY, _ok_comp_result({"resistor": 10, "pads": 99}), None, inv, True)
    assert res["overall_status"] == STATUS_PASS


# ------------------------------------------------------------------
# 5. Invalid approved profile (0 eligible classes) blocked by backend
# ------------------------------------------------------------------
def test_05_invalid_approved_profile_cannot_pass():
    engine = DecisionEngine()
    empty_inv = {"items": [], "matched_total": 0, "expected_total": 0, "missing_total": 0}
    res = engine.evaluate_overall(MODE_COMPONENT_ONLY, _ok_comp_result({"ic": 3}), None, empty_inv, True)
    assert res["overall_status"] == STATUS_INCOMPLETE
    assert res["overall_status"] != STATUS_PASS


# ------------------------------------------------------------------
# 6. Combined mode with invalid CH-01 inventory + CH-02 PASS -> INCOMPLETE (never PASS!)
# ------------------------------------------------------------------
def test_06_combined_invalid_component_and_circuit_pass_is_incomplete():
    checker = InventoryChecker()
    engine = DecisionEngine()
    expected = [{"class_name": "resistor", "expected_qty": 10, "is_included": False, "notes": ""}]
    inv = checker.compare(expected, {"resistor": 10})
    res = engine.evaluate_overall(
        MODE_COMBINED,
        _ok_comp_result({"resistor": 10}),
        _ok_circ_result([]),
        inv,
        True,
        images_correspondence_confirmed=True,
    )
    assert res["component_status"] == STATUS_INCOMPLETE
    assert res["circuit_status"] == STATUS_PASS
    assert res["overall_status"] == STATUS_INCOMPLETE
    assert res["overall_status"] != STATUS_PASS


# ------------------------------------------------------------------
# 7. Zero-detection golden reference blocked from approval
# ------------------------------------------------------------------
def test_07_zero_detection_golden_reference_blocked():
    comps = [{"class_name": "resistor", "expected_qty": 0, "is_included": True, "notes": ""}]
    ok, msg = can_approve_golden_reference(total_detected=0, components=comps)
    assert ok is False
    assert msg == ZERO_DETECTION_WARNING

    ok2, msg2 = can_approve_golden_reference(total_detected=5, components=[{"class_name": "resistor", "expected_qty": None, "is_included": True}])
    assert ok2 is False
    assert "No component classes are configured" in msg2


# ------------------------------------------------------------------
# 8. Same filename & same byte size, DIFFERENT content -> different SHA-256 fingerprint
# ------------------------------------------------------------------
def test_08_golden_fingerprint_detects_same_size_different_content():
    img_a = Image.new("RGB", (64, 64), (255, 0, 0))
    img_b = Image.new("RGB", (64, 64), (0, 255, 0))
    buf_a, buf_b = io.BytesIO(), io.BytesIO()
    img_a.save(buf_a, format="BMP")  # BMP has exact identical file size for identical dimensions!
    img_b.save(buf_b, format="BMP")
    bytes_a, bytes_b = buf_a.getvalue(), buf_b.getvalue()
    assert len(bytes_a) == len(bytes_b)

    m_info = {"name": "Component", "path_rel": "models/trained/Component/Component_best.pt", "file_size": 100, "file_mtime": 123}
    fp_a = compute_golden_reference_fingerprint(bytes_a, 0.25, 0.45, m_info)
    fp_b = compute_golden_reference_fingerprint(bytes_b, 0.25, 0.45, m_info)
    fp_conf = compute_golden_reference_fingerprint(bytes_a, 0.40, 0.45, m_info)
    fp_iou = compute_golden_reference_fingerprint(bytes_a, 0.25, 0.60, m_info)
    fp_mod = compute_golden_reference_fingerprint(bytes_a, 0.25, 0.45, {**m_info, "file_mtime": 456})

    assert fp_a != fp_b
    assert fp_a != fp_conf
    assert fp_a != fp_iou
    assert fp_a != fp_mod


# ------------------------------------------------------------------
# 9. Replacing golden image resets approval signature key
# ------------------------------------------------------------------
def test_09_approval_key_changes_on_image_replacement():
    comps = [{"class_name": "resistor", "expected_qty": 10, "is_included": True, "notes": ""}]
    inv_sig = compute_inventory_signature(comps)
    fp1 = compute_golden_reference_fingerprint(b"image_one", 0.25, 0.45, {"name": "Component"})
    fp2 = compute_golden_reference_fingerprint(b"image_two", 0.25, 0.45, {"name": "Component"})
    key1 = f"cr_gold_confirm_{fp1[:12]}_{inv_sig[:12]}"
    key2 = f"cr_gold_confirm_{fp2[:12]}_{inv_sig[:12]}"
    assert key1 != key2


# ------------------------------------------------------------------
# 10. Modifying inventory changes signature & resets approval key
# ------------------------------------------------------------------
def test_10_approval_key_changes_on_inventory_edit():
    c1 = [{"class_name": "resistor", "expected_qty": 10, "is_included": True, "notes": ""}]
    c2 = [{"class_name": "resistor", "expected_qty": 12, "is_included": True, "notes": ""}]
    c3 = [{"class_name": "resistor", "expected_qty": 10, "is_included": False, "notes": ""}]
    assert compute_inventory_signature(c1) != compute_inventory_signature(c2)
    assert compute_inventory_signature(c1) != compute_inventory_signature(c3)


# ------------------------------------------------------------------
# 11. Manual correction of golden reference quantities persists
# ------------------------------------------------------------------
def test_11_manual_correction_of_golden_reference_persists(isolated_env):
    _, profile_repo, _, _ = isolated_env
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (10, 20, 30)).save(buf, format="PNG")
    comps = [
        {"class_name": "resistor", "expected_qty": 12, "is_included": True, "notes": "Corrected from 10"},
        {"class_name": "capacitor", "expected_qty": 15, "is_included": True, "notes": ""},
    ]
    saved = profile_repo.create_profile(
        name="Golden Corrected Board",
        model="V3-Test",
        revision="R1",
        description="Corrected golden counts",
        reference_method="golden_image",
        defect_model_name=None,
        components=comps,
        golden_image_bytes=buf.getvalue(),
        golden_image_filename="golden.png",
        approved=True,
        approved_by="Tester",
    )
    reloaded = profile_repo.get_profile(saved["profile_id"])
    rmap = {c["class_name"]: c["expected_qty"] for c in reloaded["components"]}
    assert rmap["resistor"] == 12
    assert rmap["capacitor"] == 15
    assert reloaded["approval_status"] == "approved"


# ------------------------------------------------------------------
# 12, 13, 14. Input signature invalidation on conf, IoU, and profile change
# ------------------------------------------------------------------
def test_12_13_14_input_signature_invalidates_on_conf_iou_profile():
    def make_sig(pid, updated_at, conf, iou, corr="1"):
        return "|".join([pid, updated_at, MODE_COMBINED, "DeepPCB", "ch1hash", "ch2hash", f"{conf:.2f}", f"{iou:.2f}", corr])

    base = make_sig("PRF-1", "2026-12-30T10:00:00", 0.25, 0.45)
    assert base != make_sig("PRF-1", "2026-12-30T10:00:00", 0.40, 0.45)  # 12: conf changed
    assert base != make_sig("PRF-1", "2026-12-30T10:00:00", 0.25, 0.60)  # 13: iou changed
    assert base != make_sig("PRF-2", "2026-12-30T10:00:00", 0.25, 0.45)  # 14: profile changed
    assert base != make_sig("PRF-1", "2026-12-30T10:05:00", 0.25, 0.45)  # profile edited
    assert base != make_sig("PRF-1", "2026-12-30T10:00:00", 0.25, 0.45, corr="0")  # correspondence toggled


# ------------------------------------------------------------------
# 15. Image enlargement helper / bounded preview data URI
# ------------------------------------------------------------------
def test_15_image_viewer_preview_helper():
    from src.app.components.image_viewer import _pil_to_data_uri

    img = Image.new("RGB", (1800, 1200), (40, 90, 160))
    uri = _pil_to_data_uri(img, max_dim=800)
    assert uri.startswith("data:image/jpeg;base64,")
    assert len(uri) > 100


# ------------------------------------------------------------------
# 16 & 17. Intentional repeated inspections vs Streamlit rerun duplicate prevention
# ------------------------------------------------------------------
def test_16_17_repeat_inspections_vs_rerun_dedup(isolated_env):
    _, _, insp_repo, _ = isolated_env
    base = {
        "inspection_id": "INS-V3-001",
        "run_fingerprint": "fp-same-rerun",
        "profile_name": "Board A",
        "profile_revision": "R1",
        "operator_name": "Op1",
        "inspection_mode": MODE_COMPONENT_ONLY,
        "overall_status": STATUS_PASS,
        "component_status": STATUS_PASS,
        "circuit_status": "NOT_RUN",
        "verdict_reason": "Matched",
        "images_correspondence_confirmed": None,
        "inventory_items": [],
        "defects": [],
    }
    # 17: Duplicate rerun with same fingerprint -> ignored
    insp_repo.save_inspection(base)
    insp_repo.save_inspection({**base, "inspection_id": "INS-V3-001-DUP"})
    assert len(insp_repo.list_inspections()) == 1

    # 16: Intentional second click -> new ID and new fingerprint -> persisted independently
    insp_repo.save_inspection({**base, "inspection_id": "INS-V3-002", "run_fingerprint": "fp-click-2"})
    assert len(insp_repo.list_inspections()) == 2


# ------------------------------------------------------------------
# 18. Combined inspection WITHOUT image correspondence confirmation
# ------------------------------------------------------------------
def test_18_combined_unconfirmed_correspondence_withholds_board_verdict():
    checker = InventoryChecker()
    engine = DecisionEngine()
    expected = [{"class_name": "resistor", "expected_qty": 10, "is_included": True, "notes": ""}]
    inv = checker.compare(expected, {"resistor": 10})
    # Even with defects on CH-02, unconfirmed correspondence MUST NOT emit board-level FAIL or PASS
    res_def = engine.evaluate_overall(
        MODE_COMBINED,
        _ok_comp_result({"resistor": 10}),
        _ok_circ_result([{"id": "DEF_01", "class_id": 0, "class_name": "open", "confidence": 0.9}]),
        inv,
        True,
        images_correspondence_confirmed=False,
    )
    assert res_def["overall_status"] == STATUS_INCOMPLETE
    assert res_def["component_status"] == STATUS_PASS
    assert res_def["circuit_status"] == STATUS_FAIL
    assert "not confirmed to belong to the same physical PCB" in res_def["reason"]

    # Even with both channels PASS, unconfirmed correspondence -> INCOMPLETE
    res_pass = engine.evaluate_overall(
        MODE_COMBINED,
        _ok_comp_result({"resistor": 10}),
        _ok_circ_result([]),
        inv,
        True,
        images_correspondence_confirmed=False,
    )
    assert res_pass["overall_status"] == STATUS_INCOMPLETE
    assert res_pass["component_status"] == STATUS_PASS
    assert res_pass["circuit_status"] == STATUS_PASS


# ------------------------------------------------------------------
# 19. Dashboard status count reconciliation across ALL statuses
# ------------------------------------------------------------------
def test_19_dashboard_status_count_reconciliation(isolated_env):
    _, _, insp_repo, _ = isolated_env
    statuses = [
        STATUS_PASS,
        STATUS_FAIL,
        STATUS_REVIEW_REQUIRED,
        STATUS_INCOMPLETE,
        "ERROR",
        STATUS_DETECTION_ONLY,
        STATUS_INCOMPLETE,
    ]
    for i, st_val in enumerate(statuses):
        insp_repo.save_inspection(
            {
                "inspection_id": f"INS-REC-{i}",
                "run_fingerprint": f"fp-rec-{i}",
                "profile_name": "ReconBoard" if st_val != STATUS_DETECTION_ONLY else "",
                "profile_revision": "R1" if st_val != STATUS_DETECTION_ONLY else "",
                "operator_name": "Op1",
                "inspection_mode": MODE_COMBINED if st_val == STATUS_INCOMPLETE else MODE_COMPONENT_ONLY,
                "overall_status": st_val,
                "component_status": st_val,
                "circuit_status": "NOT_RUN",
                "verdict_reason": f"Test {st_val}",
                "images_correspondence_confirmed": False if st_val == STATUS_INCOMPLETE else None,
            }
        )

    summary = insp_repo.get_dashboard_summary()
    assert summary["total"] == 7
    reconciled = (
        summary["passed"]
        + summary["failed"]
        + summary["review_required"]
        + summary["incomplete"]
        + summary["errors"]
        + summary["detection_only"]
    )
    assert reconciled == summary["total"]
    assert summary["incomplete"] == 2
    assert summary["detection_only"] == 1

    # Filtered analytics check
    filtered = insp_repo.get_dashboard_summary(status_filter=STATUS_INCOMPLETE)
    assert filtered["total"] == 2
    assert filtered["incomplete"] == 2

    mode_filtered = insp_repo.get_dashboard_summary(mode_filter=MODE_COMBINED)
    assert mode_filtered["total"] == 2


# ------------------------------------------------------------------
# 20. Historical report generation after profile edit preserves snapshot
# ------------------------------------------------------------------
def test_20_historical_report_preserved_after_profile_edit(isolated_env):
    _, profile_repo, insp_repo, _ = isolated_env
    prof = profile_repo.create_profile(
        name="SnapshotBoard",
        model="V3",
        revision="R1",
        description="Initial",
        reference_method="manual",
        defect_model_name=None,
        components=[{"class_name": "resistor", "expected_qty": 10, "is_included": True, "notes": ""}],
        approved=True,
        approved_by="Op1",
    )
    record = {
        "inspection_id": "INS-SNAP-01",
        "run_fingerprint": "fp-snap-01",
        "profile_id": prof["profile_id"],
        "profile_name": prof["name"],
        "profile_model": prof["model"],
        "profile_revision": prof["revision"],
        "reference_method": "manual",
        "operator_name": "Op1",
        "inspection_mode": MODE_COMBINED,
        "images_correspondence_confirmed": False,
        "expected_total": 10,
        "detected_total": 8,
        "matched_total": 8,
        "missing_total": 2,
        "defect_count": 0,
        "confidence_threshold": 0.25,
        "iou_threshold": 0.45,
        "processing_time_sec": 0.12,
        "component_status": STATUS_REVIEW_REQUIRED,
        "circuit_status": STATUS_PASS,
        "overall_status": STATUS_INCOMPLETE,
        "verdict_reason": "Unconfirmed correspondence test",
        "inventory_items": [
            {
                "class_name": "resistor",
                "expected_qty": 10,
                "detected_qty": 8,
                "matched_qty": 8,
                "missing_qty": 2,
                "is_included": True,
                "is_configured": True,
                "item_status": "MISSING",
                "notes": "",
            }
        ],
        "defects": [],
        "reference_snapshot": {"components": [{"class_name": "resistor", "expected_qty": 10}]},
    }
    insp_repo.save_inspection(record)

    # Now edit the profile to 99 resistors
    profile_repo.update_profile(
        profile_id=prof["profile_id"],
        name="SnapshotBoard-Edited",
        revision="R1",
        components=[{"class_name": "resistor", "expected_qty": 99, "is_included": True, "notes": ""}],
        approved=True,
        approved_by="Op1",
    )

    loaded = insp_repo.get_inspection("INS-SNAP-01")
    assert loaded["profile_name"] == "SnapshotBoard"
    assert loaded["expected_total"] == 10
    assert loaded["images_correspondence_confirmed"] == 0

    # Export all 4 formats and verify contents reflect snapshot (10, not 99) + correspondence
    json_bytes = ReportExporterFactory.get_exporter("json").export_bytes(loaded)
    payload = json.loads(json_bytes.decode("utf-8"))
    assert payload["metadata"]["profile_name"] == "SnapshotBoard"
    assert payload["metadata"]["images_correspondence_confirmed"] == "Not Confirmed (Independent)"
    assert payload["metadata"]["expected_total"] == 10
    assert payload["inventory_comparison"][0]["missing_qty"] == 2

    xlsx_bytes = ReportExporterFactory.get_exporter("xlsx").export_bytes(loaded)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert "Summary" in wb.sheetnames and "Inventory Comparison" in wb.sheetnames
    inv_sheet = wb["Inventory Comparison"]
    assert inv_sheet.cell(row=2, column=2).value == 10

    csv_text = ReportExporterFactory.get_exporter("csv").export_bytes(loaded).decode("utf-8")
    assert "SnapshotBoard" in csv_text and "resistor" in csv_text

    pdf_bytes = ReportExporterFactory.get_exporter("pdf").export_bytes(loaded)
    assert pdf_bytes.startswith(b"%PDF")


# ------------------------------------------------------------------
# 21. Real YOLO inference sanity check (Component_best.pt & DeepPCB.pt)
# ------------------------------------------------------------------
@pytest.mark.skipif(not (ARDUINO_SAMPLE.exists() and DEEPPCB_SAMPLE.exists()), reason="Sample images missing")
def test_21_real_yolo_inference_baseline():
    mm = ModelManager()
    comp_model = mm.get_component_model()
    def_model = mm.get_defect_model_by_name("DeepPCB")

    comp_res = run_component_inspection(
        uploaded_image=Image.open(ARDUINO_SAMPLE).convert("RGB"),
        component_model=comp_model,
        conf_slider=0.25,
        iou_slider=0.45,
        active_template={"board_name": "Arduino Uno", "components": []},
        position_tolerance_slider=1.5,
        validate_image=False,
    )
    assert comp_res["success"] is True
    assert comp_res["component_statistics"]["total_detected"] > 0

    circ_res = run_circuit_inspection(
        uploaded_image=Image.open(DEEPPCB_SAMPLE).convert("RGB"),
        defect_model=def_model,
        conf_slider=0.25,
        iou_slider=0.45,
        defect_mode=False,
        validate_image=False,
        allow_simulated_fallback=False,
    )
    assert circ_res["success"] is True
    assert len(circ_res["defects"]) > 0


# ------------------------------------------------------------------
# 22. Backward-compatible SQLite migration from V2 schema (without correspondence col)
# ------------------------------------------------------------------
def test_22_backward_compatible_v2_to_v3_migration():
    import sqlite3

    run_dir = TMP_ROOT / f"mig_{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True, exist_ok=True)
    db_path = run_dir / "v2_legacy.db"
    try:
        # Simulate V2 schema missing images_correspondence_confirmed
        conn = sqlite3.connect(db_path)
        conn.execute(
            """
            CREATE TABLE inspections (
                inspection_id TEXT PRIMARY KEY,
                run_fingerprint TEXT UNIQUE,
                profile_id TEXT,
                profile_name_snapshot TEXT DEFAULT '',
                profile_model_snapshot TEXT DEFAULT '',
                profile_revision_snapshot TEXT DEFAULT '',
                reference_method_snapshot TEXT DEFAULT 'none',
                operator_name TEXT DEFAULT '',
                inspection_mode TEXT NOT NULL,
                component_model_name TEXT,
                component_model_path TEXT,
                defect_model_name TEXT,
                defect_model_path TEXT,
                inference_device TEXT DEFAULT 'unknown',
                confidence_threshold REAL DEFAULT 0.25,
                iou_threshold REAL DEFAULT 0.45,
                expected_total INTEGER,
                detected_total INTEGER,
                matched_total INTEGER,
                missing_total INTEGER,
                extra_total INTEGER,
                defect_count INTEGER,
                avg_confidence REAL,
                processing_time_sec REAL DEFAULT 0.0,
                component_status TEXT NOT NULL,
                circuit_status TEXT NOT NULL,
                overall_status TEXT NOT NULL,
                verdict_reason TEXT DEFAULT '',
                comp_image_name TEXT,
                circ_image_name TEXT,
                comp_annotated_path TEXT,
                circ_annotated_path TEXT,
                reference_snapshot_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT INTO inspections (inspection_id, inspection_mode, component_status, circuit_status, overall_status, created_at) "
            "VALUES ('INS-OLD-1', 'component_only', 'PASS', 'NOT_RUN', 'PASS', '2026-12-29 10:00:00')"
        )
        conn.commit()
        conn.close()

        db = DatabaseManager(db_path=db_path)
        repo = InspectionRepository(db, images_dir=run_dir / "imgs")
        old_rec = repo.get_inspection("INS-OLD-1")
        assert old_rec is not None
        assert old_rec["overall_status"] == "PASS"
        assert old_rec["images_correspondence_confirmed"] is None
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)
