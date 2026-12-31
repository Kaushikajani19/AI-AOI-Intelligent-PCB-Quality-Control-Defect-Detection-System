# PCB AOI Suite V3.1.1 — Missing Component Verification Final Report

**Date:** 2026-12-31  
**Application Version:** `3.1.1` (Preserved — **zero production code edits required**)  
**Active Component Model:** `models/trained/Component/Component_best.pt` (22 classes, YOLO11m, frozen)  
**Default Inference Settings (Verified):** `imgsz = 640`, `conf = 0.25`, `NMS IoU = 0.45` ([`configs/inference.yaml`](file:///D:/PCB/PCB_AOI/configs/inference.yaml), [`src/utils/constants.py`](file:///D:/PCB/PCB_AOI/src/utils/constants.py))  
**Status:** **COMPLETE & VERIFIED — Ready for M.Sc. Final Semester Demonstration**

> [!IMPORTANT]
> **Project Scope Boundary:** This system implements **class-wise minimum-quantity (missing-only) component verification** using a frozen 22-class YOLO11m detector. **Extra component verification, position-based verification, misplaced component detection, and hardware integration are explicitly Future Scope**, not active features.

---

## 1. Feature Objective

Allow an operator to register an expected component inventory for any custom PCB design/revision — using either a **Golden Reference Image** or **Manual Configuration** — and verify whether an inspected PCB meets its configured minimum component quantities per YOLO class, flagging shortfalls as **`REVIEW REQUIRED`** (suspected missing components) while keeping all detected counts uncapped and persisting full audit history and reports.

---

## 2. Method A — Golden Reference Image Workflow

1. Navigate to **PCB Profiles → Create New Profile**.
2. Enter **PCB Name**, **PCB Model** (optional), **Revision / Version**, and optional **Associated Defect Model**.
3. Select **Option A — Golden Reference Image** and upload a known-good, populated PCB photo.
4. Click **Detect Reference Components** → runs the active 22-class `Component_best.pt` model at configured thresholds (`imgsz=640, conf=0.25, iou=0.45`).
5. Displays the annotated reference overlay and populates the editable table (`Component | Expected Quantity | Included | Notes`) using exact canonical YOLO class names.
6. **Zero-detection safeguard:** If 0 components are detected, approval is blocked with a clear warning.
7. **Content-based SHA-256 fingerprint:** Changing the image bytes (even same filename & size), thresholds, or active model clears stale detections, editor draft, and approval state automatically.
8. **Human-in-the-loop correction:** Operator must review/correct counts (critical given `Component_best.pt` validation recall `≈61.81%` / test operational recall `73.18%`), check explicit approval confirmation, and save to SQLite.
9. Re-editing any quantity invalidates prior confirmation until re-confirmed.
10. Approved profile persists permanently in SQLite alongside the reference image in `data/reference_images/` and is immediately selectable on **New Inspection**.

Verified live screenshot: [`docs/v3_1_1_screenshots/04_golden_registration.png`](file:///D:/PCB/PCB_AOI/docs/v3_1_1_screenshots/04_golden_registration.png)

---

## 3. Method B — Manual Configuration Workflow

1. Navigate to **PCB Profiles → Create New Profile**.
2. Enter **PCB Name** and **Revision / Version**.
3. Select **Option B — Manual Configuration** (no image upload required).
4. Set class-wise expected quantities in the editable table (`Component | Expected Quantity | Included | Notes`), differentiating:
   - **Positive integer** (`>0`) → required minimum quantity (`REQUIREMENT MET` or `MISSING`).
   - **Zero (`0`)** → included with no minimum (`NO MINIMUM`).
   - **Blank / `None`** → not configured (`UNCONFIGURED`).
   - **Unchecked Included (`False`)** → ignored (`EXCLUDED`).
5. Backend blocks approval unless **at least one included class has a positive integer minimum**.
6. Approve and save permanently to SQLite; uses the **exact same verification algorithm** as Method A.

Verified live screenshot: [`docs/v3_1_1_screenshots/03_manual_registration.png`](file:///D:/PCB/PCB_AOI/docs/v3_1_1_screenshots/03_manual_registration.png)

---

## 4. Missing Component Algorithm (Exact Formula)

Implemented in [`src/inspection/inventory_checker.py`](file:///D:/PCB/PCB_AOI/src/inspection/inventory_checker.py) (`InventoryChecker.compare()`):

$$\text{minimum}_c = \begin{cases} \text{expected}_c & \text{if } \text{is\_included}_c = \text{True} \land \text{expected}_c \in \mathbb{Z}_{>0} \\ 0 & \text{otherwise} \end{cases}$$

$$\text{missing}_c = \max(\text{minimum}_c - \text{detected}_c,\; 0), \qquad \text{matched}_c = \min(\text{minimum}_c,\; \text{detected}_c)$$

- Always **class-wise** (never compares only grand totals).
- **Verified examples:** `10 vs 10 → 0 missing (PASS)`, `10 vs 8 → 2 missing (REVIEW REQUIRED)`, `10 vs 15 → 0 missing (PASS)`, `10 vs 0 → 10 missing (REVIEW REQUIRED)`, `10R+5C vs 8R+7C → 2 missing resistors (REVIEW REQUIRED)`.
- **Five distinct item statuses:** `EXCLUDED`, `UNCONFIGURED`, `NO MINIMUM`, `MISSING`, `REQUIREMENT MET` (priority in that exact order for non-required checks).
- **No extra-component logic:** Detecting quantities above the configured minimum never independently causes review or rejection, and actual detected counts remain uncapped.

---

## 5. Actual Project Data Flow

```text
PCB Profile (SQLite: pcb_profiles + profile_components)
   │  (Method A: Golden Ref Image + YOLO + Human Edit + Approve)
   │  (Method B: Manual Static Table + Approve)
   ▼
New Inspection (src/app/pages/new_inspection.py)
   ├── Image validation (src/utils/validators.py)
   ├── CH-01 YOLO inference: Component_best.pt (src/ai/detection_engine.py + runtime.py)
   │     └── produces detected_counts {class_name: count} + annotated_image
   ├── Class-wise verification: InventoryChecker.compare(expected, detected_counts)
   ├── CH-02 YOLO inference (optional/combined): DeepPCB / DsPCBSD+ / HRIPCB / TDD-PCB
   ├── Decision engine: DecisionEngine.evaluate_overall(...)
   ▼
SQLite Persistence (inspections + inspection_component_results + inspection_defects)
   └── Snapshot of expected quantities, reference method, thresholds, device, verdict
   ▼
UI Results (Dashboard, History, Analytics, Reports) & Exports (PDF, XLSX, CSV, JSON)
```

---

## 6. Relevant Files & Functions

| Responsibility | File | Key Class / Function |
|---|---|---|
| Verification math & statuses | [`src/inspection/inventory_checker.py`](file:///D:/PCB/PCB_AOI/src/inspection/inventory_checker.py) | `is_required()`, `InventoryChecker.compare()`, `build_detection_only_summary()` |
| Verdict logic & priority | [`src/inspection/decision_engine.py`](file:///D:/PCB/PCB_AOI/src/inspection/decision_engine.py) | `DecisionEngine.evaluate_component_channel()`, `evaluate_circuit_channel()`, `evaluate_overall()` |
| YOLO inference wrapper | [`src/ai/detection_engine.py`](file:///D:/PCB/PCB_AOI/src/ai/detection_engine.py) | `run_component_inspection()`, `run_circuit_inspection()` |
| Model loading & GPU routing | [`src/ai/model_manager.py`](file:///D:/PCB/PCB_AOI/src/ai/model_manager.py) · [`src/ai/runtime.py`](file:///D:/PCB/PCB_AOI/src/ai/runtime.py) | `ModelManager`, `resolve_device()`, `predict()` |
| Profile registration UI | [`src/app/pages/pcb_profiles.py`](file:///D:/PCB/PCB_AOI/src/app/pages/pcb_profiles.py) | Golden & Manual registration, SHA-256 fingerprint, approval guard |
| Inspection execution UI | [`src/app/pages/new_inspection.py`](file:///D:/PCB/PCB_AOI/src/app/pages/new_inspection.py) | `render_new_inspection_page()` |
| Comparison table UI | [`src/app/components/inventory_table.py`](file:///D:/PCB/PCB_AOI/src/app/components/inventory_table.py) | `render_inventory_comparison_table()` (`Component \| Expected \| Detected \| Suspected Missing \| Status`) |
| Embedded DB & repos | [`src/database/database_manager.py`](file:///D:/PCB/PCB_AOI/src/database/database_manager.py) · [`profile_repository.py`](file:///D:/PCB/PCB_AOI/src/database/profile_repository.py) · [`inspection_repository.py`](file:///D:/PCB/PCB_AOI/src/database/inspection_repository.py) | `DatabaseManager`, `ProfileRepository`, `InspectionRepository` |
| Report exporters | [`src/utils/report_exporter.py`](file:///D:/PCB/PCB_AOI/src/utils/report_exporter.py) | `ReportExporterFactory` (`pdf`, `xlsx`, `csv`, `json`) |

---

## 7. Decision Engine Rules ([`decision_engine.py`](file:///D:/PCB/PCB_AOI/src/inspection/decision_engine.py))

Priority order (highest → lowest):
1. **`READY`** — No required channel executed.
2. **`ERROR`** — Invalid image, unavailable model, inference exception, or invalid payload.
3. **`INCOMPLETE`** — Combined mode without operator confirmation that CH-01 and CH-02 depict the same physical PCB (individual channel findings preserved).
4. **`FAIL`** — Successful CH-02 run detected `≥1` circuit defect.
5. **`INCOMPLETE`** — Combined mode missing a required channel or CH-01 returned `INCOMPLETE` (e.g., zero eligible positive-minimum classes).
6. **`REVIEW REQUIRED`** — Approved profile has `≥1` suspected missing component shortfall.
7. **`DETECTION ONLY`** — CH-01 succeeded without an approved reference profile.
8. **`PASS`** — All required channels explicitly returned `PASS` with `≥1` eligible class checked and 0 errors/defects/shortfalls.

Zero-only, excluded-only, or unconfigured references **cannot** return `PASS`. Inference failures **never** return `PASS`.

---

## 8. Database Storage (Embedded SQLite)

SQLite (`data/pcb_aoi.db`) is an **embedded relational database** (no external server required) with foreign keys and parameterized transactions:
- `pcb_profiles` & `profile_components` — store profile identity, revision, `reference_method`, `approval_status`, `golden_image_path`, and per-class expected quantities.
- `inspections`, `inspection_component_results`, `inspection_defects` — persist immutable historical snapshots (`expected_total`, `detected_total`, `matched_total`, `missing_total`, `reference_method`, `verification_policy = "V3.1 minimum quantities"`, `overall_status`, `verdict_reason`, `confidence_threshold`, `iou_threshold`, `inference_device`, `created_at`). Editing or archiving a profile never alters historical records.

---

## 9. Report Generation (`PDF`, `Excel`, `CSV`, `JSON`)

All four formats generated via `ReportExporterFactory` match the live result and SQLite record exactly (verified programmatically in this final pass, with zero active extra-component fields):
- **PDF (`reportlab`):** `297,063` bytes — contains inspection ID, `REVIEW REQUIRED`, `manual`, `resistor`, summary & comparison table.
- **Excel (`openpyxl`):** `11,521` bytes — sheets `['Summary', 'Inventory Comparison', 'Detected Components', 'Circuit Defects']` with `REVIEW REQUIRED`, `NO MINIMUM`, `MISSING`.
- **CSV:** `6,065` bytes — UTF-8-SIG tabular export matching DB values.
- **JSON:** `33,545` bytes — structured payload (`extra_qty` absent).

---

## 10. Actual Verification Results

| Verification Layer | Command / Script | Result | Notes |
|---|---|---|---|
| **Full automated pytest suite** | `python -m pytest -q` (`D:\PCB\PCB_AOI`) | **`164 passed` (`0` failed, `0` skipped, `16.69s`, exit `0`)** | Covers math, `NO MINIMUM`, golden/manual rules, migrations, dedup, GPU fallback, HTML safety |
| **Isolated Demos A–F + 4 reports** | Inline Python verification (temp SQLite DB + real RTX 4060 CUDA inference) | **`25/25 PASS` (exit `0`, `13s`)** | Verifies defaults (`0.25/0.45`), exact math, golden edit+reload, manual all-status check, `+2` shortage DB+4 exports, above-minimum `PASS`, all Demo E errors, circuit `FAIL`, combined unconfirmed `INCOMPLETE` |
| **Live browser suite (V3.1.1 baseline)** | `docs/audit_artifacts/verify_v3_1_1_ui.py` (Playwright, port `18535`) | **`79/79 PASS` (prior V3.1.1 closure run — unchanged code)** | Covers all 7 pages, 3 viewports (`1366×768`, `1440×900`, `1920×1080`), actual browser downloads, `No Minimum` filter, dashboard table no-clip |
| **Production integrity** | SHA-256 comparison | **ALL UNCHANGED** | All 5 `.pt` checkpoints + `data/pcb_aoi.db` (`188E3392...44486`) unchanged |

---

## 11. Model Limitations (Preserved from V3.2 Phase 2 Evaluation)

Frozen `Component_best.pt` evaluation on the historical `122`-image test split (`imgsz=640, conf=0.25, NMS=0.45, Match IoU=0.50`, RTX 4060 GPU; see [`phase_2_model_evaluation/BASELINE_MODEL_EVALUATION.md`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/BASELINE_MODEL_EVALUATION.md)):

- **Operational Precision:** `80.53%` · **Operational Recall:** `73.18%` · **Operational F1:** `76.68%`
- **Detection-induced false shortage proportion (Experiment A, `120` positive-GT images):** **`16.23%`** (`639 / 3,938`)
- **False `REVIEW REQUIRED` rate (Experiment A):** **`47.50%`** (`57 / 120` complete boards flagged due to detector false negatives)
- **Controlled missing verification scenarios (Experiment B):** **`9/9` correct** (`TP=4, FP=0, FN=0, TN=5`)
- **Size bottleneck:** `Tiny` (`<16² px²`) operational recall is `66.81%` vs `83.68%` on `Medium` (`32²–<96² px²`), accounting for `71.2%` of all false negatives.
- **Class imbalance & dataset caveats:** `transducer` has `0` training examples (`0.000` test AP); `heatsink` and `transformer` have `0` test GT (`NOT_EVALUABLE`); `28` tiled test images share parent boards with training/validation.

> Current missing-component verification reliability is **bounded by detector accuracy**, which is why the UI strictly labels shortages as **"suspected missing"** requiring operator review.

---

## 12. Controlled vs. Physical Validation Distinction

- **Controlled software testing (`9/9` in Phase 2, `25/25` Demos A–F here)** verifies that the arithmetic, decision engine, database, and reports behave deterministically when given known expected vs. detected counts. It does **NOT** establish `100%` physical missing-component detection accuracy.
- **Annotation-based Experiment A (`47.5%` false review rate)** uses real model inference on test-split PCB images with ground-truth counts as expected inventory.
- **Physical assembly-line validation** (reworked boards with physically removed components + real same-board CH-01/CH-02 capture pairs) has **not** been executed and remains future work.

---

## 13. Future Scope

- Extra component verification (upper-bound / unexpected-part detection).
- Position-based / misplaced component verification and spatial PCB alignment (homography).
- Detector accuracy improvements (board-grouped clean datasets, higher resolution / tiled inference, class-imbalance mitigation, rare-class data collection).
- Industrial hardware integration (camera rig, lighting, conveyor/PLC).

---

## 14. Exact Launch Command & Step-by-Step Viva Demonstration Guide

### Launch Command
```powershell
Set-Location "D:\PCB\PCB_AOI"
& "C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe" -m streamlit run src\app\main.py
```
Open `http://localhost:8501`.

### Live Demonstration Script (Use Real Images: `D:\PCB\New folder\Arduino-uno.jpg` & `D:\PCB\Dataset\archive (1)\DeepPCB\images\val\00041028.jpg`)

1. **Demo A — Golden Reference Registration:** Open **PCB Profiles → Create New Profile**, name `Arduino Uno Demo`, revision `Golden-R1`, choose **Option A — Golden Reference Image**, upload `Arduino-uno.jpg`, click **Detect Reference Components** (`45` detected across 7 classes on `cuda:0`), point out the `~61.8%` recall notice, edit one quantity (e.g., `capacitor: 15 → 16`), check approval, click **Approve & Save**. *(Explain: reusing the same image demonstrates workflow persistence, not independent generalization.)*
2. **Demo B — Manual Configuration:** Create `Arduino Uno Manual`, revision `Manual-R1`, choose **Option B — Manual Configuration**, enter positive minimums plus a `0` (`NO MINIMUM`), a blank (`UNCONFIGURED`), and an unchecked row (`EXCLUDED`), approve and save.
3. **Demo C — Suspected Missing Components (Controlled Demo):** On **New Inspection**, select a profile whose expected `resistor` or `capacitor` count is `2` higher than detected, select **Component Inspection Only**, upload `Arduino-uno.jpg`, click **Run Inspection** → show **`REVIEW REQUIRED — 2 suspected missing components`**, table columns `Component | Expected | Detected | Suspected Missing | Status`, count-based disclaimer (no invented missing boxes!), and export PDF/Excel/CSV/JSON.
4. **Demo D — Above-Minimum Pass:** Select a profile with `capacitor` minimum `13` (detected `15`) → **`PASS`** (`Requirement Met`), proving extra component verification is out of scope.
5. **Demo E — Failure Safeguards:** Run with **No Profile** → **`DETECTION ONLY`**; explain invalid-image / inference failure → **`ERROR`**; zero-only / excluded-only → **`INCOMPLETE`**.
6. **Demo F — Circuit & Combined Modes:** Switch to **Circuit Defect Inspection Only** with `DeepPCB` + `00041028.jpg` → **`FAIL`** (`9` defects). Switch to **Combined Inspection** with both images unchecked → **`INCOMPLETE`** (preserving CH-01 and CH-02 findings separately without attributing bare-board defects to the Arduino Uno).

---

## Concise Viva Examiner Summary (30-Second Pitch)

> *"PCB AOI Suite V3.1.1 is an M.Sc. Data Science desktop quality-inspection application built with Streamlit, Ultralytics YOLO11m on CUDA, and embedded SQLite. It separates two tasks: populated-board **component counting** (22-class `Component_best.pt`) and bare-board **circuit defect detection** (four dataset-specific models). For component verification, operators register a PCB profile using either a **Golden Reference Image** (auto-detected via YOLO and manually corrected before approval) or **Manual Configuration**. At inspection time, the system performs class-wise minimum-quantity verification ($\text{missing} = \max(\text{expected} - \text{detected}, 0)$) with five distinct item statuses (`REQUIREMENT MET`, `MISSING`, `NO MINIMUM`, `EXCLUDED`, `UNCONFIGURED`). Any shortfall triggers `REVIEW REQUIRED` — never claiming confirmed physical absence or location — and results are snapshotted in SQLite and exported consistently to PDF, Excel, CSV, and JSON. Phase 2 evaluation honestly showed that while the verification logic is exact (`9/9` controlled scenarios, `164/164` tests), the detector itself has `73.18%` operational recall on test images (producing a `47.5%` false-review rate on complete boards), reinforcing why human-in-the-loop review is essential. Extra-component verification, positional checking, and detector retraining remain well-scoped future work."*

---

## Minor Existing UI Observation (Non-Blocking)
- The **New Inspection** page currently shows the count-based caption (`"Count-based verification compares class quantities and does not identify physical locations of missing components."`) and `verdict_banner` (`"X suspected missing components."`), while `reference_method` is stored in SQLite and displayed in **Inspection History** and exported **PDF/Excel/CSV/JSON** reports (not in the inline **New Inspection** `Technical Details` box). No code edit was made in order to keep the frozen V3.1.1 baseline untouched.
