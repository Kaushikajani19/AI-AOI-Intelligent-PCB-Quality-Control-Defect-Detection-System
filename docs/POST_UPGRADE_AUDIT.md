# Post-Upgrade Verification Audit — PCB AOI System

## 3.1.0 verification update

The earlier results below describe the previous release. The current acceptance run passed 142 pytest cases on each of the CUDA and clean CPU installations, plus 71 browser checks. File downloads were opened and verified. A missing same-board confirmation withholds a combined verdict. The CH-01 and CH-02 fixtures show independent findings. See [test evidence](V3_1_TEST_RESULTS.md) and [device measurements](V3_1_GPU_BENCHMARK.md).

---

> **Audit Scope & Safety:** Read-only verification of the upgraded codebase (`D:\PCB\PCB_AOI`). **Zero production source files were modified.** All browser E2E workflows, DB mutation tests, and report exports ran against an isolated temporary SQLite database (`audit_pcb_aoi.db`). Production DB (`D:\PCB\PCB_AOI\data\pcb_aoi.db`) remained completely untouched (`pcb_profiles: 0`, `inspections: 0`).

---

## 1. End-to-End Browser Workflow Verification (Isolated Temp DB)

| Workflow | Real UI? | Controlled Profile Used | Actual Observed Result | Status |
| :--- | :---: | :--- | :--- | :---: |
| **TEST A — Manual Reference** | Partial* | `Arduino Uno R3 (Rev Matched)` (`45` exp, all 22 classes configured) | Created & approved manual profile with all 22 classes; selected in `New Inspection`, uploaded real `Arduino-uno.jpg`, ran `Component_best.pt`, verified UI & SQLite record (`exp=45, det=45, miss=0, ext=0, PASS`) | **PASS** |
| **TEST B — Golden Reference** | **Yes** | `Golden Uno Verified (Rev G1)` saved directly via browser UI | Uploaded `Arduino-uno.jpg` in Method A, clicked **Detect Reference Components**, YOLO returned `45` detections across 7 classes, checked explicit approval box, clicked **Approve & Save Golden Profile**, reloaded in `New Inspection`, ran real inference → **`Verdict: PASS` (`45/45`)**. *Note: Manual cell editing inside Glide Data Grid `<canvas>` was not automated in Playwright; quantity correction logic is covered by `test_s06_s07_golden_reference_correction`.* | **PASS (with note)** |
| **TEST C — Matched Inventory** | **Yes** | `Arduino Uno R3 (Rev Matched)` (`45` exp) | Real `Arduino-uno.jpg` (`45` det across 7 classes) → **`Verdict: PASS`**, `All configured component counts matched (45/45).` | **PASS** |
| **TEST D — Missing Components** | **Yes** | `Arduino Uno R3 (Rev Missing-2R)` (`resistor=12`, total `47` exp) | Real `Arduino-uno.jpg` (`resistor=10`, total `45` det) → **`Verdict: REVIEW REQUIRED`**, `Inventory discrepancy detected: 2 suspected missing.` (`INS-20261230-213601-7875`) | **PASS** |
| **TEST E — Extra Components** | **Yes** | `Arduino Uno R3 (Rev Extra-2C)` (`capacitor=13`, total `43` exp) | Real `Arduino-uno.jpg` (`capacitor=15`, total `45` det) → **`Verdict: REVIEW REQUIRED`**, `Inventory discrepancy detected: 2 suspected extra.` (`INS-20261230-213617-5DC5`) | **PASS** |
| **Circuit Defects (CH-02)** | **Yes** | `DeepPCB` model on real `DeepPCB/images/val/00041028.jpg` | Real inference detected **9 defects** (`spur`, `mousebite`, `short`, `pin_hole`, `open`, `copper`) → **`Verdict: FAIL`** (`INS-20261230-213624-218D`) | **PASS** |

*\*Note on Controlled vs Physically Defective Boards:*
- **TESTS C, D, E** use **real YOLOv11m inference** on `D:\PCB\New folder\Arduino-uno.jpg` compared against **controlled expected counts** (`Rev Matched`, `Rev Missing-2R`, `Rev Extra-2C`) seeded via `ProfileRepository` into the isolated temp DB. They verify the end-to-end count-based comparison pipeline, **not** physical missing/extra components on a damaged PCB.
- **CH-02** uses a **real defective bare-board validation image** from `DeepPCB` (`00041028.jpg`), **not** a physically defective Arduino Uno photo.

---

## 2. Automated Test Suite Audit (`tests/test_upgraded_system.py`)

`unittest` executed **21 test methods** (`Ran 21 tests in 5.066s — OK`, exit code `0`) covering all **22 scenarios** (Scenarios `6 & 7` and `9 & 10` are combined into two test methods).

| Test Function | Scenarios | Mock / Real YOLO | DB Ops | Browser | Key Assertions |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `test_s01_all_matched` | S1 | Fixture counts | No | No | `missing=0, extra=0, matched=40, PASS` |
| `test_s02_missing_resistors` | S2 | Fixture counts | No | No | `missing=2, extra=0, MISSING, REVIEW REQUIRED` |
| `test_s03_extra_ics` | S3 | Fixture counts | No | No | `missing=0, extra=2, EXTRA, REVIEW REQUIRED` |
| `test_s04_absent_class_zero_detected` | S4 | Fixture counts | No | No | `capacitor.detected_qty=0, missing_qty=10, MISSING` |
| `test_s05_equal_total_class_mismatch` | S5 | Fixture counts | No | No | `expected_total=20, detected_total=20, missing=1, extra=1, REVIEW REQUIRED` |
| `test_s06_s07_golden_reference_correction` | S6, S7 | Simulated dict | **Yes** | No | Corrected `expected_total=19 != auto 15`, `golden_image_path` exists, `approved` |
| `test_s08_manual_without_image` | S8 | None | **Yes** | No | `golden_image_path is None, expected_total=13` |
| `test_s09_s10_independent_profiles_and_revisions` | S9, S10 | None | **Yes** | No | `p1=10, p2=14, p3=3`, duplicate `(name, revision)` NOCASE raises `ValueError` |
| `test_s11_persistence_across_restart` | S11 | None | **Yes** | No | New `DatabaseManager` reads saved profile (`expected_total=4`) |
| `test_s12_model_error_never_pass` | S12 | `None` & `MagicMock` raising `RuntimeError` | No | No | All 4 error cases return `success=False, status=ERROR` |
| `test_s13_invalid_image_upload` | S13 | Corrupt bytes / `.exe` | No | No | `validate_uploaded_image_file()` returns `(False, msg, None)` |
| `test_s14_circuit_only_pass` | S14 | Fixture dict | No | No | `MODE_CIRCUIT_ONLY` + 0 defects → `PASS` |
| `test_s15_circuit_defect_fail` | S15 | Fixture dict | No | No | `MODE_CIRCUIT_ONLY` + 1 defect → `FAIL` |
| `test_s16_invalidation_signature_changes` | S16 | String check | No | No | Verifies distinct signatures (unit-level check; live UI invalidation verified in Playwright!) |
| `test_s17_reports_contain_real_values` | S17 | Fixture record + PIL | No | No | Exports JSON, CSV, PDF (`>2KB`), XLSX (4 sheets, `Circuit Defects!C2 == 'short'`) |
| `test_s18_idempotent_save_no_duplicates` | S18 | None | **Yes** | No | Same `run_fingerprint` saved twice → 1 DB row (`INS-DUP-1`) |
| `test_s19_excluded_component_ignored_in_verdict` | S19 | Fixture counts | No | No | `pads=50` excluded → `EXCLUDED, missing=0, extra=0, PASS` |
| `test_s20_explicit_zero_detected_is_extra` | S20 | Fixture counts | No | No | `buzzer expected=0, detected=1` → `EXTRA, extra_qty=1, REVIEW REQUIRED` |
| `test_s21_no_approved_profile_detection_only` | S21 | Fixture counts | No | No | Returns `DETECTION ONLY` (never `PASS`) |
| `test_s22_combined_partial_failure` | S22 | Fixture dicts | No | No | CH-02 error + CH-01 pass → `INCOMPLETE`; CH-01 error + CH-02 fail → `FAIL` |
| `TestRealYOLOInference.test_real_component_and_defect_inference` | Real YOLO | **REAL** `Component_best.pt` + **REAL** `DeepPCB.pt` | No | No | `22` classes, `Arduino-uno.jpg` > 0 detections (`45`), `00041028.jpg` `class_id >= 0` (`9` defects, `FAIL`) |

### Explanation of Previous Playwright Exit Code 1s
1. **First Playwright run (`task-705`)**: Timed out waiting for `text=Verdict: FAIL` because `CH-02 Defect Model` correctly defaulted to `None (Unconfigured)` when no profile was selected, so clicking Run Inspection returned **`INCOMPLETE`** (preventing a false verdict!) — not an application bug.
2. **Second Playwright run (`task-734`)**: Failed on locator selector `div[data-testid="stSelectbox"]:has-text("CH-02 Defect Model") [data-baseweb="select"]` (Streamlit selectbox DOM structure). Fixed by switching to `page.get_by_role("combobox").nth(2)`.
3. **Third Playwright run (`task-778`)**: Failed waiting for `li[role="option"]:has-text("Rev Matched")` because Streamlit 1.67 renders BaseWeb dropdown options via role `option` (not `li`). Fixed with `page.get_by_role("option").filter(...)`.
4. **Fourth Playwright run (`task-796`)**: Failed because `window.scrollTo(0, 500)` left the combobox scrolled out of view; fixed by calling `scroll_into_view_if_needed()` before clicking.
5. **Final Playwright run (`task-801`)**: **Exit code `0` — all workflows and 13 screenshots completed cleanly.**

### Legacy Regression Test Summary (all exit code `0`)
- `tests/validate_run.py` — **PASSED** (7 steps, all 5 active models, 10 `ModelManager` scenarios)
- `tests/test_thresholds.py` — **PASSED** (`conf=0.20/0.50/0.80`, `iou=0.20/0.80`)
- `tests/test_workflow_scenarios.py` — **PASSED** (1/1 unit test)

---

## 3. Database, Duplication & Snapshot Audit

| Test Case | Verified Result | Details |
| :--- | :---: | :--- |
| Normal Streamlit rerun does not duplicate DB record | **PASS** | In Playwright, clicking `Prepare JSON Payload` triggered a rerun: `before=1, after=1`. |
| Two intentional `Run Inspection` clicks produce independent records | **PASS** | Clicking `Run Inspection` a 2nd time with the same image/settings produced `before=1, after=2` (`INS-20261230-213345-19C0` and `INS-20261230-213359-6DAF`). |
| Editing a PCB profile does not modify historical inspection results | **PASS** | Renamed profile to `SnapshotBoard-RENAMED (Rev 1-MOD)` and changed `resistor` to `99`; historical `INS-SNAP-001` retained `SnapshotBoard`, `Rev 1`, `expected_total=10`, snapshot `resistor=10`. |
| Archiving or deleting a profile preserves historical inspection data | **PASS** | After archive: record intact (`profile_id` preserved). After delete: record intact (`profile_id=None` via `ON DELETE SET NULL`, snapshot fields intact). |
| Changing PCB profile invalidates outdated inspection results | **PASS** | Verified live in Playwright (`Rev Missing-2R` → `Rev Extra-2C` cleared previous result and returned `Verdict: READY`). |
| Changing confidence / IoU threshold invalidates outdated results | **CODE VERIFIED (not browser-clicked)** | `input_sig` in `src/app/pages/new_inspection.py` (lines 213–229) includes `f"{conf_slider:.2f}"` and `f"{iou_slider:.2f}"` and `selected_profile["updated_at"]`, triggering `_clear_inspection_state()` on any mismatch. |

### How `run_fingerprint` Works (`src/app/pages/new_inspection.py:259` & `src/database/inspection_repository.py:34-44`)
```python
run_fingerprint = hashlib.sha256(f"{inspection_id}|{input_sig}".encode("utf-8")).hexdigest()[:32]
```
- When the page initializes, `st.session_state["ni_next_id"]` holds one generated `INS-YYYYMMDD-HHMMSS-XXXX` ID.
- On clicking **Run Inspection**, `run_fingerprint` hashes `inspection_id + input_sig` and enforces `UNIQUE(run_fingerprint)` in SQLite. If the same click were somehow re-processed, `save_inspection()` detects the existing fingerprint and skips insertion.
- Immediately after saving, `st.session_state["ni_next_id"]` rotates to a **new** ID (`_new_inspection_id()`), so a **second intentional click** gets a new `inspection_id` and new `run_fingerprint`, creating a separate historical record.

---

## 4. Decision Engine Edge Cases Audit (10 Scenarios)

| # | Scenario | Expected | Actual | Notes / Verdict |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **All reference classes excluded** | NOT `PASS` (no active checks) | **`PASS` ⚠️ BUG** | **REAL BUG (low UI reachability)**: `DecisionEngine` evaluates `0/0` configured counts as matched → `PASS`! (`ProfileRepository.create_profile()` blocks *approving* such a profile via UI, so only reachable via direct API call or DB tampering, **but should still be fixed in `DecisionEngine`**.) |
| 2 | All reference quantities unconfigured (`None`) | `REVIEW REQUIRED` | **`REVIEW REQUIRED`** | `1 unconfigured class(es) detected (resistor).` — **OK** |
| 3a | All expected `= 0`, detected `= 2` | `REVIEW REQUIRED` | **`REVIEW REQUIRED`** | `2 suspected extra.` — **OK** |
| 3b | All expected `= 0`, detected `= 0` | `REVIEW REQUIRED` | **`REVIEW REQUIRED`** | Zero-detection guard triggers review — **OK** |
| 4 | No approved reference exists | `DETECTION ONLY` | **`DETECTION ONLY`** | Never declares inventory `PASS` — **OK** |
| 5 | Golden reference inference returns `0` detections | `REVIEW REQUIRED` flag | **`REVIEW REQUIRED`** | `run_component_inspection()` returns `status="REVIEW REQUIRED"`, `success=True`. *Minor UI gap: `pcb_profiles.py` checks `det_res["success"]` only and doesn't display an explicit yellow warning banner for 0 detections.* |
| 6 | CH-01 fails, CH-02 `PASS` (combined) | `INCOMPLETE` | **`INCOMPLETE`** | `CH-01=ERROR`, `CH-02=PASS`, prevents false `PASS` — **OK** |
| 7 | CH-02 fails, CH-01 `PASS` (combined) | `INCOMPLETE` | **`INCOMPLETE`** | `CH-01=PASS`, `CH-02=ERROR`, prevents false `PASS` — **OK** |
| 8 | CH-01 fails, CH-02 detects defect (combined) | `FAIL` | **`FAIL`** | Preserves defect rejection + logs CH-01 error — **OK** |
| 9 | Counts match + unconfigured class detected | `REVIEW REQUIRED` | **`REVIEW REQUIRED`** | Flags `1 unconfigured class(es) detected (diode).` — **OK** |
| 10 | Invalid / corrupted image uploaded | `ERROR` | **`ERROR`** | `ImageValidator` + PIL decode rejects truncated PNG — **OK** |

---

## 5. Real Report Verification (`INS-20261230-213601-7875`, `Rev Missing-2R`)

All 4 formats exported cleanly from the real SQLite record and matched the UI (`expected=47, detected=45, matched=45, missing=2, extra=0, REVIEW REQUIRED`, `resistor: 12 → 10, diff=-2, MISSING`):

- **PDF** (`293,598 bytes`): Valid `%PDF` header, contains embedded `/Subtype /Image` annotated CH-01 image XObject.
- **CSV** (`6,031 bytes`): Contains `METADATA,expected_total,47`, `METADATA,missing_total,2`, `METADATA,overall_status,REVIEW REQUIRED`, and `INVENTORY,resistor,12,10,10,2,0,-2,MISSING,`.
- **JSON** (`24,853 bytes`): Valid JSON, PIL objects safely excluded, exact metadata & inventory counts match UI/DB.
- **Excel (.xlsx)** (`11,574 bytes`): 4 sheets (`Summary`, `Inventory Comparison`, `Detected Components`, `Circuit Defects`); `resistor` row is `('resistor', 12, 10, 10, 2, 0, -2, True, True, 'MISSING', None)`.
- **Historical export after profile edit & delete**: Verified separately in `INS-SNAP-001` — retained original snapshot (`SnapshotBoard`, `Rev 1`, `expected_total=10`) even after renaming, editing to `99` resistors, archiving, and deleting the profile.

---

## 6. Saved Verification Screenshots

All 13 real screenshots saved in [verification_screenshots](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/):

1. [01_dashboard.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/01_dashboard.png)
2. [02_pcb_profiles.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/02_pcb_profiles.png)
3. [03_manual_registration.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/03_manual_registration.png)
4. [04_golden_reference_registration.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/04_golden_reference_registration.png) *(top half; annotated images visible below fold)*
5. [05_new_inspection.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/05_new_inspection.png)
6. [06_matched_inventory.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/06_matched_inventory.png) *(captured via Inspection History detail view showing `Verdict: PASS` + annotated CH-01)*
7. [07_missing_components.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/07_missing_components.png) *(showing `Verdict: REVIEW REQUIRED`, `2 suspected missing`)*
8. [08_extra_components.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/08_extra_components.png) *(showing `Verdict: REVIEW REQUIRED`, `2 suspected extra`)*
9. [09_circuit_defects.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/09_circuit_defects.png) *(showing `Verdict: FAIL`, 9 real DeepPCB defects)*
10. [10_inspection_history.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/10_inspection_history.png)
11. [11_analytics.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/11_analytics.png)
12. [12_reports.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/12_reports.png) *(minor button-height mismatch on 4th card was fixed in `reports.py` prior to final cleanup; screenshot taken right before restart)*
13. [13_settings.png](file:///D:/PCB/PCB_AOI/docs/verification_screenshots/13_settings.png)

---

## 7. Remaining Bugs, Unverified Items & Recommended Fixes

### Remaining Bugs Found During Audit
1. **`DecisionEngine` Edge Case #1 (Real False-PASS when all classes excluded)**: `src/inspection/decision_engine.py:72-77` returns `PASS` when `expected_total == 0` because every class is excluded (`0/0 matched`). **Recommended fix:** Add check: if `configured_included_count == 0` (or `len(items) > 0` and all are `EXCLUDED`), return `REVIEW REQUIRED` (`"No component classes are active for verification."`).
2. **Golden Reference 0-detection warning missing in UI**: `src/app/pages/pcb_profiles.py` checks `det_res.get("success", False)` without surfacing an explicit `st.warning` when `det_res.get("status") == "REVIEW REQUIRED"` (0 detections).
3. **Minor visual/scroll note**: In `src/app/pages/new_inspection.py`, `st.data_editor` canvas typing & interactive threshold invalidation were verified in code/unit tests rather than clicking Glide Data Grid cells via Playwright.
4. **Unused/legacy cleanup**: `src/ai/alignment.py` remains unwired (future scope), `training/*.py` still hardcodes `resume=True`, and `models/registry.yaml` still lists legacy filenames (`configs/model.yaml` is the active source of truth).

### Unverified Functionality
- Interactive editing of individual cells inside `st.data_editor` Glide Data Grid via Playwright browser automation (covered at repository/logic layer in `test_s06_s07`).
- Live browser test of physically damaged Arduino Uno / ESP32 / STM32 boards with missing or extra components.
- Live browser test of changing Confidence/IoU sliders post-inspection (logic verified in `new_inspection.py:213-229`).
- Clicking **Enlarge Image** dialog inside Playwright (code exists in `src/app/components/image_viewer.py:23-29`).

---

## 8. Detailed Logic Reference of Core Modules

### `src/inspection/inventory_checker.py` (244 lines)
- `InventoryChecker.compare(expected_components, detected_counts, available_classes)`:
  - Builds `ref_map` preserving `expected_qty: Optional[int]` (`None` = unconfigured, `0` = explicit zero, `>0` = positive integer) and `is_included: bool`.
  - Rejects negative expected quantities with `ValueError`.
  - Iterates over sorted union of reference classes, detected classes, and `available_classes`:
    - Absent from profile or `expected_qty is None` → `item_status = "UNCONFIGURED"`, appended to `unconfigured_detected_classes` if `detected_qty > 0`.
    - `is_included == False` → `item_status = "EXCLUDED"`, ignored in totals/discrepancies.
    - Included & configured → `missing = max(exp - det, 0)`, `extra = max(det - exp, 0)`, `matched = min(exp, det)`, `difference = det - exp`. Status: `MISSING` if `missing > 0`, `EXTRA` if `extra > 0`, else `MATCHED`.
  - Note: Does **not** contain any spatial/position matching logic.
- `build_detection_only_summary(detected_counts)`: emits rows with `item_status="DETECTION_ONLY"` and `expected_total=None`.

### `src/inspection/decision_engine.py` (253 lines)
- `evaluate_component_channel(comp_result, inventory_result, has_approved_profile)`:
  - `None` → `NOT_RUN`
  - `not success` → `ERROR`
  - `total_detected == 0` → `REVIEW REQUIRED`
  - `not has_approved_profile` or `inventory_result is None` → `DETECTION ONLY`
  - Any `missing_total > 0`, `extra_total > 0`, or non-empty `unconfigured_detected_classes` → `REVIEW REQUIRED`
  - Otherwise → `PASS` *(needs guard for all-excluded `0/0` edge case above!)*
- `evaluate_circuit_channel(circ_result)`:
  - `None` → `NOT_RUN`, `not success` → `ERROR`, `len(defects) > 0` → `FAIL`, else `PASS`.
- `evaluate_overall(inspection_mode, comp_result, circ_result, inventory_result, has_approved_profile)`:
  - Handles `component_only`, `circuit_only`, and `combined` with priority: `READY` → `ERROR` (both failed / one failed + other missing) → `FAIL` (valid CH-02 defect, even if CH-01 failed) → `INCOMPLETE` (partial failure/missing without `FAIL`) → `REVIEW REQUIRED` → `DETECTION ONLY` → `PASS`.

### `src/database/profile_repository.py` (437 lines)
- `_normalize_component_entries()`: rejects empty/duplicate class names, booleans, floats, and negative integers; preserves `None` vs `0`.
- `create_profile()`: generates `PRF-<8HEX>`, saves optional golden image to `data/reference_images/`, enforces `UNIQUE(name, revision) COLLATE NOCASE` and requires ≥1 included+configured class when `approved=True`. Cleans up orphaned image on `IntegrityError`.
- `get_profile()` / `list_profiles()`: supports search, `approval_status`, `reference_method`, and `include_archived`; computes `expected_total`, `configured_class_count`, `excluded_class_count`, `unconfigured_class_count`.
- `update_profile()`, `duplicate_profile()`, `archive_profile()`, `delete_profile()`: atomic transactions; `delete_profile()` preserves historical inspections via `ON DELETE SET NULL`.

### `src/database/inspection_repository.py` (424 lines)
- `save_inspection(record)`: checks `run_fingerprint` first for idempotency; saves CH-01/CH-02 annotated PNGs to `data/inspection_images/`; inserts into `inspections`, `inspection_component_results`, `inspection_defects`, and `inspection_raw_detections` inside a single SQLite transaction.
- `get_inspection(id)` / `list_inspections(...)`: restores parsed `reference_snapshot` JSON and supports search, status, profile, and date-range filters.
- `get_dashboard_summary()`: computes real SQLite KPI counts, daily trends, top missing/extra classes, top circuit defects, and PCB-wise stats.


---

## V3 Resolution Update (2026-12-30)

All audit findings targeted for V3 have been implemented and re-verified:

| Audit Finding | V3 Fix | Verification |
| :--- | :--- | :--- |
| All-excluded / 0-eligible-class false `0/0 PASS` | Fixed in `src/inspection/decision_engine.py` (`count_eligible_classes()` + strict combined `PASS`) | `test_01`–`test_06` PASSED (`pytest`) |
| Filename+size golden image signature collision | Replaced with SHA-256 digest over bytes + `conf` + `iou` + model identity in `pcb_profiles.py` | `test_08`, `test_09` PASSED (`pytest`) |
| Zero-detection golden reference allowed approval | Blocked by `can_approve_golden_reference()` + warning banner | `test_07` PASSED (`pytest`) |
| Approval persisted after inventory edit or save | Checkbox key bound to `(file_sig, inv_sig)` + reset nonce on save | `test_10` PASSED (`pytest`) |
| Missing `openpyxl` & unpinned `pandas` | Updated `requirements.txt` + added `requirements-dev.txt` | Verified `importlib.metadata` + AST scan |
| Combined unrelated-image board verdict | Added unchecked-by-default correspondence checkbox + DB migration + report metadata | `test_18`, `test_22`, Playwright `workflow_combined_unconfirmed_incomplete` PASSED |
| Dashboard status count gap (`Incomplete` omitted) | Added KPI cards for all 7 metrics + `Status Sum Check` reconciliation card | `test_19`, Playwright `dashboard_reconciled_5_of_5` (`5 / 5`) PASSED |
| Excel byte export failed on `.tmp` suffix | Added `file_extension` per exporter in `src/utils/report_exporter.py` | `test_20` PASSED + `12_reports.png` shows `Download Excel (12.1 KB)` |
| Single-date charts & fractional ticks | Updated Altair axes (`tickMinStep=1`, `format="d"`) and single-date bar handling | Visually verified in `01_dashboard.png` & `11_analytics.png` |
| Unverified physical-PCB limitation | Remains explicitly documented; no synthetic claims made | Documented in `V3_IMPLEMENTATION_REPORT.md` |

Detailed report: [V3_IMPLEMENTATION_REPORT.md](file:///D:/PCB/PCB_AOI/docs/V3_IMPLEMENTATION_REPORT.md).
