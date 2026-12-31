"""V3.1.1 stabilization regression tests: DEF-01 (NO MINIMUM), DEF-03, GPU recovery."""
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import openpyxl
import pytest
from PIL import Image

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from src.ai import runtime
from src.ai.model_manager import ModelManager
from src.database.database_manager import DatabaseManager
from src.database.inspection_repository import InspectionRepository
from src.inspection.decision_engine import DecisionEngine
from src.inspection.inspection_engine import InspectionEngine
from src.inspection.inventory_checker import InventoryChecker
from src.utils.constants import (
    APP_VERSION,
    MODE_COMPONENT_ONLY,
    STATUS_INCOMPLETE,
    STATUS_PASS,
    STATUS_REVIEW_REQUIRED,
)
from src.utils.report_exporter import ReportExporterFactory


def _ok_comp(counts: dict):
    return {
        "success": True,
        "detected_counts": counts,
        "component_statistics": {
            "total_detected": sum(counts.values()),
            "unique_types_count": len(counts),
            "avg_confidence": 0.7 if counts else 0.0,
        },
    }


def test_app_version_is_3_1_1():
    assert APP_VERSION == "3.1.1"


def test_def01_no_minimum_status_priority_and_distinct_states():
    checker = InventoryChecker()
    engine = DecisionEngine()
    expected = [
        {"class_name": "resistor", "expected_qty": 5, "is_included": True},
        {"class_name": "capacitor", "expected_qty": 4, "is_included": True},
        {"class_name": "battery", "expected_qty": 0, "is_included": True},
        {"class_name": "buzzer", "expected_qty": 0, "is_included": True},
        {"class_name": "pads", "expected_qty": 0, "is_included": False},
        {"class_name": "fuse", "expected_qty": None, "is_included": True},
    ]
    detected = {"resistor": 7, "capacitor": 2, "battery": 0, "buzzer": 3, "pads": 2, "fuse": 1}
    res = checker.compare(expected, detected)
    by_name = {r["class_name"]: r for r in res["items"]}

    # Priority 1: Excluded (even when expected_qty == 0)
    assert by_name["pads"]["item_status"] == "EXCLUDED"
    assert by_name["pads"]["missing_qty"] == 0
    # Priority 2: Unconfigured
    assert by_name["fuse"]["item_status"] == "UNCONFIGURED"
    assert by_name["fuse"]["missing_qty"] == 0
    # Priority 3: Included expected_qty == 0 -> NO MINIMUM (0 detected AND positive detected)
    assert by_name["battery"]["item_status"] == "NO MINIMUM"
    assert by_name["battery"]["missing_qty"] == 0
    assert by_name["buzzer"]["item_status"] == "NO MINIMUM"
    assert by_name["buzzer"]["detected_qty"] == 3
    assert by_name["buzzer"]["missing_qty"] == 0
    # Priority 4: Positive expected with shortage -> MISSING
    assert by_name["capacitor"]["item_status"] == "MISSING"
    assert by_name["capacitor"]["missing_qty"] == 2
    # Priority 5: Positive expected satisfied above minimum -> REQUIREMENT MET
    assert by_name["resistor"]["item_status"] == "REQUIREMENT MET"
    assert by_name["resistor"]["detected_qty"] == 7
    assert by_name["resistor"]["missing_qty"] == 0
    # No extra fields reintroduced
    assert "extra_total" not in res
    assert all("extra_qty" not in r for r in res["items"])
    # Overall decision is REVIEW REQUIRED due to missing capacitors only
    verdict = engine.evaluate_overall(MODE_COMPONENT_ONLY, _ok_comp(detected), None, res, True)
    assert verdict["overall_status"] == STATUS_REVIEW_REQUIRED


def test_def01_all_zero_inventory_cannot_pass():
    checker = InventoryChecker()
    engine = DecisionEngine()
    expected = [{"class_name": "battery", "expected_qty": 0, "is_included": True}]
    res = checker.compare(expected, {"battery": 2})
    assert res["items"][0]["item_status"] == "NO MINIMUM"
    verdict = engine.evaluate_overall(MODE_COMPONENT_ONLY, _ok_comp({"battery": 2}), None, res, True)
    assert verdict["overall_status"] == STATUS_INCOMPLETE


def test_def01_report_exports_preserve_no_minimum(tmp_path):
    checker = InventoryChecker()
    inv = checker.compare(
        [
            {"class_name": "resistor", "expected_qty": 2, "is_included": True},
            {"class_name": "battery", "expected_qty": 0, "is_included": True},
        ],
        {"resistor": 3, "battery": 1},
    )
    record = {
        "inspection_id": "INS-V311-NOMIN",
        "run_fingerprint": "fp-v311-nomin",
        "profile_name": "NoMinBoard",
        "profile_revision": "R1",
        "operator_name": "QA",
        "inspection_mode": MODE_COMPONENT_ONLY,
        "expected_total": inv["expected_total"],
        "detected_total": inv["detected_total"],
        "matched_total": inv["matched_total"],
        "missing_total": inv["missing_total"],
        "component_status": STATUS_PASS,
        "circuit_status": "NOT_RUN",
        "overall_status": STATUS_PASS,
        "verdict_reason": "All configured minimum component quantities are satisfied.",
        "inventory_items": inv["items"],
        "defects": [],
    }
    db = DatabaseManager(tmp_path / "nomin.db")
    repo = InspectionRepository(db, tmp_path / "imgs")
    repo.save_inspection(record)
    loaded = repo.get_inspection("INS-V311-NOMIN")
    status_map = {r["class_name"]: r["item_status"] for r in loaded["inventory_items"]}
    assert status_map == {"battery": "NO MINIMUM", "resistor": "REQUIREMENT MET"}

    xlsx = ReportExporterFactory.get_exporter("xlsx").export_bytes(loaded)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx))
    ws = wb["Inventory Comparison"]
    sheet_statuses = {ws.cell(r, 1).value: ws.cell(r, 8).value for r in range(2, ws.max_row + 1)}
    assert sheet_statuses == {"battery": "NO MINIMUM", "resistor": "REQUIREMENT MET"}

    js = json.loads(ReportExporterFactory.get_exporter("json").export_bytes(loaded))
    json_statuses = {r["class_name"]: r["item_status"] for r in js["inventory_comparison"]}
    assert json_statuses == {"battery": "NO MINIMUM", "resistor": "REQUIREMENT MET"}
    assert "extra_total" not in js["metadata"]

    csv_txt = ReportExporterFactory.get_exporter("csv").export_bytes(loaded).decode("utf-8")
    assert "NO MINIMUM" in csv_txt and "REQUIREMENT MET" in csv_txt

    pdf_bytes = ReportExporterFactory.get_exporter("pdf").export_bytes(loaded)
    assert pdf_bytes.startswith(b"%PDF")


def test_def01_historical_status_preserved_in_db(tmp_path):
    db = DatabaseManager(tmp_path / "hist.db")
    repo = InspectionRepository(db, tmp_path / "imgs")
    repo.save_inspection(
        {
            "inspection_id": "INS-OLD-MET",
            "run_fingerprint": "fp-old-met",
            "inspection_mode": MODE_COMPONENT_ONLY,
            "overall_status": STATUS_PASS,
            "inventory_items": [
                {
                    "class_name": "battery",
                    "expected_qty": 0,
                    "detected_qty": 0,
                    "matched_qty": 0,
                    "missing_qty": 0,
                    "is_included": True,
                    "is_configured": True,
                    "item_status": "REQUIREMENT MET",
                    "notes": "legacy row",
                }
            ],
        }
    )
    loaded = repo.get_inspection("INS-OLD-MET")
    assert loaded["inventory_items"][0]["item_status"] == "REQUIREMENT MET"


def test_def03_inspection_engine_imports_and_runs_without_stray_annotation():
    src_text = (APP_ROOT / "src" / "inspection" / "inspection_engine.py").read_text(encoding="utf-8")
    assert "Definition_File_Init" not in src_text
    eng = InspectionEngine()
    out = eng.inspect_board(
        template={"template_name": "T", "components": [], "board_dimensions": {"width_mm": 50, "height_mm": 50}},
        detected_components=[],
        position_tolerance=1.5,
        precalculated_cracks=[],
    )
    assert out["status"] == STATUS_PASS


def test_gpu_fallback_then_subsequent_cuda_request_recovers(monkeypatch):
    monkeypatch.setattr(runtime.torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(runtime.torch.cuda, "synchronize", lambda *_a, **_kw: None)

    model = Mock()
    model._aoi_request = "CUDA"
    cpu_res = [SimpleNamespace(boxes=SimpleNamespace(data=SimpleNamespace(device="cpu")))]
    cuda_res = [SimpleNamespace(boxes=SimpleNamespace(data=SimpleNamespace(device="cuda:0")))]

    # First call: OOM on cuda:0 -> fallback to cpu; Second call: succeeds on cuda:0 again!
    model.predict.side_effect = [RuntimeError("CUDA out of memory"), cpu_res, cuda_res]

    runtime.predict(model, imgsz=640)
    assert model._aoi_run["device"] == "cpu"
    assert "out of memory" in model._aoi_run["fallback"].lower()
    assert model.predictor is None
    assert model.to.called

    runtime.predict(model, imgsz=640)
    assert model._aoi_run["device"] == "cuda:0"
    assert model._aoi_run["fallback"] == ""
    assert [c.kwargs["device"] for c in model.predict.call_args_list] == ["cuda:0", "cpu", "cuda:0"]


def test_device_cache_keys_isolate_requests_and_do_not_report_requested_as_actual(monkeypatch):
    cache = {}
    monkeypatch.setattr(ModelManager, "_get_cache", lambda self: cache)
    fake_model_cpu = SimpleNamespace(names={}, _aoi_request="CPU", _aoi_run=None)
    fake_model_auto = SimpleNamespace(names={}, _aoi_request="Auto", _aoi_run=None)
    seq = iter([fake_model_cpu, fake_model_auto])
    monkeypatch.setattr("src.ai.model_manager.YOLO", lambda _p: next(seq))

    mm_cpu = ModelManager("CPU")
    mm_auto = ModelManager("Auto")
    # Load without running inference -> actual_device must remain None!
    m1 = mm_cpu.get_component_model()
    assert mm_cpu.get_system_device_info()["actual_device"] is None
    m2 = mm_auto.get_component_model()
    assert m1 is not m2
    assert mm_auto.get_system_device_info()["actual_device"] is None


def test_dashboard_and_html_escaping_safety(tmp_path):
    """Verify special chars and harmless HTML-like text render escaped across custom HTML views."""
    from streamlit.testing.v1 import AppTest
    import src.database.database_manager as dm
    import src.database.profile_repository as pr
    import src.database.inspection_repository as ir

    db_path = tmp_path / "xss_test.db"
    refs_dir = tmp_path / "refs"
    imgs_dir = tmp_path / "imgs"
    db = DatabaseManager(db_path=db_path)
    p_repo = pr.ProfileRepository(db, reference_images_dir=refs_dir)
    i_repo = ir.InspectionRepository(db, images_dir=imgs_dir)

    raw_name = 'Board & <b>Tag</b> "Q"'
    raw_rev = "R<1>'&\""
    raw_op = "Op <i>User</i> & Co"
    prof = p_repo.create_profile(
        name=raw_name,
        model="M",
        revision=raw_rev,
        description="",
        reference_method="manual",
        defect_model_name=None,
        components=[{"class_name": "resistor", "expected_qty": 1, "is_included": True}],
        approved=True,
        approved_by=raw_op,
    )
    i_repo.save_inspection(
        {
            "inspection_id": 'INS-<X>&"1"',
            "run_fingerprint": "fp-html-escape-1",
            "profile_id": prof["profile_id"],
            "profile_name": raw_name,
            "profile_revision": raw_rev,
            "operator_name": raw_op,
            "inspection_mode": MODE_COMPONENT_ONLY,
            "expected_total": 1,
            "detected_total": 1,
            "matched_total": 1,
            "missing_total": 0,
            "component_status": STATUS_PASS,
            "circuit_status": "NOT_RUN",
            "overall_status": STATUS_PASS,
            "verdict_reason": "OK",
            "inventory_items": [],
            "defects": [],
        }
    )

    import streamlit as st
    from unittest.mock import patch
    st.cache_resource.clear()
    try:
        with patch.object(dm, "DEFAULT_DB_PATH", db_path), \
             patch.object(pr, "REFERENCE_IMAGES_DIR", refs_dir), \
             patch.object(ir, "INSPECTION_IMAGES_DIR", imgs_dir):
            app = AppTest.from_file(str(APP_ROOT / "src" / "app" / "main.py"), default_timeout=60).run()
            assert not app.exception
            # Dashboard custom HTML Recent Inspections table
            app.button(key="nav_btn_dashboard").click().run()
            assert not app.exception
            dash_html = "\n".join(m.value for m in app.markdown)
            assert "<b>Tag</b>" not in dash_html
            assert "&lt;b&gt;Tag&lt;/b&gt;" in dash_html
            assert "&lt;X&gt;" in dash_html
            assert "R&lt;1&gt;" in dash_html
            # PCB Profiles detail heading
            app.button(key="nav_btn_pcb_profiles").click().run()
            assert not app.exception
            prof_html = "\n".join(m.value for m in app.markdown)
            assert "<b>Tag</b>" not in prof_html
            assert "&lt;b&gt;Tag&lt;/b&gt;" in prof_html
            # Inspection History operator metadata
            app.button(key="nav_btn_inspection_history").click().run()
            assert not app.exception
            hist_html = "\n".join(m.value for m in app.markdown)
            assert "<i>User</i>" not in hist_html
            assert "&lt;i&gt;User&lt;/i&gt;" in hist_html
    finally:
        st.cache_resource.clear()
