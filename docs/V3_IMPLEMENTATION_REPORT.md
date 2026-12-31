# PCB AOI Suite V3 — Implementation & Verification Report

**Date:** 2026-12-30  
**Application Root:** `D:\PCB\PCB_AOI`  
**Backup Location:** `D:\PCB\PCB_AOI_BACKUP_BEFORE_V3_2026-12-30`  
**Runtime:** Python `3.12.7` (`C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe`)

---

## 1. All Bugs Fixed

1. **Critical Decision Engine False `PASS` (`0/0` Eligible Classes):** Fixed in `src/inspection/decision_engine.py`. Approved profiles with zero eligible classes (`is_included == True` and `expected_qty is not None`) now return `INCOMPLETE` with `"No component classes are configured for verification. Please update the PCB profile."` Explicit `expected_qty == 0` remains eligible and valid.
2. **Combined Mode False `PASS` Fallthrough:** Fixed in `evaluate_overall()`. Combined mode emits `PASS` **only** when both CH-01 and CH-02 explicitly return `PASS`. Any channel `ERROR`, `NOT_RUN`, or `INCOMPLETE` prevents overall `PASS`.
3. **Unconfirmed Dual-Channel Board Verdict:** Added `images_correspondence_confirmed` checkbox (default unchecked in Combined mode), SQLite persistence via safe `ALTER TABLE`, and report metadata export. Unconfirmed combined runs emit `INCOMPLETE` while preserving individual CH-01 and CH-02 findings.
4. **Golden Reference Fingerprint Collision:** Replaced `name:size:conf:iou` with a SHA-256 content digest over image bytes, confidence threshold, IoU threshold, and active model identity (`name`, `path_rel`, `file_size`, `file_mtime`).
5. **Zero-Detection Golden Reference Guard:** Blocked approving golden references when `total_detected == 0`, displaying a clear warning recommending a clearer image, lower confidence, or Manual Configuration.
6. **Stale Approval Reuse:** Bound golden/manual/edit approval checkboxes to dynamic keys incorporating `(file_sig, inv_sig)` and reset upload/draft state via nonces after save, removal, or method switch.
7. **Excel Byte Export Failure (`.tmp` Extension):** Caught by V3 regression test `test_20`. `BaseReportExporter.export_bytes()` now uses each subclass's `file_extension` (`.json`, `.csv`, `.pdf`, `.xlsx`) so `pandas.ExcelWriter(..., engine="openpyxl")` works reliably in Streamlit downloads.
8. **Missing `openpyxl` / Unpinned `pandas` in `requirements.txt`:** Added `openpyxl>=3.1.0,<4.0.0`, `pytz>=2024.1`, `altair>=5.0.0,<7.0.0`, `opencv-python>=4.9.0`, and pinned `pandas>=2.2.0,<3.0.0`, `numpy>=2.0.0,<3.0.0`.
9. **Dashboard Status Count Reconciliation Gap:** Added KPI cards for all persisted statuses (`Total`, `Passed`, `Failed`, `Review Required`, `Incomplete`, `Errors`, `Detection Only`, plus `Status Sum Check`).
10. **Sidebar Radio Circles & Table/Chart Clipping:** Replaced sidebar radio widget with Material-icon buttons grouped under `OVERVIEW`, `WORKSPACE`, `INSIGHTS`, `SYSTEM`; fixed fractional chart ticks, single-date bars, 3-column legend, `Inspection ID` width, editor caption spacing, and full-width `PCB-Wise Statistics`.

---

## 2. Modified Files

- `D:\PCB\PCB_AOI\.streamlit\config.toml`
- `D:\PCB\PCB_AOI\requirements.txt`
- `D:\PCB\PCB_AOI\README.md`
- `D:\PCB\PROJECT_MASTER_GUIDE.md`
- `D:\PCB\PCB_AOI\src\utils\constants.py`
- `D:\PCB\PCB_AOI\src\utils\report_exporter.py`
- `D:\PCB\PCB_AOI\src\ai\model_manager.py`
- `D:\PCB\PCB_AOI\src\inspection\decision_engine.py`
- `D:\PCB\PCB_AOI\src\database\database_manager.py`
- `D:\PCB\PCB_AOI\src\database\inspection_repository.py`
- `D:\PCB\PCB_AOI\src\app\main.py`
- `D:\PCB\PCB_AOI\src\app\components\styles.py`
- `D:\PCB\PCB_AOI\src\app\components\sidebar.py`
- `D:\PCB\PCB_AOI\src\app\components\metric_cards.py`
- `D:\PCB\PCB_AOI\src\app\components\image_viewer.py`
- `D:\PCB\PCB_AOI\src\app\components\inventory_table.py`
- `D:\PCB\PCB_AOI\src\app\pages\dashboard.py`
- `D:\PCB\PCB_AOI\src\app\pages\pcb_profiles.py`
- `D:\PCB\PCB_AOI\src\app\pages\new_inspection.py`
- `D:\PCB\PCB_AOI\src\app\pages\history.py`
- `D:\PCB\PCB_AOI\src\app\pages\analytics.py`
- `D:\PCB\PCB_AOI\src\app\pages\reports.py`
- `D:\PCB\PCB_AOI\src\app\pages\settings.py`
- `D:\PCB\PCB_AOI\docs\VIVA_AND_ARCHITECTURE_GUIDE.md`
- `D:\PCB\PCB_AOI\docs\POST_UPGRADE_AUDIT.md`

---

## 3. Newly Created Files

- `D:\PCB\PCB_AOI\requirements-dev.txt`
- `D:\PCB\PCB_AOI\tests\test_v3_regression.py`
- `D:\PCB\PCB_AOI\docs\V3_IMPLEMENTATION_REPORT.md`
- `D:\PCB\PCB_AOI\docs\audit_artifacts\run_v3_audit_app.py`
- `D:\PCB\PCB_AOI\docs\audit_artifacts\verify_v3_ui.py`
- `D:\PCB\PCB_AOI\docs\audit_artifacts\v3_playwright_results.json`
- `D:\PCB\PCB_AOI\docs\v3_screenshots\01_dashboard.png` .. `13_settings.png` (13 full-page screenshots)

---

## 4. Updated Application Architecture

Clean separation between Streamlit presentation (`src/app/pages/`, `src/app/components/`), AI inference (`src/ai/`), deterministic verification logic (`src/inspection/`), SQLite persistence (`src/database/`), and reporting/validation utilities (`src/utils/`). Zero database SQL resides inside `main.py`. All existing `.pt` models, YAML configs, legacy templates, and presentation apps remain untouched.

---

## 5. Database Migration Details

`DatabaseManager.initialize_schema()` inspects `PRAGMA table_info(inspections)` and applies:
```sql
ALTER TABLE inspections ADD COLUMN images_correspondence_confirmed INTEGER
```
if missing. Values: `1` (Confirmed Same PCB), `0` (Unconfirmed / Independent), `NULL` (single-channel or legacy V2 row). Verified via `test_22_backward_compatible_v2_to_v3_migration` and on the production database (`data/pcb_aoi.db`: preserved 1 existing record with `HAS_CORRESPONDENCE_COL: True`, `0` profiles added).

---

## 6. Golden Reference Fingerprint Logic

`compute_golden_reference_fingerprint(image_bytes, conf, iou, model_info)` in `src/app/pages/pcb_profiles.py` hashes:
`sha256:<img_bytes_sha256>|conf:<conf:.4f>|iou:<iou:.4f>|model:<name>|<path_rel>|<file_size>|<file_mtime>`.
Any change in image bytes (even identical filename & size), thresholds, or model metadata clears previous detections, annotated overlay, seed editor DataFrame, errors, and confirmation state.

---

## 7. Updated Decision Engine Rules

Priority order in `DecisionEngine.evaluate_overall()` (highest → lowest):
1. `READY` — No required channel ran.
2. `ERROR` — Single-channel error, both channels errored, or one errored + other missing.
3. `INCOMPLETE` — Combined mode without operator confirmation of same physical PCB (individual findings preserved).
4. `FAIL` — Confirmed same PCB (or Circuit-Only mode) with `>= 1` valid circuit defect detected.
5. `INCOMPLETE` — Combined mode where either channel is `ERROR`, `NOT_RUN`, or `INCOMPLETE` (including 0 eligible component classes).
6. `REVIEW REQUIRED` — 0 detections on CH-01, or missing/extra/unconfigured detected component classes.
7. `DETECTION ONLY` — CH-01 succeeded without an approved profile.
8. `PASS` — Required channel(s) explicitly returned `PASS` with `>= 1` eligible component class verified and 0 defects.

---

## 8. UI Improvements

- **Palette:** `#0F172A` sidebar, `#F5F7FB` app canvas, `#FFFFFF` bordered surface cards, `#2563EB` primary accent, `#16A34A` success, `#D97706` warning, `#DC2626` error, `#E2E8F0` borders, 10–12px radius.
- **Navigation:** Single grouped sidebar (`OVERVIEW`, `WORKSPACE`, `INSIGHTS`, `SYSTEM`) with Material icons, active blue highlight, zero radio circles, footer showing component model readiness, operator, profile/run counts, and `Version 3.0.0`.
- **Clean Operator Wording:** Removed developer jargon from operator-facing screens; moved runtime metadata inside a collapsible `Technical Details` expander on `New Inspection`.
- **Image Previews:** Bounded height (`max_height` 250–340px) preserving aspect ratio, paired with full-resolution `Enlarge Image` dialog.
- **Settings Honesty:** Non-clipped key-value rows distinguishing `CUDA Available: Yes`, `Detected GPU: NVIDIA GeForce RTX 4060 Laptop GPU`, `Preferred Inference Device: cuda:0`, and `Actual Inference Device: cpu` (verified directly from `model.device`).

---

## 9. Dependency Changes

- **`requirements.txt`:** Added `pytz>=2024.1`, `openpyxl>=3.1.0,<4.0.0`, `altair>=5.0.0,<7.0.0`, `opencv-python>=4.9.0`; pinned `pandas>=2.2.0,<3.0.0`, `numpy>=2.0.0,<3.0.0`, `PyYAML>=6.0.0,<7.0.0`, `streamlit>=1.35.0,<2.0.0`; documented CPU/CUDA 12.6 PyTorch commands separately.
- **`requirements-dev.txt`:** New file listing `-r requirements.txt`, `pytest>=8.0.0`, `playwright>=1.45.0`.
- **Verified Environment (Python 3.12.7):** All 15 packages imported cleanly via `importlib.metadata` and AST scan across `src/`, `tests/`, `training/`, `inference/`. Note: an isolated fresh-venv `pip install` was NOT executed in this session to avoid modifying the working environment.

---

## 10. Actual Automated Test Output

### Pytest Suite (`tests/test_v3_regression.py` + `tests/test_upgraded_system.py`)
- **Command:** `python -m pytest tests/test_v3_regression.py tests/test_upgraded_system.py -v`
- **Result:** **`40 passed in 8.54s` (`PYTEST_EXIT_CODE=0`)**
  - Unit & controlled fixtures: V3 `test_01`–`test_10`, `test_12`–`test_15`, `test_18`; V2 `test_s01`–`test_s16`, `test_s19`–`test_s22`.
  - Isolated SQLite DB tests: V3 `test_11`, `test_16_17`, `test_19`, `test_20` (including JSON/XLSX/CSV/PDF snapshot export verification), `test_22` (V2→V3 schema migration); V2 `test_s17`, `test_s18`.
  - Real YOLO inference tests: V3 `test_21_real_yolo_inference_baseline` and V2 `TestRealYOLOInference::test_real_component_and_defect_inference`.

### Legacy Verification Scripts
- `tests/validate_run.py` — **EXIT=0** (all 5 real YOLO models loaded cleanly)
- `tests/test_thresholds.py` — **EXIT=0** (`conf` and `iou` propagate cleanly)
- `tests/test_workflow_scenarios.py` — **EXIT=0** (8/8 legacy aggregator scenarios passed)

---

## 11. Browser Verification Results (Playwright)

Run against isolated temporary SQLite DB on `http://localhost:8502` using real `Component_best.pt` & `DeepPCB.pt` weights and real sample images (`Arduino-uno.jpg` and `DeepPCB/00041028.jpg`).

- **Summary:** **39/40 automated checks passed**, 1 selector mismatch (visually confirmed working in screenshot).
- **Passed (39):**
  - Sidebar has 0 radio inputs and 0 duplicate auto-nav.
  - Zero Streamlit exceptions across all 7 pages.
  - Real `Component_best.pt` matched inventory → `PASS` (`45/45`).
  - `Enlarge Image` dialog opened interactively on click.
  - Changing PCB profile automatically cleared stale `PASS` back to `READY`.
  - Controlled missing check (`resistor`: 12 exp vs 10 det) → `REVIEW REQUIRED` (`2 suspected missing`).
  - Controlled extra check (`capacitor`: 13 exp vs 15 det) → `REVIEW REQUIRED` (`2 suspected extra`).
  - Real `DeepPCB.pt` on `00041028.jpg` → `FAIL` (9 defects detected).
  - Unconfirmed Combined Inspection → `INCOMPLETE` (CH-01 `PASS` & CH-02 `FAIL` preserved independently).
  - Golden Reference auto-detection populated editable 22-class inventory (`45` components).
  - Dashboard reconciled **`5 / 5`** across all statuses.
  - **All 21 multi-viewport checks passed** (`1366×768`, `1440×900`, `1920×1080` × 7 pages) with `0px` horizontal overflow and `0` exceptions.
- **Note on 1 failed automated assertion (`reports_generate_excel_ui`):** Playwright looked for exact button text `"Download Excel"` before/without matching `"Download Excel (12.1 KB)"`. Visual inspection of `docs/v3_screenshots/12_reports.png` **confirms `Download Excel (12.1 KB)` rendered cleanly and is ready for download.**
- **Screenshots saved (`D:\PCB\PCB_AOI\docs\v3_screenshots\`):**
  `01_dashboard.png`, `02_saved_profiles.png`, `03_manual_registration.png`, `04_golden_registration.png`, `05_new_inspection.png`, `06_matching_inventory.png`, `07_missing_components.png`, `08_extra_components.png`, `09_circuit_defects.png`, `10_inspection_history.png`, `11_analytics.png`, `12_reports.png`, `13_settings.png`.

---

## 12. Remaining Limitations

- **Count-based verification only:** Does not verify physical placement, orientation, polarity, or exact coordinates of missing components (`src/ai/alignment.py` remains unwired).
- **Generic defect models:** `DeepPCB`, `DsPCBSD+`, `HRIPCB`, and `TDD-PCB` are trained on generic bare-board defect datasets rather than custom assembled boards.
- **Model validation recall (~61.81% on `Component_best.pt`):** Requires manual review before approving golden reference counts.
- **Image-upload mode only:** No physical camera, lighting, stage motor, or conveyor hardware integration.
- **Runtime inference device:** `model.device` currently resolves to `cpu` during inference despite CUDA being available on the RTX 4060 GPU (no forced `device=0` override configured).
- **Glide Data Grid table scrolling:** Very wide Streamlit `st.dataframe` widgets (e.g., `Recent Inspections` on Dashboard at 1440px) scroll internally inside the table container for rightmost columns without causing page-level horizontal overflow.

---

## 13. Unverified Scenarios

- **Real physically defective PCB assemblies:** Missing/extra inventory checks (`07_missing_components.png`, `08_extra_components.png`) were validated using controlled expected-quantity overrides on `Arduino-uno.jpg`, **not** on physically reworked/missing-component PCB photographs.
- **Clean-room fresh virtualenv `pip install -r requirements.txt`:** Dependencies were verified via `importlib.metadata` and AST scan in the active Python 3.12 environment rather than creating a second full PyTorch download.
- **Same-physical-PCB dual-channel field test:** Unconfirmed correspondence was verified in Playwright; a real matched CH-01 + CH-02 image pair from the exact same physical PCB was not available in the sample dataset.

---

## 14. Exact Launch Commands

```powershell
# Launch V3 Streamlit app (Python 3.12 explicit)
Set-Location D:\PCB\PCB_AOI
C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe -m streamlit run src\app\main.py --server.port 8501

# Run full pytest suite
Set-Location D:\PCB\PCB_AOI
C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe -m pytest tests/test_v3_regression.py tests/test_upgraded_system.py -v
```
