# PCB AOI V3.2 — Phase 2: Frozen Checkpoint Evaluation Protocol

**Protocol Date:** 2026-12-31  
**Application Baseline:** PCB AOI Suite V3.1.1 (Frozen — Read-Only)  
**Model Changes:** **NONE** (exact same five frozen YOLO11m `.pt` checkpoints verified by SHA-256 before and after evaluation)

---

## 1. Software & Hardware Runtime Environment (`runtime_metadata.json`)

| Component | Verified Value |
|---|---|
| Operating System | Windows 11 (`Windows-11-10.0.26300-SP0`) |
| Python | `3.12.7` (`C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe`) |
| PyTorch | `2.14.1+cu126` |
| CUDA Available | `True` |
| GPU Hardware | NVIDIA GeForce RTX 4060 Laptop GPU (compute capability `8.9`) |
| Actual Inference Device | `cuda:0` (`device=0`) |
| Ultralytics | `8.4.183` |
| NumPy / Pandas | `2.2.6` / `2.2.3` |
| OpenCV / Pillow / PyYAML | `5.0.0` / `13.0.0` / `6.0.3` |

---

## 2. Frozen Active Checkpoints (Pre-Evaluation SHA-256 Verified)

| Model Key | Path (`D:\PCB\PCB_AOI\...`) | `nc` | Params | SHA-256 (Matches Phase 1) |
|---|---|---:|---:|---|
| `Component` | `models/trained/Component/Component_best.pt` | 22 | 20,069,970 | `577994f66b0cf960faf6f0cb943686517a35042b9d23d4bc4330c167dce5d151` |
| `DeepPCB` | `models/trained/DeepPCB/DeepPCB.pt` | 6 | 20,057,634 | `eb5ff1b1b3b1c971595a9e091561708b7b8b512935683a77fac1a306d8d353f8` |
| `DsPCBSD+` | `models/trained/DsPCBSD+/DsPCBSD+.pt` | 9 | 20,059,947 | `6a19bfc9b3eb9c9d96df109af6698046666780475af8d5e814a03f8254e8cb8c` |
| `HRIPCB` | `models/trained/HRIPCB/HRIPCB.pt` | 6 | 20,057,634 | `f2655114136bfed6b7e7f762d811aec1c44e8b54acac476f8cc2b60894d2756e` |
| `TDD-PCB` | `models/trained/TDD-PCB/PDD-PCB-best.pt` | 6 | 20,057,634 | `2c11b6dd5af33e11cc9e6024557cc9856882fa3787181aa906cbf8029f2e1a37` |

The backup 58-class component model (`All_cercit_finetuned_best.pt`) is **excluded**.

---

## 3. Isolated Evaluation Dataset YAML Files

Generated inside `evaluation_configurations/` without modifying original dataset YAMLs:

| Dataset | Isolated Eval YAML | Train | Val | Test | Classes |
|---|---|---|---|---|---|
| Component | `evaluation_configurations/Component_eval.yaml` | `D:\PCB\components_data_uncropped\train\images` (670) | `...\valid\images` (125) | `...\test\images` (122) | 22 exact checkpoint names |
| DeepPCB | `evaluation_configurations/DeepPCB_eval.yaml` | `D:\PCB\Dataset\archive (1)\DeepPCB\images\train` (808) | `...\images\val` (192) | `...\images\test` (500) | 6 exact checkpoint names |
| DsPCBSD+ | `evaluation_configurations/DsPCBSD+_eval.yaml` | `D:\PCB\Dataset\archive (1)\DsPCBSD+\images\train` (6,575) | `...\images\val` (1,633) | `...\images\test` (2,006) | 9 exact checkpoint names |
| HRIPCB | `evaluation_configurations/HRIPCB_eval.yaml` | `D:\PCB\Dataset\archive (1)\HRIPCB\images\train` (978) | `...\images\val` (204) | `...\images\test` (204) | 6 exact checkpoint names |
| TDD-PCB | `evaluation_configurations/TDD-PCB_eval.yaml` | `D:\PCB\Dataset\archive (1)\TDD-PCB\images\train` (5,120) | `...\images\val` (3,414) | `...\images\test` (2,134) | 6 exact checkpoint names |

Validation splits are **never** substituted for missing test paths.

---

## 4. Two Strictly Separated Evaluation Regimes

### Regime A — Standard Low-Confidence Baseline Evaluation (`model.val()`)
Used to compute unbiased threshold-swept object detection metrics (PR curves, mAP@50, mAP@50-95, F1-confidence curve):

| Parameter | Value | Purpose |
|---|---|---|
| `imgsz` | `640` | Matches training input resolution and app default |
| `conf` | `0.001` | Standard low confidence floor for full PR curve integration |
| `iou` (**NMS IoU**) | `0.7` | Non-maximum suppression duplicate-box suppression threshold (matches `train_args.iou`) |
| **Metric Matching IoU** | `0.50` (for AP@50) and `0.50:0.05:0.95` (10 thresholds for mAP@50-95) | Ground-truth-to-prediction IoU matching thresholds — **distinct from NMS IoU (`0.7`)** |
| `batch` | `16` | Evaluation batch size on RTX 4060 Laptop GPU |
| `max_det` | `300` | Matches `train_args.max_det` *(note: check impact on dense Component images up to 725 GT objects!)* |
| `half` | `False` | FP32 inference consistency |
| `agnostic_nms` | `False` | Class-specific NMS |
| `rect` | `True` (Ultralytics `val()` default) | Rectangular padded batching — documented explicitly |
| `split` | `"val"` and `"test"` (run separately) | Historical-split baseline diagnostic |

**Note on Absent Classes in Aggregate Metrics:** Ultralytics aggregates `mAP50`, `mAP50-95`, `P`, and `R` over `stats['ap_class_index']` — i.e., **only classes that have ≥1 ground-truth instance in the evaluated split**. Classes with `0` GT instances are marked `NOT EVALUABLE` in `per_class_metrics.csv`.

### Regime B — Operational Application Inference Evaluation (`model.predict()` + Fixed-Threshold 1-to-1 Matching)
Matches actual verified defaults in `configs/inference.yaml` and `src/ai/detection_engine.py`:

| Parameter | Value |
|---|---|
| `imgsz` | `640` |
| `conf` | `0.25` (from `configs/inference.yaml`) |
| `iou` (**NMS IoU**) | `0.45` (from `configs/inference.yaml`) |
| `max_det` | `300` (Ultralytics default) |
| **Metric Matching IoU** | `0.50` (primary); greedy confidence-sorted one-to-one **same-class** matching against GT boxes |
| Bounding-box clipping | Original GT boxes clipped to `[0.0, 1.0]` **in memory only** for matching (matching Ultralytics loader behavior); original `.txt` files untouched |

**Operating-point metrics reported separately from Regime A:** TP, FP, FN, Precision, Recall, F1, mean absolute detection count error (MAE), class-wise count error. **Confidence-truncated outputs are NOT treated as standard AP/mAP.**

---

## 5. Evaluation Targets & Independence Distinction

We explicitly distinguish three non-equivalent evaluation targets:
- **Target A — Familiar PCB designs / templates:** Images drawn from the same board designs/templates seen during training (e.g., `HRIPCB`, `TDD-PCB`, `DeepPCB`, `Component` tiled boards).
- **Target B — Unseen physical boards:** New physical PCB units (possibly same design/model or different capture).
- **Target C — Unseen PCB designs / templates:** Completely held-out board designs/models absent from training and validation.

**No retrospective split** can make an already-trained model forget images it trained on. Therefore, ALL baseline test evaluations in Phase 2 are explicitly labeled **historical-split baseline diagnostics**, with exposure-filtered subsets reported separately where supported.

---

## 6. Annotation Handling & Known Limitations

- **Out-of-bounds boxes (`Component`):** `233` boxes exceed `[0, 1]` beyond `1e-4` (232/233 in `1024×1024` tiles, max overshoot `0.17090`). Ultralytics `Verify` / dataset loader clips normalized coordinates to `[0, 1]` in memory without modifying source files; our operational evaluation applies the identical in-memory clip and records affected image IDs in `COMPONENT_ERROR_ANALYSIS.md`.
- **`Component` dense-image `max_det=300` limit:** Some images contain up to **`725`** GT components (`> 300`). This caps achievable recall on those dense images under both `val()` and default `predict()` and is explicitly measured in our error analysis.
- **DsPCBSD+ `45` orphan test label files:** No matching images exist; ignored during image-based evaluation and logged.
- **Size-category definition (at `imgsz=640` letterbox):** `Tiny` (`area_640 < 16² = 256 px²`), `Small` (`256–<1024 px²`), `Medium` (`1024–<9216 px²`), `Large` (`>= 9216 px²`).
- **Missing-only verification experiments:** Strictly separate **Experiment A** (real model detection-induced false shortages vs. GT image counts) from **Experiment B** (controlled shortage scenarios with defined true shortages). Neither represents verified physical manufacturing defects.
