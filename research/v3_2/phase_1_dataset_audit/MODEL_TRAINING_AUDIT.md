# PCB AOI V3.2 — Phase 1: Model Checkpoint & Training Audit Report

**Audit Date:** 2026-12-31  
**Project Baseline:** PCB AOI Suite V3.1.1 (Frozen — Read-Only Research Audit)  
**Primary Metadata Artifact:** [`model_metadata.json`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/model_metadata.json)  
**Inspection Script:** [`scripts/inspect_models_and_runs.py`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/scripts/inspect_models_and_runs.py)

> [!CAUTION]
> **Critical Academic Distinction:** ALL metrics embedded inside the five active `.pt` checkpoints (`train_metrics` and `train_results`) are **validation-split metrics (`split: val`)**, NOT independent held-out test-set metrics. They are **NOT** averaged across models because each model uses a separate dataset and class taxonomy. Average detection confidence is **NOT** accuracy.

---

## 1. Active Five-Model Inventory & Integrity (`VERIFIED`)

Verified against [`configs/model.yaml`](file:///D:/PCB/PCB_AOI/configs/model.yaml) and SHA-256 checksums:

| Model Key | Active Checkpoint Path | Size (MB) | SHA-256 | Arch / Scale | Params | `nc` | Training Date (ckpt) | Ultralytics | Matched Run Artifact? |
|---|---|---:|---|---|---:|---:|---|---|---|
| **Component** | `models/trained/Component/Component_best.pt` | 38.66 | `577994f66b0cf960faf6f0cb943686517a35042b9d23d4bc4330c167dce5d151` | `yolo11m` (`m`) | 20,069,970 | 22 | `2026-08-17` | `8.4.112` | **`UNVERIFIED`** (no local run dir on disk; embedded ckpt data only) |
| **DeepPCB** | `models/trained/DeepPCB/DeepPCB.pt` | 38.65 | `eb5ff1b1b3b1c971595a9e091561708b7b8b512935683a77fac1a306d8d353f8` | `yolo11m` (`m`) | 20,057,634 | 6 | `2026-07-22` | `8.4.98` | **`VERIFIED`** — `DeepPCB\DeepPCB_Output\pcb_components-3\weights\DeepPCB.pt` |
| **DsPCBSD+** | `models/trained/DsPCBSD+/DsPCBSD+.pt` | 38.66 | `6a19bfc9b3eb9c9d96df109af6698046666780475af8d5e814a03f8254e8cb8c` | `yolo11m` (`m`) | 20,059,947 | 9 | `2026-07-25` | `8.4.98` | **`VERIFIED`** — `DsPCBSD+\pcb_components-2\weights\DsPCBSD+.pt` |
| **HRIPCB** | `models/trained/HRIPCB/HRIPCB.pt` | 38.65 | `f2655114136bfed6b7e7f762d811aec1c44e8b54acac476f8cc2b60894d2756e` | `yolo11m` (`m`) | 20,057,634 | 6 | `2026-07-26` | `8.4.98` | **`VERIFIED`** — `HRIPCB\pcb_components-2\weights\HRIPCB.pt` |
| **TDD-PCB** | `models/trained/TDD-PCB/PDD-PCB-best.pt` | 38.65 | `2c11b6dd5af33e11cc9e6024557cc9856882fa3787181aa906cbf8029f2e1a37` | `yolo11m` (`m`) | 20,057,634 | 6 | `2026-08-01` | `8.4.87` | **`UNVERIFIED`** (no `results.csv` run dir; identical copy exists in `TDD-PCB\PDD-PCB-best.pt` & `models/checkpoints/`) |

**Copies in `models/checkpoints/` (`VERIFIED`):** All four defect checkpoints in `models/checkpoints/<name>/` match their `models/trained/` SHA-256 identically.

**Excluded Backup Model (NOT in 5-model benchmark):**
- `models/trained/Component/All_cercit_finetuned_best.pt` — 58 classes, `38.73 MB`, SHA-256 `bcb338380545d3779b2999cc448daa61c300e4d24c22471100c44e25e584914e`, trained `2026-08-06` for 120 epochs on `D:\Pcb Quality Inspection\infarance\ALL_cercit\data.yaml` (val P=`0.63523`, R=`0.68420`, mAP@50=`0.68912`, mAP@50-95=`0.36573`).

**Stale Registry Documentation Found (`VERIFIED`):**
- [`models/registry.yaml`](file:///D:/PCB/PCB_AOI/models/registry.yaml) is severely outdated: references non-existent `best.pt` / `component_detector_best.pt` paths, incorrectly describes `DsPCBSD+` as `"9-class PCB defect segmentation"` (all 5 active checkpoints are `task: detect`, NOT segmentation!), and omits `pin_hole` from `DeepPCB` classes.

---

## 2. Verified Training Hyperparameters (from Embedded `ckpt['train_args']`)

All 5 active models were initialized from COCO-pretrained `yolo11m.pt` (`pretrained: true`, `task: detect`, `imgsz: 640`, `batch: 8`, `device: "0"`, `amp: true`, `seed: 0`, `deterministic: true`, `split: "val"`, `patience: 30`, `optimizer: "auto"`, `cos_lr: true`, `close_mosaic: 10`, `mosaic: 1.0`, `mixup: 0.0`, `copy_paste: 0.0`, `degrees: 5.0`, `translate: 0.05`, `scale: 0.15`, `shear: 0.0`, `perspective: 0.0`, `flipud: 0.0`, `fliplr: 0.0`, `hsv_h: 0.015`, `hsv_s: 0.5`, `hsv_v: 0.3`, `erasing: 0.4`, `auto_augment: "randaugment"`, `box: 7.5`, `cls: 1.0`, `dfl: 1.5`, `weight_decay: 0.0005`, `iou: 0.7`, `max_det: 300`).

| Model | `epochs` Arg | Logged Epochs | Best Ep (mAP50-95) | Wall Time (best / last) | `workers` | Logged `data` Path (at train time) | LR Param Groups & Peak `lr/pg0` |
|---|---:|---:|---:|---|---:|---|---|
| **Component** | 100 | 100 | **92** | `3,798.9s` / `4,091.4s` (~1.14 h) | 4 | `D:\Pcb Quality Inspection\datasets\external\components_data_uncropped\data.yaml` | 3 groups (`pg0..pg2`) — resolved optimizer **`UNVERIFIED`** (likely AdamW based on 3 groups) |
| **DeepPCB** | 150 | 76 (early stop) | **46** | `1,168.3s` / `1,911.6s` (~0.53 h) | 8 | `D:\PCB\archive (1)\DeepPCB\data.yaml` | 3 groups, `max lr/pg0 = 0.000999` (`optimizer=auto`, likely AdamW — exact log `UNVERIFIED`) |
| **DsPCBSD+** | 150 | 100 (early stop) | **70** | `14,938.8s` / `22,163.0s` (~6.16 h) | 4 | `d:\PCB\archive (1)\DsPCBSD+\data.yaml` | **8 groups (`pg0..pg7`), `max lr/pg0 = 0.029975`** — clearly overrides `lr0=0.01` (`optimizer=auto`, exact resolved optimizer class `UNVERIFIED` without stdout log) |
| **HRIPCB** | 150 | 97 (early stop) | **67** | `2,143.8s` / `3,118.9s` (~0.87 h) | 4 | `D:\PCB\archive (1)\HRIPCB\data.yaml` | 3 groups, `max lr/pg0 = 0.000999` (`optimizer=auto`, likely AdamW — exact log `UNVERIFIED`) |
| **TDD-PCB** | 70 | 70 | **68** | `25,927.8s` / `26,684.8s` (~7.41 h) | 4 | `D:\Pcb Quality Inspection\Dataset\archive\TDD-PCB\data.yaml` | 3 groups (`pg0..pg2`) — resolved optimizer **`UNVERIFIED`** |

**Notable Training Configuration Findings (`VERIFIED`):**
1. **`fliplr: 0.0` and `flipud: 0.0` for ALL 5 models** (inherited from `PCB_11m_1.py` template comments designed for homography-aligned populated boards — potentially suboptimal for orientation-invariant bare-board defects and unaligned PCB photos!).
2. **Stale `data` paths in `train_args`** show `Component` and `TDD-PCB` were trained on an earlier folder path (`D:\Pcb Quality Inspection\...`), and `DeepPCB`/`DsPCBSD+`/`HRIPCB` on `D:\PCB\archive (1)\...`.
3. **Minor `args.yaml` vs `ckpt['train_args']` diff** on DeepPCB, DsPCBSD+, and HRIPCB: `warmup_bias_lr` (`0.1` in `args.yaml` vs `0.0` in ckpt) and `save_dir` (present in `args.yaml`, `None` in ckpt). All other hyperparameters match.
4. **Non-active `FineTune` runs exist** (`DeepPCB_FineTuned_V2` & `DsPCBSD+_FineTuned`, trained on `merged/data.yaml`): **neither** matches any active production checkpoint hash.
5. **Unexplained `DeepPCB\val\` directory (`VERIFIED` count match, `UNVERIFIED` checkpoint):** `D:\PCB\Dataset\archive (1)\DeepPCB\val\confusion_matrix.png` column sums match DeepPCB **`test` split** ground truth (`3,140` objects: `open=659, short=478, mousebite=586, spur=483, copper=464, pin_hole=470`) **100% exactly**, with `mAP@0.5 = 0.962` (`pin_hole` AP@0.5 drops to `0.909` due to `129` background FPs). However, no `args.yaml` or log confirms which exact checkpoint or thresholds produced it (`UNVERIFIED`).

---

## 3. Verified Validation-Split Performance (No Cross-Dataset Averaging)

Charts: [`charts/historical_validation_metrics.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/charts/historical_validation_metrics.png) | [`charts/training_curves_from_checkpoints.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/charts/training_curves_from_checkpoints.png)

> All metrics below are **best-epoch (`mAP@50-95`) validation-split metrics (`split: val`)** stored directly in each `.pt` checkpoint (and matching `results.csv` to 5 decimal places for DeepPCB, DsPCBSD+, and HRIPCB). `Derived F1` = $2PR / (P + R)$ computed strictly from the compatible checkpoint $P$ and $R$ at that same best epoch.

| Model | Dataset (`nc`) | Best Ep / Total | Precision | Recall | Derived F1 | mAP@50 | mAP@50-95 | Val Box / Cls / DFL Loss | Last-Epoch mAP@50-95 |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| **Component** | `components_data_uncropped` (22) | 92 / 100 | `0.81876` | **`0.61811`** | `0.70441` | `0.67275` | `0.45809` | `1.397 / 1.630 / 1.128` | `0.45101` |
| **DeepPCB** | `DeepPCB` (6) | 46 / 76 | `0.97592` | `0.95664` | `0.96618` | `0.98353` | `0.79619` | `0.725 / 0.788 / 0.913` | `0.66899` *(noisy val)* |
| **DsPCBSD+** | `DsPCBSD+` (9) | 70 / 100 | `0.80900` | `0.79496` | `0.80192` | `0.82647` | `0.49921` | `1.408 / 1.689 / 1.324` | `0.49026` |
| **HRIPCB** | `HRIPCB` (6) | 67 / 97 | `0.93875` | `0.91562` | `0.92704` | `0.92318` | `0.48677` | `1.661 / 1.489 / 0.904` | `0.47013` |
| **TDD-PCB** | `TDD-PCB` (6) | 68 / 70 | `0.98622` | `0.98378` | `0.98500` | `0.98791` | `0.64424` | `1.186 / 0.908 / 1.025` | `0.64323` |

### 3.1 Recovered Per-Class Validation AP@0.5 (from Verified Run `BoxPR_curve.png`)
- **DeepPCB** (`pcb_components-3/BoxPR_curve.png`, overall `0.983`): `open 0.985`, `short 0.973`, `mousebite 0.978`, `spur 0.979`, `copper 0.994`, `pin_hole 0.992`.
- **DsPCBSD+** (`pcb_components-2/BoxPR_curve.png`, overall `0.826`): `SH 0.902`, `SP 0.801`, `SC 0.852`, `OP 0.889`, `MB 0.786`, `HB 0.986`, **`CS 0.706`**, **`CFO 0.655`**, `BMFO 0.856`.
- **HRIPCB** (`pcb_components-2/BoxPR_curve.png`, overall `0.923`): `missing_hole 0.995`, `mouse_bite 0.956`, `open_circuit 0.949`, `short 0.961`, **`spur 0.814`**, **`spurious_copper 0.863`**.
- **Component & TDD-PCB:** Per-class AP curves are **`UNVERIFIED`** (no `BoxPR_curve.png` or `confusion_matrix.png` run folder present on disk).

---

## 4. Scientific Hypotheses for Weak Component Recall (`61.81%`)

Strictly separating **verified observations** from **experimental hypotheses** (none of these causes is claimed as experimentally proven yet):

| Candidate Factor | Evidence Status | Observed Measurement | How to Test in Next Phase |
|---|---|---|---|
| **1. Extreme tiny/small object scale at `imgsz=640`** | **`VERIFIED` data fact / `SUSPECTED` cause** | **82.00%** of all 29,669 Component boxes are `<32² px²` and **61.76%** (`18,325`) are `<16² px²` at 640 letterbox. Median `capacitor` = `8.4×8.1 px`, median `resistor` = `10.2×10.2 px` (~1×1 cell on YOLO11m stride-8 P3 head). | Evaluate per-class recall stratified by box size; ablate `imgsz=1024/1280` or tiled inference (SAHI) on the same checkpoint/split. |
| **2. Severe class imbalance & missing classes** | **`VERIFIED` data fact / `SUSPECTED` cause** | Ratio **`5,315.5:1`**. `transducer` has **`0` train examples**; `heatsink` & `transformer` have `0` val/test; 11/22 classes have `<20` test instances. Note: last epoch (100) showed `R=0.659, P=0.721`, indicating precision-recall tradeoff shift under `cls=1.0`. | Inspect per-class validation PR curve & confusion matrix directly from `Component_best.pt` evaluation in Phase 2. |
| **3. Disabled geometric flips (`fliplr=0, flipud=0`)** | **`VERIFIED` arg / `SUSPECTED` cause** | Flip augmentations were off (inherited from aligned-board script comment), reducing effective diversity for only 670 training images. | Controlled ablation retraining with `fliplr=0.5`, `flipud=0.5` on a clean deduplicated split. |
| **4. Overfitting gap (`train` vs `val` loss)** | **`VERIFIED` curve / `SUSPECTED` cause** | At best epoch 92: `train/box_loss=0.677` vs `val/box_loss=1.397` (**2.06×** gap); `train/cls_loss=0.662` vs `val/cls_loss=1.630` (**2.46×** gap!). | Evaluate regularization, augmentation, and dataset expansion. |
| **5. Annotation noise / boundary overhang / duplicates** | **`VERIFIED` data fact / `SUSPECTED` cause** | `233` boxes exceed `[0,1]` bounds in tiled images, `6` exact duplicate annotations, and `2` exact `train↔val` duplicates with conflicting annotations. | Clean & re-verify label consistency before benchmarking improvements. |

---

## 5. Recommended Independent Evaluation Protocol (Phase 2)

1. **Zero retraining yet:** First evaluate all 5 frozen checkpoints cleanly with fixed, documented inference settings (standard Ultralytics `val` protocol, `conf=0.001, iou=0.7` for mAP; plus application-default `conf=0.25, iou=0.45` for operational precision/recall/F1 and count MAE!).
2. **Generate missing per-class metrics** for `Component_best.pt` and `PDD-PCB-best.pt` on both `val` and `test` splits (saving confusion matrices, PR curves, and size-stratified recall!).
3. **Always report `test` metrics alongside leakage caveats:**
   - Separate **deduplicated** `test` subsets (removing the 14 TDD-PCB exact duplicate groups and noting the 5/5 Component tiled parent boards & 10/10 HRIPCB/TDD-PCB base boards).
   - For **DsPCBSD+**, explicitly specify the `test` split path (since `data.yaml` omits `test:`) and document the 45 orphan label files.
4. **Never combine into a single "system accuracy":** Report all 5 models in separate rows/tables by task, dataset, and split.
5. **For M.Sc. thesis generalization claims:** Prioritize a **board-grouped (template-disjoint) re-split** on `Component` (holding out entire parent boards!), `HRIPCB`, `TDD-PCB`, and `DeepPCB` in Phase 3.
