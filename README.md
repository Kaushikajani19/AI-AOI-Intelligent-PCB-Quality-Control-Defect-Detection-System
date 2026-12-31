# PCB AOI Suite (3.1.1) — AI-Powered PCB Quality Inspection System

A local, reliable **Automated Optical Inspection (AOI)** desktop web application built with **Streamlit**, **YOLOv11**, and **SQLite** for:

- **CH-01 — Component Detection & Class-Wise Count-Based Inventory Verification** (`Component_best.pt`, 22 classes)
- **CH-02 — Circuit Defect Detection** (`DeepPCB`, `DsPCBSD+`, `HRIPCB`, `TDD-PCB`)

> **Important Scope Notice:** This application operates exclusively on uploaded PCB images (`PNG`, `JPG`, `JPEG`, `WEBP`, `BMP`). No physical camera, lighting controller, stage motor, or conveyor hardware is connected. Inventory verification is **class-wise count-based** — it does **not** perform spatial matching, homography alignment, or physical missing-part localization.

---

## V3.1.1 stabilization notes

- **Explicit `NO MINIMUM` status (`DEF-01`):** Included classes with `expected_qty == 0` now display **`NO MINIMUM`** (neutral grey badge) with a dedicated **`No Minimum`** filter option — distinct from **`REQUIREMENT MET`** (positive minimum satisfied), **`MISSING`**, **`EXCLUDED`**, and **`UNCONFIGURED`**.
- **Untruncated Dashboard verdicts (`DEF-04`):** `Recent Inspections` now uses a responsive table with status pills so every verdict badge (`PASS`, `FAIL`, `REVIEW REQUIRED`, `ERROR`, `INCOMPLETE`, `DETECTION ONLY`) displays completely at `1366×768`, `1440×900`, and `1920×1080`.
- **Master guide & dependency docs (`DEF-02`, `DEF-05`):** Rewrote `PROJECT_MASTER_GUIDE.md` to match the live V3.1.1 architecture and updated `requirements.txt` comments (tested with `pandas 2.2.3 + numpy 2.2.6` on host CUDA and `pandas 2.3.3 + numpy 2.5.5` on clean CPU env). `pypdf` is in `requirements-dev.txt` for PDF content verification during browser report testing.
- **Code cleanup (`DEF-03`):** Removed stray `Definition_File_Init: None` annotation from `src/inspection/inspection_engine.py`.

## V3.1.0 minimum quantities

Use a manual inventory or detect a known-good golden image, correct its counts and confirm approval. At least one included positive integer is required. Blank, excluded and zero rows impose no minimum. For each required class, suspected missing = max(expected - detected, 0). Ten required resistors and eight detected leave two suspected missing even if another class exceeds its minimum. All detections remain visible. Higher counts alone have no verdict effect because the approved quantities specify lower bounds. Spurious detections could otherwise cause unnecessary reviews and can still mask a shortage.

The system cannot guarantee exact component inventory equality.

The system cannot identify the physical location of a missing component using count-based verification.

YOLO false negatives can produce suspected missing findings.

The current model's validation metrics are not independent real-world verification results.

Extra component detection and position-based verification are future enhancements.

## V3.1 validation

Start in New Inspection. Choose Auto, CPU or CUDA under Settings and save defaults. Auto requests CUDA when available. A device becomes verified only after an inference returns output tensors. Verify the fallback message if execution uses CPU. After replacing either combined image, confirm the pair again only if it represents the same physical board.

Use the [implementation report](docs/V3_1_IMPLEMENTATION_REPORT.md), [test evidence and exact setup commands](docs/V3_1_TEST_RESULTS.md) and [GPU measurements](docs/V3_1_GPU_BENCHMARK.md) for the current baseline. The browser suite requires the two external sample paths listed in the test report and a free loopback port 18532. A review ZIP requires separately supplied local model files.

## Key Features (3.1.1)

1. **Dual-Mode PCB Profile Management**
   - **Option A — Golden Reference Image:** Upload a known-good PCB image, auto-detect component counts with `Component_best.pt`, review/correct counts, and approve with explicit confirmation.
     - Content-based **SHA-256 fingerprint** (image bytes + confidence + IoU + active model identity).
     - **Zero-detection guard:** blocks approving an empty golden reference.
     - Editing any quantity or replacing the image automatically resets approval and requires re-confirmation.
   - **Option B — Manual Configuration:** Create approved profiles without uploading a golden image.
   - Distinguishes clearly between **Blank (`Not Configured`)**, **`0` (`No minimum`)**, and **Unchecked (`Excluded`)**.
   - Full CRUD: search, filter, view, edit, duplicate, archive/restore, and confirmed delete.

2. **Persistent SQLite Storage (`data/pcb_aoi.db`)**
   - Independent reference inventories and PCB revisions.
   - Backward-compatible schema migrations (including `images_correspondence_confirmed`).
   - Historical inspections store immutable snapshots of expected counts, model names, thresholds, and verdict reasons.
   - `run_fingerprint` idempotency prevents duplicate database records across Streamlit reruns while allowing intentional repeated inspections.

3. **Decision Engine**
   - Official statuses: `READY`, `PASS`, `FAIL`, `REVIEW REQUIRED`, `ERROR`, `INCOMPLETE`, `DETECTION ONLY`.
   - **V3.1 positive minimum safeguard:** approved profiles with zero eligible classes (`is_included == True` and `expected_qty > 0`) return `INCOMPLETE`, never `0/0 PASS`.
   - **Combined-mode strict `PASS`:** requires explicit `PASS` from **both** CH-01 and CH-02.
   - **Dual-channel validity:** in Combined Inspection, if the operator does not confirm that CH-01 and CH-02 belong to the same physical PCB, no combined board-level `PASS` or `FAIL` is emitted (`INCOMPLETE` with individual channel findings preserved).

4. **Seven-Page Industrial Light UI**
   - Deep navy grouped sidebar (`#0F172A`) with Material icons (no radio circles).
   - **Dashboard:** reconciled KPIs across all persisted statuses, quick actions, integer-axis Altair charts, and recent inspections.
   - **PCB Profiles**, **New Inspection**, **Inspection History**, **Analytics** (interactive filters reflected in every chart), **Reports**, and **Settings** (distinguishes CUDA availability, preferred device, and actual verified runtime device).

5. **On-Demand Multi-Format Exports**
   - **PDF** (with embedded annotated images), **Excel (`.xlsx`, 4 sheets)**, **CSV**, and **JSON** (image objects safely excluded).
   - Project-local temporary export buffer (`data/tmp_exports/`) cleaned immediately after generation.

---

## Deep Learning Models (`configs/model.yaml`)

| Role | Model Name | Weights Path | Classes |
| :--- | :--- | :--- | :--- |
| **CH-01 Component Detector** | `Component` | `models/trained/Component/Component_best.pt` | 22 PCB component classes |
| **CH-02 Defect Detector** | `DeepPCB` | `models/trained/DeepPCB/DeepPCB.pt` | 6 classes (mapped to `arduino_uno`) |
| **CH-02 Defect Detector** | `DsPCBSD+` | `models/trained/DsPCBSD+/DsPCBSD+.pt` | 9 classes (mapped to `esp32_devkit`) |
| **CH-02 Defect Detector** | `HRIPCB` | `models/trained/HRIPCB/HRIPCB.pt` | 6 classes (mapped to `stm32_blue_pill`) |
| **CH-02 Defect Detector** | `TDD-PCB` | `models/trained/TDD-PCB/PDD-PCB-best.pt` | 6 classes (mapped to `generic_pcb`) |

> Note: All configured defect models were trained on generic bare-board defect datasets rather than custom assembled boards. Selecting a defect model is optional for custom PCB profiles.

---

## Installation (Python 3.12)

1. **Create & Activate a Virtual Environment**
   ```powershell
   & "C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe" -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install PyTorch FIRST (choose GPU CUDA 12.6 or CPU-only)**
   - **NVIDIA GPU (CUDA 12.6):**
     ```powershell
     pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
     ```
   - **CPU-only:**
     ```powershell
     pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
     ```

3. **Install Runtime Dependencies**
   ```powershell
   pip install -r requirements.txt
   ```
   > `requirements.txt` pins `pandas>=2.2.0,<3.0.0`, `pytz>=2024.1`, `numpy>=2.0.0,<3.0.0`, and includes `openpyxl>=3.1.0,<4.0.0` for `.xlsx` exports. Tested with `pandas 2.2.3 + numpy 2.2.6` (host CUDA) and `pandas 2.3.3 + numpy 2.5.5` (clean CPU env). `pypdf>=5.0` lives in `requirements-dev.txt` for automated browser PDF verification.

4. **Optional — Development & Testing Dependencies**
   ```powershell
   pip install -r requirements-dev.txt
   playwright install chromium
   ```

---

## Launch Commands

```powershell
# Launch the V3.1 Streamlit application
C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe -m streamlit run src\app\main.py --server.port 8501
```

Or with your activated virtual environment:
```powershell
streamlit run src/app/main.py
```

Open **`http://localhost:8501`**.

---

## Automated Testing

```powershell
# Run all V2, V3 and V3.1 tests with isolated databases
python -m pytest -q
python tests/run_v31_ui.py
python -m tests.benchmark_v31

# Run legacy verification scripts
python tests/validate_run.py
python tests/test_thresholds.py
python tests/test_workflow_scenarios.py
python tests/test_real_inference.py
```

---

## Repository Structure

```text
PCB_AOI/
├── .streamlit/config.toml              # V3 light theme & navigation settings
├── configs/                            # Split YAML configuration (app, inference, model, training)
├── templates/                          # Legacy board JSON templates (preserved)
├── models/trained/                     # Active YOLOv11m .pt weights (not included in review ZIP)
├── data/                               # Local SQLite DB & saved images (created at runtime)
├── docs/                               # Architecture, audit, viva & V3 reports + screenshots
├── src/
│   ├── ai/                             # model_manager.py, detection_engine.py
│   ├── app/
│   │   ├── main.py                     # Entry point & page routing
│   │   ├── components/                 # styles, sidebar, metric_cards, image_viewer, inventory_table
│   │   └── pages/                      # dashboard, pcb_profiles, new_inspection, history, analytics, reports, settings
│   ├── database/                       # database_manager, profile_repository, inspection_repository
│   ├── inspection/                     # inventory_checker, decision_engine, inspection_engine
│   └── utils/                          # report_exporter, validators, config_loader, constants, logger
├── tests/                              # test_v3_regression.py, test_upgraded_system.py, legacy scripts
├── requirements.txt
└── requirements-dev.txt
```

---

## Authors & License

- **Kaushik Ajani**, **Vidhi Ranpura**, **Isha Kakadiya**, **Tushar Kacha**
- Distributed under the MIT License (`LICENSE`).
