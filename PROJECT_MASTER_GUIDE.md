# PCB AOI Suite V3.1.1 — Master Project Guide

> **Authoritative Technical Reference & Viva Preparation Guide**  
> **Application Version:** `3.1.1` (`PCB_AOI/src/utils/constants.py`)  
> **Workspace Root:** `D:\PCB` | **Application Root:** `D:\PCB\PCB_AOI`  
> **Academic Context:** M.Sc. Data Science Final Semester Project — Marwadi University  
> **Last Updated:** 2026-12-31

---

## 1. Project Identity and Objective

| Field | Details |
| :--- | :--- |
| **Project Title** | AI-Powered Automated Optical Inspection (AOI) System for PCB Component Detection and Circuit Defect Inspection |
| **Authors** | Kaushik Ajani, Vidhi Ranpura, Isha Kakadiya, Tushar Kacha |
| **License** | MIT (`PCB_AOI/LICENSE`) |
| **Repository** | `https://github.com/kaushikajani3002-rgb/pcb-quality-inspection.git` (`main`) |
| **Objective** | Provide a local, reliable, dual-channel inspection console using YOLOv11m models and embedded SQLite persistence to verify minimum required PCB component counts (**CH-01**) and detect bare-board / circuit defects (**CH-02**) from uploaded images. |
| **Operating Mode** | Uploaded PCB images only (`PNG`, `JPG`, `JPEG`, `WEBP`, `BMP`). No hardware camera, stage motor, lighting rig, or conveyor is connected. |

---

## 2. Current Project Scope (V3.1.1)

The following capabilities are **implemented and verified in source code**:

- PCB component detection, classification (22 canonical classes), and uncapped raw counting (**CH-01**).
- Bare-board / trace / solder circuit defect detection (**CH-02**).
- Dual-mode custom PCB reference registration: **Golden Reference Image** (auto-detect + manual correction + explicit approval) and **Manual Configuration** (no image required).
- Class-wise **missing-only minimum-quantity verification** (`missing = max(expected - detected, 0)`).
- Five distinct component verification statuses: `REQUIREMENT MET`, `MISSING`, `NO MINIMUM`, `EXCLUDED`, `UNCONFIGURED`.
- Deterministic **Decision Engine** (`READY`, `PASS`, `FAIL`, `REVIEW REQUIRED`, `ERROR`, `INCOMPLETE`, `DETECTION ONLY`) with strict zero-eligible-class safeguard and operator-confirmed dual-channel correspondence.
- Embedded **SQLite** database (`data/pcb_aoi.db`) storing profiles, component inventories, inspection snapshots, raw detections, circuit defects, and settings.
- Seven-page industrial **Streamlit** console: Dashboard, PCB Profiles, New Inspection, Inspection History, Analytics, Reports, Settings.
- On-demand **PDF**, **Excel (`.xlsx`, 4 sheets)**, **CSV**, and **JSON** report generation.
- Explicit **Auto / CPU / CUDA** device selection, device-aware model caching, output-tensor device verification, and controlled single-retry CPU fallback for recoverable CUDA errors.

---

## 3. Future Scope Only (Not Implemented in Production)

The following are **explicitly excluded from the current V3.1.1 inspection verdict**:

- **Extra component verification** (active `extra_checker.py`, extra calculations, KPIs, filters, and export fields were removed in V3.1.0; kept only as historical DB column compatibility where present).
- **Position-based verification** / misplaced component detection.
- **Spatial matching & component alignment** (`src/ai/alignment.py` exists as a standalone helper and is not wired into the production inspection pipeline).
- **Industrial hardware integration** (cameras, motorized stages, lighting controllers, PLC/conveyor rigs).
- **Physical board qualification** (same-board CH-01/CH-02 image pairs and physically reworked missing-component boards).

---

## 4. Actual Technology Stack

- **Language:** Python `3.12.7`
- **Web UI Framework:** Streamlit (in-process Python UI + backend; no separate FastAPI/Flask REST server)
- **Deep Learning:** Ultralytics YOLOv11m, PyTorch (CUDA 12.6 GPU or CPU-only wheel), Torchvision
- **Computer Vision / Imaging:** OpenCV (`opencv-python`), Pillow (`PIL`)
- **Data & Visualization:** NumPy, pandas (`<3.0.0`), `pytz`, Altair
- **Database:** SQLite (`sqlite3` standard library — **embedded relational file database, not a separate database server**)
- **Reporting & Config:** ReportLab (PDF), `openpyxl` (`.xlsx`), `PyYAML`
- **Testing & QA:** `pytest`, `playwright` (Chromium), `pypdf` (PDF content validation in browser tests)
- **Separate Presentation Apps (untouched):** `D:\PCB\aoi-presentation\` (React/Vite) and `D:\PCB\presentation\index.html`

---

## 5. Verified Python and Dependency Environments

| Package | Host CUDA Env (`Python312\python.exe`) | Clean CPU Env (`.v31\minenv`) | Constraint (`requirements*.txt`) |
| :--- | :--- | :--- | :--- |
| Python | `3.12.7` | `3.12.7` | `3.12` |
| `torch` | `2.14.1+cu126` | `2.16.0+cpu` | `>=2.1` (install CPU/CUDA first) |
| `torchvision` | `0.29.1+cu126` | `0.29.2+cpu` | `>=0.16` |
| `streamlit` | `1.67.0` | `1.69.0` | `>=1.67.0,<2.0.0` |
| `ultralytics` | `8.4.183` | `8.4.268` | `>=8.4.183,<9` |
| `numpy` | `2.2.6` | `2.5.5` | `>=2.0.0,<3.0.0` |
| `pandas` | `2.2.3` | `2.3.3` | `>=2.2.0,<3.0.0` |
| `pytz` | `2026.6` | installed | `>=2024.1` |
| `opencv-python` | `5.0.0.93` | `5.1.0.95` | `>=4.9.0` |
| `Pillow` | `13.0.0` | installed | `>=10.0.0` |
| `PyYAML` | `6.0.3` | installed | `>=6.0.0,<7.0.0` |
| `reportlab` | `5.1.2` | `5.2.0` | `>=4.0.0` |
| `openpyxl` | `3.1.5` | `3.1.5` | `>=3.1.0,<4.0.0` |
| `altair` | `6.3.0` | installed | `>=5.0.0,<7.0.0` |
| `pytest` (dev) | `9.2.0` | `9.2.0` | `>=8.0.0` |
| `playwright` (dev) | `1.64.1` | `1.66.1` | `>=1.45.0` |
| `pypdf` (dev) | not installed globally | `7.4.2` | `>=5.0` (browser PDF test verification) |

> **Environment Note:** Always invoke Python 3.12 explicitly on this workstation if the default `python` on `PATH` points to an older interpreter. Keep `pandas<3.0.0` until `pandas 3.x` NumPy C-API compatibility is independently verified.

---

## 6. Complete Active Directory Structure

```text
D:\PCB\
├── PROJECT_MASTER_GUIDE.md                 # Authoritative V3.1.1 master guide
├── aoi-presentation/                       # Separate React presentation app (untouched)
├── presentation/                           # Separate HTML presentation deck (untouched)
└── PCB_AOI/                                # Core AOI application
    ├── .streamlit/config.toml              # Light industrial theme & hidden auto-nav
    ├── requirements.txt                    # Runtime dependencies (PyTorch CPU/CUDA notes)
    ├── requirements-dev.txt                # Dev/test dependencies (pytest, playwright, pypdf)
    ├── README.md                           # Quickstart, scope, and test commands
    ├── configs/
    │   ├── app.yaml                        # UI defaults & output paths
    │   ├── inference.yaml                  # Default conf=0.25, iou=0.45
    │   ├── model.yaml                      # Active YOLO weights & board mappings
    │   └── training.yaml                   # Historical training config
    ├── templates/                          # Legacy JSON board templates (preserved)
    ├── models/trained/                     # Local YOLOv11m .pt weights (excluded from review ZIP)
    ├── data/                               # Runtime SQLite DB & saved images (excluded from ZIP)
    ├── logs/inspection.log                 # Rotating/structured application log
    ├── docs/                               # Reports, viva guide, architecture, screenshots
    ├── src/
    │   ├── ai/
    │   │   ├── runtime.py                  # Device resolution, predict(), tensor check, CPU fallback
    │   │   ├── model_manager.py            # Lazy load + device/file-identity-aware cache
    │   │   ├── detection_engine.py         # CH-01 / CH-02 inference, validation, drawing
    │   │   └── alignment.py                # Standalone ORB/RANSAC helper (not wired)
    │   ├── app/
    │   │   ├── main.py                     # Entry point, settings load, page routing
    │   │   ├── components/
    │   │   │   ├── styles.py               # V3.1.1 CSS design system & .aoi-table styles
    │   │   │   ├── sidebar.py              # Grouped Material-icon sidebar (no radio circles)
    │   │   │   ├── metric_cards.py         # Headers, KPI cards, verdict banner, badges, kv rows
    │   │   │   ├── image_viewer.py         # Bounded previews & full-res enlargement dialog
    │   │   │   └── inventory_table.py      # Filterable comparison table & defect table
    │   │   └── pages/
    │   │       ├── dashboard.py            # Reconciled KPIs, trend/status charts, responsive table
    │   │       ├── pcb_profiles.py         # Option A (Golden) & Option B (Manual) CRUD
    │   │       ├── new_inspection.py       # Dual-channel inspection & correspondence workflow
    │   │       ├── history.py              # Search/filter saved runs, snapshots, exports
    │   │       ├── analytics.py            # Filtered operational charts & PCB-wise stats
    │   │       ├── reports.py              # On-demand PDF, Excel, CSV, JSON cards
    │   │       └── settings.py             # Defaults, device selector, verified runtime info
    │   ├── database/
    │   │   ├── database_manager.py         # SQLite init, FK enforcement, transactions, migrations
    │   │   ├── profile_repository.py       # Profile CRUD, revisions, approval guards
    │   │   └── inspection_repository.py    # Idempotent save, snapshots, analytics queries
    │   ├── inspection/
    │   │   ├── inventory_checker.py        # Missing-only minimum verification (5 statuses)
    │   │   ├── decision_engine.py          # Deterministic verdict & priority evaluator
    │   │   ├── inspection_engine.py        # Legacy checker orchestrator (no extra_checker)
    │   │   ├── component_counter.py        # Legacy counter helper
    │   │   ├── missing_checker.py          # Legacy template missing helper
    │   │   ├── position_checker.py         # Legacy template position helper (not active verdict)
    │   │   └── crack_checker.py            # Legacy defect formatter
    │   ├── mock/mock_results.py            # Test mock generator (not used in production UI)
    │   └── utils/
    │       ├── config_loader.py            # YAML merger & path resolver
    │       ├── constants.py                # APP_VERSION="3.1.1", statuses, policies, colors
    │       ├── validators.py               # Extension, size, magic-byte validation
    │       ├── report_exporter.py          # JSON, CSV, PDF, Excel factory & exporters
    │       ├── logger.py                   # Console & file logger
    │       ├── helper.py                   # Timestamp & image helpers
    │       ├── json_loader.py              # Legacy template loader
    │       ├── template_manager.py         # Legacy template manager
    │       └── file_manager.py             # Directory helper
    └── tests/
        ├── test_v3_1_1_regression.py       # V3.1.1 NO MINIMUM, filter, fallback & table tests
        ├── test_v3_1_regression.py         # 84-case matrix, DB, policy, device, identity tests
        ├── test_v3_regression.py           # V3 edge cases & real YOLO baseline
        ├── test_upgraded_system.py         # V2 scenario tests (missing-only updated)
        ├── benchmark_v31.py                # CPU/CUDA/Auto prediction benchmark
        ├── run_v31_ui.py                   # Isolated loopback Playwright runner
        ├── run_editor_ui.py                # Supplemental DataEditor cell-edit browser test
        └── validate_run.py / test_thresholds.py / test_workflow_scenarios.py / test_real_inference.py
```

> **Note:** `src/inspection/extra_checker.py` was **deleted** in V3.1.0 and is absent from the active codebase.

---

## 7. Seven-Page Streamlit Application

1. **Dashboard (`dashboard.py`):** Reconciled KPIs across all statuses (`Total`, `Passed`, `Failed`, `Review Required`, `Incomplete`, `Errors`, `Detection Only`, `Status Sum Check`), quick actions, integer-axis Altair trend/status/missing/defect charts, and a responsive HTML `Recent Inspections` table (`status_badge_html`) displaying complete untruncated status badges across desktop viewports.
2. **PCB Profiles (`pcb_profiles.py`):** Search/filter saved profiles, inspect golden images, edit/duplicate/archive/delete, and create profiles via Option A (Golden Reference Image) or Option B (Manual Configuration).
3. **New Inspection (`new_inspection.py`):** Five sections — Configuration, Image Input (with same-PCB correspondence checkbox in Combined mode), Advanced Settings (`conf`, `iou`, device info), Actions (`Run`, `Reset`, `Clear Images`), and Results (verdict banner, applicable KPIs, bounded previews + enlargement dialog, comparison & defect tables, report export, collapsible Technical Details).
4. **Inspection History (`history.py`):** Filter by search text, status, PCB profile, inspection mode, and date range; view immutable saved snapshots, annotated images, verification policy, correspondence metadata, and export historical reports.
5. **Analytics (`analytics.py`):** Interactive filters (date range, profile, mode, status) applied to every chart — volume over time, status distribution, suspected missing frequency, circuit defect distribution, and full-width PCB-wise statistics table. Clearly states operational pass rate is **not** model accuracy.
6. **Reports (`reports.py`):** Four aligned export cards (**PDF**, **Excel**, **CSV**, **JSON**) showing the selected inspection ID and `verification_policy`, generating bytes strictly on demand via `data/tmp_exports/` (deleted immediately in `finally:`).
7. **Settings (`settings.py`):** Persistent defaults (operator, confidence, IoU, requested device `Auto`/`CPU`/`CUDA`), active CH-01 model status, CH-02 defect model registry, non-clipped runtime environment (PyTorch, CUDA runtime, GPU name, requested vs preferred vs actual device), per-model last inference duration/fallback, and storage paths.

---

## 8. Layered Application Architecture

```mermaid
flowchart TD
    UI["Streamlit UI Layer (src/app/main.py, pages/*, components/*)"]
    AI["AI Inference Layer (model_manager.py, runtime.py, detection_engine.py)"]
    LOGIC["Verification & Decision Layer (inventory_checker.py, decision_engine.py)"]
    DB["Persistence Layer (database_manager.py, profile_repository.py, inspection_repository.py)"]
    EXP["Export & Utils Layer (report_exporter.py, validators.py, config_loader.py, constants.py)"]
    SQLITE[("SQLite File: data/pcb_aoi.db")]
    MODELS[("YOLOv11m Weights: models/trained/*.pt")]

    UI --> AI
    UI --> LOGIC
    UI --> DB
    UI --> EXP
    AI --> MODELS
    DB --> SQLITE
    EXP --> DB
```

No SQL queries reside in `main.py`. Presentation state stays in `st.session_state`, while persistent profiles, settings, and inspection snapshots live in SQLite.

---

## 9. Active YOLO Models and Class Taxonomies (`configs/model.yaml`)

| Role | Model Name | Relative Weights Path | Classes |
| :--- | :--- | :--- | :--- |
| **CH-01 Component** | `Component` | `models/trained/Component/Component_best.pt` | **22 classes:** `battery`, `button`, `buzzer`, `capacitor`, `clock`, `connector`, `diode`, `display`, `fuse`, `heatsink`, `ic`, `inductor`, `led`, `pads`, `pins`, `potentiometer`, `relay`, `resistor`, `switch`, `transducer`, `transformer`, `transistor` |
| **CH-02 Defect** | `DeepPCB` | `models/trained/DeepPCB/DeepPCB.pt` | **6 classes:** `open`, `short`, `mousebite`, `spur`, `copper`, `pin_hole` (default profile: `arduino_uno`) |
| **CH-02 Defect** | `DsPCBSD+` | `models/trained/DsPCBSD+/DsPCBSD+.pt` | **9 classes:** `SH`, `SP`, `SC`, `OP`, `MB`, `HB`, `CS`, `CFO`, `BMFO` (default profile: `esp32_devkit`) |
| **CH-02 Defect** | `HRIPCB` | `models/trained/HRIPCB/HRIPCB.pt` | **6 classes:** `missing_hole`, `mouse_bite`, `open_circuit`, `short`, `spur`, `spurious_copper` (default profile: `stm32_blue_pill`) |
| **CH-02 Defect** | `TDD-PCB` | `models/trained/TDD-PCB/PDD-PCB-best.pt` | **6 classes:** `missing_hole`, `mouse_bite`, `open_circuit`, `short`, `spur`, `spurious_copper` (default profile: `generic_pcb`) |

> **Important:** All four CH-02 models were trained on generic bare-board defect datasets rather than assembled custom PCBs. Validation metrics (`Component_best.pt` mAP50 ≈ `0.6727`, recall ≈ `0.6181`) are **validation metrics, not independent test-set metrics**. Backup 58-class weights are not used.

---

## 10. Model Selection and Routing

- CH-01 always loads the active 22-class `Component_best.pt` model and reads class names dynamically from `model.names`.
- CH-02 defect model selection is optional for custom PCB profiles. If configured on the profile, it pre-populates the selector on `New Inspection`; otherwise it defaults to `None (Unconfigured)` so the operator is never silently routed to an unrelated model.

---

## 11. Model Loading and Caching (`src/ai/model_manager.py`)

- **Lazy loading:** Models load from disk only when first needed.
- **Identity-keyed cache:** `_model_cache_v31` keys each cached model instance on:
  `(resolved_path, file_size, file_mtime_ns, self.request)`
  so changing the requested device (`Auto`/`CPU`/`CUDA`) or replacing checkpoint weights cleanly invalidates the stale cache entry.
- Each loaded model stores `_aoi_request` and `_aoi_run` (`device`, `duration_ms`, `fallback`) per instance.

---

## 12. YOLO Inference Workflow (`src/ai/detection_engine.py`, `src/ai/runtime.py`)

1. Validate uploaded image file (`extension`, `size <= 200 MB`, magic-byte header, PIL decode).
2. Load/reuse cached YOLO model matching the requested device.
3. Call `runtime.predict(model, source=img, conf=conf_slider, iou=iou_slider, imgsz=640)`.
4. Record `results[0].boxes.data.device` (output tensor device — works even for empty boxes!) and synchronized duration in `model._aoi_run`.
5. Extract uncapped bounding boxes, class IDs, class names, and confidence scores; draw annotated overlays.
6. Return structured dict containing `success`, `error`, `detected_counts`, `component_statistics` (or `defects`), `annotated_image`, `original_image`, `device`, and `runtime`. Inference exceptions are **never** swallowed into empty successful lists.

---

## 13. Golden Reference Registration (Option A)

1. Upload a known-good PCB image and set detection confidence/IoU.
2. Content-based **SHA-256 fingerprint** hashes image bytes, `conf`, `iou`, model path/name/size/`mtime_ns`, and `device_request`. Identical filename + byte length with different pixels produces a distinct digest.
3. Click **Detect Reference Components** → runs `Component_best.pt`.
4. **Zero-detection guard:** If `total_detected == 0`, displays a warning and blocks approval.
5. Operator reviews and corrects auto-detected counts (critical because validation recall is ~61.81%).
6. **Positive minimum guard:** At least one included class must have `expected_qty > 0` before approval.
7. Confirmation checkbox key incorporates `(file_fingerprint, edited_inventory_signature)`. Any quantity edit or image replacement resets confirmation automatically.
8. Save resets draft state and increments a widget nonce so approval can never carry over to a new profile.

---

## 14. Manual Reference Registration (Option B)

- Works without any golden image.
- Editable 22-class table with `Component`, `Expected Quantity`, `Included`, and `Notes`.
- Clearly distinguishes: **Blank** (`UNCONFIGURED`), **`0`** (`NO MINIMUM`), **Unchecked** (`EXCLUDED`), and **Positive integer `> 0`** (required minimum).
- Draft saves are permitted with no positive minimum; **approved** saves strictly require at least one included positive integer (enforced in both UI and `ProfileRepository`).

---

## 15. Missing-Only Verification Algorithm (`src/inspection/inventory_checker.py`)

For each class in `sorted(ref_map.keys() | det_map.keys())`:

```python
minimum = expected if (is_included is True and type(expected) is int and expected > 0) else 0
missing_count = max(minimum - detected, 0)
matched_qty = min(minimum, detected)
```

- All raw `detected_qty` values remain **uncapped** and visible.
- Comparison is strictly **class-wise**: e.g., 10 required resistors & 5 required capacitors vs 8 detected resistors & 7 detected capacitors flags **2 suspected missing resistors** (`REVIEW REQUIRED`) even though both totals equal 15.
- Higher-than-expected counts never trigger review or rejection on their own.
- Count-based verification **cannot guarantee exact inventory equality** or **localize missing parts physically**.

---

## 16. Component Verification Statuses (Priority Order)

| Priority | Condition | `item_status` | UI Badge Color | Meaning |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `is_included == False` | `EXCLUDED` | Neutral grey | Ignored during verification |
| 2 | `is_included == True` and `expected_qty is None` | `UNCONFIGURED` | Soft blue | Blank; no requirement configured |
| 3 | `is_included == True` and `expected_qty == 0` | `NO MINIMUM` | Neutral grey | Explicitly zero; imposes no minimum (V3.1.1 fix) |
| 4 | `expected_qty > 0` and `detected_qty < expected_qty` | `MISSING` | Amber | Suspected shortfall (`missing = expected - detected`) |
| 5 | `expected_qty > 0` and `detected_qty >= expected_qty` | `REQUIREMENT MET` | Green | Configured positive minimum satisfied |

---

## 17. Decision Engine and Status Priorities (`src/inspection/decision_engine.py`)

`DecisionEngine` validates inventory row types, uniqueness, totals, and consistency before trusting any summary.

**CH-01 (Component):** `ERROR` (invalid input / exception / inconsistent evidence) → `DETECTION ONLY` (no approved profile) → `INCOMPLETE` (0 positive required classes) → `REVIEW REQUIRED` (`missing_total > 0`, including 0 detections on positive reference) → `PASS` (all positive minima met).

**CH-02 (Circuit):** `ERROR` (invalid input / exception / missing defect list) → `FAIL` (`len(defects) > 0`) → `PASS` (0 detected defects).

**Combined Mode Priority Order (highest → lowest):**

| Order | First Applicable Condition | Overall Verdict |
| :---: | :--- | :--- |
| 1 | Neither channel executed | `READY` |
| 2 | Both `ERROR`, or one `ERROR` and the other `NOT_RUN` | `ERROR` |
| 3 | `images_correspondence_confirmed is not True` | `INCOMPLETE` (channel outcomes preserved) |
| 4 | Confirmed pair + CH-02 `FAIL` (even if CH-01 errored/incomplete/missing) | `FAIL` |
| 5 | Either channel `ERROR`, `NOT_RUN`, or `INCOMPLETE` | `INCOMPLETE` |
| 6 | CH-02 `PASS` + CH-01 `REVIEW REQUIRED` | `REVIEW REQUIRED` |
| 7 | CH-02 `PASS` + CH-01 `DETECTION ONLY` | `DETECTION ONLY` |
| 8 | CH-01 explicitly `PASS` **AND** CH-02 explicitly `PASS` | `PASS` |
| 9 | Defensive fallback | `INCOMPLETE` |

---

## 18. Combined Inspection Image Correspondence

- Because CH-01 and CH-02 accept independent image uploads, the operator must confirm via an **unchecked-by-default checkbox** that both images capture the same physical PCB before any combined board-level `PASS` or `FAIL` is issued.
- This is an **operator-declared assertion**; the software does not verify physical identity automatically.
- The checkbox key embeds both file hashes (`ni_corr_confirm_{nonce}_{epoch}_{ch1_hash}_{ch2_hash}`), so replacing **either** image resets confirmation automatically.
- Independent sample images (e.g., Arduino Uno + DeepPCB trace) remain viewable side-by-side with `INCOMPLETE` overall status and individual channel verdicts preserved.

---

## 19. SQLite Database Schema and Relationships (`src/database/database_manager.py`)

Embedded SQLite file (`data/pcb_aoi.db`) with `PRAGMA foreign_keys = ON` and transactional rollback via context manager:

- **`pcb_profiles`**: `profile_id` (PK), `name`, `model`, `revision`, `description`, `reference_method` (`golden_image`/`manual`), `defect_model_name`, `golden_image_path`, `approval_status` (`draft`/`approved`/`archived`), `approved_at`, `approved_by`, `is_archived`, `created_at`, `updated_at`, `UNIQUE(name, revision)`.
- **`profile_components`**: `id` (PK), `profile_id` (FK → `pcb_profiles` `ON DELETE CASCADE`), `class_name`, `expected_qty` (`NULL` or `>=0`), `is_included`, `notes`, `UNIQUE(profile_id, class_name)`.
- **`inspections`**: `inspection_id` (PK), `run_fingerprint` (`UNIQUE`), `profile_id` (FK → `pcb_profiles` `ON DELETE SET NULL`), profile snapshot fields, model/path fields, `inference_device`, `confidence_threshold`, `iou_threshold`, `expected_total`, `detected_total`, `matched_total`, `missing_total`, `defect_count`, `avg_confidence`, `processing_time_sec`, `component_status`, `circuit_status`, `overall_status`, `verdict_reason`, image names/paths, `reference_snapshot_json`, `created_at`, plus migrated nullable columns `runtime_json`, `verification_policy`, `images_correspondence_confirmed`.
- **`inspection_component_results`**: `id` (PK), `inspection_id` (FK `CASCADE`), `class_name`, `expected_qty`, `detected_qty`, `matched_qty`, `missing_qty`, `is_included`, `is_configured`, `item_status`, `notes`.
- **`inspection_defects`**: `id` (PK), `inspection_id` (FK `CASCADE`), `defect_id`, `class_id`, `class_name`, `confidence`, `x1`, `y1`, `x2`, `y2`, `center_x_pct`, `center_y_pct`.
- **`inspection_raw_detections`**: `id` (PK), `inspection_id` (FK `CASCADE`), `detection_id`, `class_id`, `class_name`, `confidence`, `x1`, `y1`, `x2`, `y2`, `center_x_pct`, `center_y_pct`.
- **`app_settings`**: `key` (PK), `value`, `updated_at`.

Fresh V3.1/V3.1.1 databases **omit** legacy `extra_total`, `extra_qty`, and `difference` columns completely.

---

## 20. Historical Verification Policy and Compatibility

- Every new inspection is stamped `verification_policy = "V3.1 minimum quantities"`.
- Legacy V2/V3 databases migrate safely in place via `ALTER TABLE` (adding nullable `runtime_json`, `verification_policy`, `images_correspondence_confirmed`).
- Historical rows keep their **original stored verdicts, reasons, and raw legacy SQL columns** untouched.
- When `verification_policy` is `NULL`, the app/exports display **`Legacy - policy unrecorded`**.
- `InspectionRepository.get_inspection()` pops deprecated `extra_total` from returned dictionaries so active UI/report schemas never emit it.

---

## 21. Device Selection and GPU Inference (`src/ai/runtime.py`)

- **Why old V3 showed `cpu`:** Before V3.1, the app read `model.device` on the loaded checkpoint, which stayed `"cpu"` even when `ultralytics` actually returned `cuda:0` output tensors!
- **Current behavior:**
  - `resolve_device(request)` maps `CPU → cpu`, `CUDA/Auto → cuda:0` (or `cpu` with fallback reason if `not torch.cuda.is_available()`).
  - `predict(model, **options)` passes `device=` explicitly, catches only recoverable CUDA errors (`OutOfMemoryError` and known CUDA device/driver messages), resets `model.predictor = None`, moves `model.to("cpu")`, retries once on CPU, records the fallback reason, and verifies `results[0].boxes.data.device`.
  - Non-recoverable errors propagate cleanly (`ERROR`, never false fallback).
  - Settings distinguishes **Requested Device**, **CUDA Available**, **Detected GPU**, **Preferred Device**, and **Actual Inference Device** (verified only after inference returns tensors).

---

## 22. CPU versus CUDA Benchmark (Historical V3.1 Independent Run)

Hardware: `NVIDIA GeForce RTX 4060 Laptop GPU`, PyTorch `2.14.1+cu126`, CUDA `12.6`, `imgsz=640`, `conf=0.25`, `iou=0.45`, 2 warm-ups + 5 measured calls (timing depends on model, image, hardware, and workstation load):

| Channel | Sample Image | Request | Tensor Device | Median (ms) | Count | Mean Conf | Peak Alloc (MiB) |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| CH-01 | `Arduino-uno.jpg` | CPU | `cpu` | 477.63 | 45 | 0.63195503 | — |
| CH-01 | `Arduino-uno.jpg` | CUDA | `cuda:0` | 43.87 | 45 | 0.63192117 | 189.52 |
| CH-01 | `Arduino-uno.jpg` | Auto | `cuda:0` | 39.26 | 45 | 0.63192117 | 245.30 |
| CH-02 | `DeepPCB/00041028.jpg` | CPU | `cpu` | 470.65 | 9 | 0.84596282 | — |
| CH-02 | `DeepPCB/00041028.jpg` | CUDA | `cuda:0` | 22.98 | 9 | 0.84592664 | 267.30 |
| CH-02 | `DeepPCB/00041028.jpg` | Auto | `cuda:0` | 21.26 | 9 | 0.84592664 | 283.47 |

Class counts and verdicts were identical across CPU and CUDA; mean confidence differences were `< 0.00004`.

---

## 23. Report Generation Architecture (`src/utils/report_exporter.py`)

`ReportExporterFactory` resolves 4 exporters inheriting `BaseReportExporter` (each declaring its own `file_extension` for `data/tmp_exports/` temp files, deleted in `finally:`):

- **JSON (`.json`):** `metadata`, `runtime`, `inventory_comparison`, `detected_components`, `circuit_defects`, `reference_snapshot` (PIL images stripped).
- **CSV (`.csv`):** Flat tabular sections for metadata, inventory comparison, detections, and defects.
- **Excel (`.xlsx`):** 4 worksheets — `Summary`, `Inventory Comparison`, `Detected Components`, `Circuit Defects`.
- **PDF (`.pdf`):** ReportLab certificate with verdict banner, metadata (including `Verification Policy` and `Same PCB Confirmed`), tables, and embedded annotated images.

---

## 24. Session-State and Duplicate Prevention

- `ni_next_id` generates a fresh unique ID per inspection attempt; `run_fingerprint = sha256(f"{inspection_id}|{input_sig}")[:32]`.
- SQLite `UNIQUE(run_fingerprint)` prevents duplicate inserts on Streamlit reruns, while intentional repeated button clicks get new IDs/fingerprints and persist independently.
- Changing PCB profile, profile `updated_at`, mode, defect model, uploaded image bytes, `conf`, `iou`, device request, or correspondence confirmation invalidates stale results back to `READY`.
- Historical inspection records store immutable snapshots so later profile edits/archiving never rewrite history.

---

## 25. Testing Methodology and Actual Results

See [V3_1_1_TEST_RESULTS.md](file:///D:/PCB/PCB_AOI/docs/V3_1_1_TEST_RESULTS.md) for the exact latest V3.1.1 executed commands, durations, counts, and exit codes. Test categories are strictly distinguished:

- **Unit & Controlled Fixtures:** Minimum-only math, `NO MINIMUM` status, decision matrix, golden fingerprints, approval guards, mock CUDA OOM fallback.
- **Isolated SQLite Integration Tests:** Fresh init, V2/V3 repeated migrations, rollback, dedup/repeat, snapshot exports.
- **Real Model Inference:** `Component_best.pt` on `Arduino-uno.jpg` (`45` detections), `DeepPCB.pt` on `00041028.jpg` (`9` defects), `test_real_inference.py` on blank synthetic canvas.
- **Live Browser Verification:** Isolated loopback Playwright Chromium run covering all 7 pages, 3 viewports (`1366×768`, `1440×900`, `1920×1080`), interactive workflows, `No Minimum` filter, untruncated Dashboard verdicts, and actual parsed PDF/XLSX/CSV/JSON downloads.
- **Not Executed:** Physical reworked/missing-component PCB testing and matched physical CH-01/CH-02 image pairs.

---

## 26. Known Technical Limitations

- Count-based verification **cannot guarantee exact component inventory equality** or identify the physical coordinates of missing parts.
- Detector **false negatives** can appear as suspected missing components (`Component_best.pt` validation recall ≈ `61.81%`).
- **Average model confidence is not accuracy**, **validation metrics are not independent test-set metrics**, and **operational pass rate is not AI model accuracy**.
- CH-02 defect models are trained on generic bare-board datasets, not custom assembled boards.
- Independent CH-01 and CH-02 sample images do **not** establish genuine same-board combined validation.
- GPU fallback was verified with fault injection, not physical VRAM exhaustion.

---

## 27. Future Development Opportunities

- Reintroduce optional extra-component detection with calibrated false-positive control.
- Wire spatial alignment (`src/ai/alignment.py`) and position-based verification using CAD/centroid coordinates.
- Curate an independent physical PCB test set with matched CH-01/CH-02 captures and real reworked missing-component faults.
- Integrate industrial camera capture, lighting control, and automated pass/fail routing.

---

## 28. Exact Installation and Launch Instructions

```powershell
# 1. Create Python 3.12 virtual environment (Windows)
& "C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe" -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install PyTorch FIRST (choose GPU CUDA 12.6 or CPU-only)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
# OR CPU-only:
# pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu

# 3. Install runtime dependencies (and optional dev/browser-validation dependencies)
pip install -r requirements.txt
pip install -r requirements-dev.txt
playwright install chromium

# 4. Launch the application
Set-Location D:\PCB\PCB_AOI
streamlit run src\app\main.py --server.address=127.0.0.1 --server.port=8501

# 5. Run automated tests
python -m pytest -q
python tests/validate_run.py
python tests/test_thresholds.py
python tests/test_workflow_scenarios.py
python tests/test_real_inference.py
```

*Historical V2/V3/V3.1 reports are preserved under `PCB_AOI/docs/` (`V3_IMPLEMENTATION_REPORT.md`, `V3_1_IMPLEMENTATION_REPORT.md`, `MISSING_ONLY_IMPLEMENTATION_REPORT.md`, `V3_1_TEST_RESULTS.md`, `V3_1_GPU_BENCHMARK.md`, `POST_UPGRADE_AUDIT.md`).*
