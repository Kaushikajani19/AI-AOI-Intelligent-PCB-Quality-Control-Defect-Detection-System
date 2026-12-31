"""V3.1 controlled decision, persistence and device regressions."""
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

from src.ai import runtime
from src.ai.model_manager import ModelManager
from src.app.pages.pcb_profiles import compute_golden_reference_fingerprint
from src.database.database_manager import DatabaseManager
from src.database.inspection_repository import InspectionRepository
from src.inspection.inventory_checker import InventoryChecker
from src.inspection.decision_engine import DecisionEngine


def inventory(n):
    return InventoryChecker().compare([dict(class_name="ic", expected_qty=n)], {"ic": 1})


OK = {"success": True, "component_statistics": {"total_detected": 1}}
ERR = {"success": False}
CLEAN = {"success": True, "defects": []}
FAULT = {"success": True, "defects": [{"id": "D1"}]}


@pytest.mark.parametrize("confirmation", [True, False, None])
@pytest.mark.parametrize("circuit", [CLEAN, FAULT, ERR, None])
@pytest.mark.parametrize("component,reference,approved,expected", [
    (OK, inventory(1), True, ["PASS", "FAIL", "INCOMPLETE", "INCOMPLETE"]),
    (OK, inventory(2), True, ["REVIEW REQUIRED", "FAIL", "INCOMPLETE", "INCOMPLETE"]),
    (OK, inventory(0), True, ["INCOMPLETE", "FAIL", "INCOMPLETE", "INCOMPLETE"]),
    (OK, inventory(None), True, ["INCOMPLETE", "FAIL", "INCOMPLETE", "INCOMPLETE"]),
    (OK, None, False, ["DETECTION ONLY", "FAIL", "INCOMPLETE", "INCOMPLETE"]),
    (ERR, None, True, ["INCOMPLETE", "FAIL", "ERROR", "ERROR"]),
    (None, None, True, ["INCOMPLETE", "FAIL", "ERROR", "READY"]),
])
def test_matrix(component, reference, approved, expected, circuit, confirmation):
    engine = DecisionEngine()
    verdict = engine.evaluate_overall("combined", component, circuit, reference, approved, confirmation)
    status = expected[[CLEAN, FAULT, ERR, None].index(circuit)]
    if not confirmation and status not in ("READY", "ERROR"):
        status = "INCOMPLETE"
    assert verdict["overall_status"] == status
    assert verdict["component_status"] == engine.evaluate_component_channel(component, reference, approved)["status"]
    assert verdict["circuit_status"] == engine.evaluate_circuit_channel(circuit)["status"]


def test_omitted_confirmation():
    assert DecisionEngine().evaluate_overall("combined", OK, CLEAN, inventory(1), True)["overall_status"] == "INCOMPLETE"


@pytest.mark.parametrize("bad", [True, -1, 1.5, "1"])
def test_invalid_quantities(bad):
    with pytest.raises(ValueError):
        inventory(bad)
    with pytest.raises(ValueError):
        InventoryChecker().compare([], {"ic": bad})


def test_invalid_success():
    engine = DecisionEngine()
    for invalid in ({"success": True}, {"success": "false", "defects": []}, [], {"success": True, "defects": {}}):
        assert engine.evaluate_circuit_channel(invalid)["status"] == "ERROR"
        assert engine.evaluate_component_channel(invalid, inventory(1), True)["status"] == "ERROR"
    assert engine.evaluate_component_channel(OK, dict(inventory(2), missing_total=0), True)["status"] == "ERROR"
    assert engine.evaluate_circuit_channel(CLEAN)["status"] == "PASS"
    zero = dict(OK, component_statistics={"total_detected": 0})
    assert engine.evaluate_component_channel(zero, inventory(0), True)["status"] == "INCOMPLETE"


def test_storage(tmp_path):
    path = tmp_path / "audit.db"
    images = tmp_path / "images"
    db = DatabaseManager(path)
    repo = InspectionRepository(db, images)
    record = dict(inspection_id="one", run_fingerprint="run1", inspection_mode="combined",
                  images_correspondence_confirmed=True, comp_annotated_image=Image.new("RGB", (3, 4)))
    for invalid in (dict(profile_id="invalid"), dict(inventory_items=[{"class_name": None}])):
        with pytest.raises(sqlite3.IntegrityError):
            repo.save_inspection(dict(record, **invalid))
        assert not repo.list_inspections() and not list(images.iterdir())
    assert repo.save_inspection(record) == "one"
    assert repo.save_inspection(dict(record, inspection_id="two")) == "one"
    with pytest.raises(ValueError):
        repo.save_inspection(dict(record, run_fingerprint="other"))
    for value in [False, None]:
        repo.save_inspection(dict(record, inspection_id=str(value), run_fingerprint=str(value),
                                  images_correspondence_confirmed=value))
    for _ in range(2):
        db = DatabaseManager(path)
        repo = InspectionRepository(db, images)
        assert len(repo.list_inspections()) == 3
        for key, value in [("one", 1), ("False", 0), ("None", None)]:
            assert repo.get_inspection(key)["images_correspondence_confirmed"] == value
        with db.connection() as conn:
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()


def test_device_fallback(monkeypatch):
    monkeypatch.setattr(runtime.torch.cuda, "is_available", lambda: False)
    assert runtime.resolve_device("CUDA")[0] == "cpu"
    monkeypatch.setattr(runtime.torch.cuda, "is_available", lambda: True)
    model = Mock()
    result = SimpleNamespace(boxes=SimpleNamespace(data=SimpleNamespace(device="cpu")))
    model.predict.side_effect = [RuntimeError("CUDA out of memory"), [result]]
    runtime.predict(model)
    assert [call.kwargs["device"] for call in model.predict.call_args_list] == ["cuda:0", "cpu"]
    assert "out of memory" in model._aoi_run["fallback"]
    model.predict.side_effect = RuntimeError("bad tensor")
    with pytest.raises(RuntimeError, match="bad tensor"):
        runtime.predict(model)
    assert model._aoi_run is None


def test_identity(tmp_path, monkeypatch):
    weights = tmp_path / "fake.pt"
    weights.write_bytes(b"a")
    cache = {}
    monkeypatch.setattr(ModelManager, "_get_cache", lambda self: cache)
    monkeypatch.setattr("src.ai.model_manager.YOLO", lambda path: SimpleNamespace(names={}))
    def load(request):
        return ModelManager(request)._load_and_cache("fixture", str(weights), "test")
    first = load("CPU")
    assert first is load("CPU")
    second = load("Auto")
    assert first is not second
    weights.write_bytes(b"abc")
    assert second is not load("Auto")
    sig = compute_golden_reference_fingerprint
    assert len({sig(b"ab", .25, .45, {"device_request": device}) for device in ("Auto","CPU")}) == 2
    assert sig(b"ab", .25, .45) != sig(b"ba", .25, .45)


def test_revision_needs_review(tmp_path):
    from src.database.profile_repository import ProfileRepository

    profiles = ProfileRepository(DatabaseManager(tmp_path / "profiles.db"), tmp_path / "refs")
    original = profiles.create_profile(name="Fixture", revision="A", reference_method="manual",
        components=[dict(class_name="ic", expected_qty=1)], approved=True)
    pid = original["profile_id"]
    assert profiles.duplicate_profile(pid, "B")["approval_status"] == "draft"
    edited = profiles.update_profile(pid, components=[dict(class_name="ic", expected_qty=2)])
    assert edited["approval_status"] == "draft"
    assert edited["approved_at"] is None


def test_startup(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    import src.database.database_manager as dm
    import src.database.profile_repository as profiles
    import src.database.inspection_repository as inspections

    monkeypatch.setattr(dm, "DEFAULT_DB_PATH", tmp_path / "smoke.db")
    monkeypatch.setattr(profiles, "REFERENCE_IMAGES_DIR", tmp_path / "refs")
    monkeypatch.setattr(inspections, "INSPECTION_IMAGES_DIR", tmp_path / "images")
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "src/app/main.py"), default_timeout=60).run()
    assert not app.exception and (tmp_path / "smoke.db").is_file()
    assert any("New Inspection" in item.value for item in app.markdown)
    app.button(key="nav_btn_dashboard").click().run()
    assert not app.exception and any("Dashboard" in item.value for item in app.markdown)


def test_inconsistent_inventory():
    engine = DecisionEngine()
    for forged in (dict(inventory(1), matched_total=2, expected_total=2),
                   dict(inventory(1), items=[{"expected_qty": 1, "detected_qty": 1}])):
        assert engine.evaluate_component_channel(OK, forged, True)["status"] == "ERROR"
    with pytest.raises(ValueError):
        InventoryChecker().compare([dict(class_name="ic", expected_qty=1)] * 2, {"ic": 1})


@pytest.mark.parametrize("expected,actual,missing,status", [
    (10, 10, 0, "PASS"), (10, 8, 2, "REVIEW REQUIRED"), (10, 15, 0, "PASS"),
    (20, 18, 2, "REVIEW REQUIRED"), (20, 25, 0, "PASS"), (20, 20, 0, "PASS"),
    (10, 0, 10, "REVIEW REQUIRED"), (0, 3, 0, "INCOMPLETE"),
])
def test_minimum(expected, actual, missing, status):
    inv = InventoryChecker().compare([dict(class_name="resistor", expected_qty=expected)], {"resistor": actual})
    assert inv["detected_total"] == actual and inv["missing_total"] == missing
    assert inv["matched_total"] == min(expected, actual)
    assert "extra_total" not in inv and "extra_qty" not in inv["items"][0]
    result = dict(success=True, component_statistics=dict(total_detected=actual))
    assert DecisionEngine().evaluate_component_channel(result, inv, True)["status"] == status


@pytest.mark.parametrize("n,included", [(0, True), (None, True), (7, False)])
def test_neutral_detection(n, included):
    ref = [dict(class_name="ic", expected_qty=1), dict(class_name="led", expected_qty=n, is_included=included)]
    inv = InventoryChecker().compare(ref, {"ic": 1, "led": 3, "unknown": 5})
    assert inv["expected_total"] == inv["matched_total"] == 1 and inv["detected_total"] == 9
    result = dict(success=True, component_statistics=dict(total_detected=9))
    assert DecisionEngine().evaluate_component_channel(result, inv, True)["status"] == "PASS"


def test_shortfall_per_class():
    inv = InventoryChecker().compare([dict(class_name="resistor", expected_qty=10),
                                      dict(class_name="capacitor", expected_qty=5)], {"resistor": 8, "capacitor": 7})
    assert inv["expected_total"] == inv["detected_total"] == 15
    assert inv["matched_total"] == 13 and inv["missing_total"] == 2
    assert [r["class_name"] for r in inv["missing_classes"]] == ["resistor"]


def test_legacy_v3_policy(tmp_path):
    import json
    from src.database.profile_repository import ProfileRepository
    from src.utils.constants import VERIFICATION_POLICY, LEGACY_POLICY
    from src.utils.report_exporter import ReportExporterFactory

    path = tmp_path / "v3.db"
    db = DatabaseManager(path)
    profiles = ProfileRepository(db, tmp_path / "refs")
    entries = [dict(class_name="ic", expected_qty=0)]
    with pytest.raises(ValueError):
        profiles.create_profile("Zero", "A", "manual", entries, approved=True)
    pid = profiles.create_profile("Zero", "A", "manual", entries)["profile_id"]
    with pytest.raises(ValueError):
        profiles.update_profile(pid, approved=True)
    with db.connection() as conn:
        # Reconstruct the previous schema in this isolated fixture only.
        conn.execute("ALTER TABLE inspections DROP COLUMN verification_policy")
        conn.execute("ALTER TABLE inspections DROP COLUMN runtime_json")
        conn.execute("ALTER TABLE inspections ADD COLUMN extra_total INTEGER")
        conn.execute("ALTER TABLE inspection_component_results ADD COLUMN extra_qty INTEGER NOT NULL DEFAULT 0")
        conn.execute("ALTER TABLE inspection_component_results ADD COLUMN difference INTEGER")
        conn.execute("UPDATE pcb_profiles SET approval_status='approved' WHERE profile_id=?", (pid,))
        conn.execute("""INSERT INTO inspections
            (inspection_id, inspection_mode, confidence_threshold, iou_threshold, component_status,
             circuit_status, overall_status, created_at, extra_total, verdict_reason)
            VALUES ('OLD','component_only',0.25,0.45,'REVIEW REQUIRED','NOT_RUN','REVIEW REQUIRED',
                    '2026-01-01',2,'2 suspected extra')""")
        conn.execute("""INSERT INTO inspection_component_results
            (inspection_id,class_name,expected_qty,detected_qty,extra_qty,difference,item_status)
            VALUES ('OLD','ic',1,3,2,2,'EXTRA')""")
    for _ in range(2):
        db = DatabaseManager(path)
        repo = InspectionRepository(db, tmp_path / "images")
        old = repo.get_inspection("OLD")
        assert old["verification_policy"] == LEGACY_POLICY
        assert old["overall_status"] == "REVIEW REQUIRED" and old["verdict_reason"] == "2 suspected extra"
        meta = json.loads(ReportExporterFactory.get_exporter("json").export_bytes(old))["metadata"]
        assert meta["verification_policy"] == LEGACY_POLICY and meta["overall_status"] == "REVIEW REQUIRED"
        profile = ProfileRepository(db, tmp_path / "refs").get_profile(pid)
        assert profile["approval_status"] == "approved" and profile["configured_class_count"] == 0
        assert profile["components"][0]["expected_qty"] == 0
        with db.connection() as conn:
            assert tuple(conn.execute("SELECT verification_policy, extra_total FROM inspections WHERE inspection_id='OLD'").fetchone()) == (None, 2)
            assert tuple(conn.execute("SELECT extra_qty,difference FROM inspection_component_results WHERE inspection_id='OLD'").fetchone()) == (2, 2)
    repo.save_inspection(dict(inspection_id="NEW", inspection_mode="component_only", overall_status="PASS",
                              runtime={"requested": "CPU"}, inventory_items=inventory(1)["items"]))
    new = InspectionRepository(DatabaseManager(path), tmp_path / "images").get_inspection("NEW")
    assert new["verification_policy"] == VERIFICATION_POLICY and new["runtime"]["requested"] == "CPU"
    assert "extra_total" not in new and "extra_qty" not in new["inventory_items"][0]
    assert repo.get_dashboard_summary()["legacy_count"] == 1
    assert repo.get_dashboard_summary()["total"] == 2
