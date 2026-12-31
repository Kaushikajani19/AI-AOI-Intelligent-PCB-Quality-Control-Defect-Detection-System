# PCB AOI V3.2 — Phase 2: Baseline Model Evaluation Report

**Evaluation Date:** 2026-12-31  
**Baseline Application:** PCB AOI Suite V3.1.1 (Frozen)  
**Hardware / Runtime:** NVIDIA GeForce RTX 4060 Laptop GPU (`cuda:0`), Python `3.12.7`, PyTorch `2.14.1+cu126`, Ultralytics `8.4.183`  
**Protocol:** [`EVALUATION_PROTOCOL.md`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/EVALUATION_PROTOCOL.md)  
**Raw Data:** [`baseline_metrics.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/baseline_metrics.csv) · [`operational_metrics.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/operational_metrics.csv) · [`per_class_metrics.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/per_class_metrics.csv) · [`size_stratified_metrics.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/size_stratified_metrics.csv)

> [!CAUTION]
> **Evaluation Target Caveat:** Every model is reported strictly on its own dataset and class taxonomy. **No cross-dataset mAP average is computed.** Original test splits for `Component`, `HRIPCB`, and `TDD-PCB` contain confirmed overlap with training/validation sources and **cannot** be treated as unbiased unseen-board generalization metrics.

---

## 1. Regime A — Standard Low-Confidence Baseline (`conf=0.001, NMS IoU=0.7, imgsz=640`)

Matching IoU thresholds: `0.50` for mAP@50, `0.50:0.05:0.95` for mAP@50-95 (distinct from NMS IoU = `0.7`).  
Chart: [`charts/baseline_val_vs_test_map.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/charts/baseline_val_vs_test_map.png)

| Model | Evaluation Split / Subset | Cls Eval | GT Objs | P | R | F1 | mAP@50 | mAP@50-95 | Absent Classes (`N/E`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **Component** | `val_original` (125 imgs) | 19/22 | 4,566 | `0.8195` | `0.6181` | `0.7047` | `0.6815` | `0.4627` | `heatsink, transducer, transformer` |
| **Component** | `test_original` (122 imgs)* | 20/22 | 3,937† | `0.7162` | `0.6194` | `0.6643` | `0.6496` | `0.4157` | `heatsink, transformer` |
| **Component** | `test_no_parent_overlap` (94 imgs) | 20/22 | 2,796 | `0.7052` | `0.5956` | `0.6458` | **`0.6228`** | **`0.3809`** | `heatsink, transformer` |
| **DeepPCB** | `val_original` (192 imgs) | 6/6 | 1,345 | `0.9760` | `0.9567` | `0.9662` | `0.9835` | `0.7958` | — |
| **DeepPCB** | `test_original` (500 imgs) | 6/6 | 3,140 | `0.9334` | `0.9499` | `0.9415` | `0.9616` | `0.7769` | — |
| **DeepPCB** | `test_no_template_overlap` (332 imgs) | 6/6 | 2,095 | `0.9326` | `0.9454` | `0.9389` | **`0.9566`** | **`0.7730`** | — |
| **DsPCBSD+** | `val_original` (1,633 imgs) | 9/9 | 3,167 | `0.8075` | `0.7933` | `0.8003` | `0.8250` | `0.4990` | — |
| **DsPCBSD+** | `test_original` (2,006 imgs) | 9/9 | 4,007 | `0.8190` | `0.7931` | `0.8058` | `0.8276` | `0.5054` | — |
| **DsPCBSD+** | `test_no_mae5_neardup` (1,999 imgs) | 9/9 | 3,996 | `0.8189` | `0.7930` | `0.8057` | **`0.8276`** | **`0.5056`** | — |
| **HRIPCB** | `val_original` (204 imgs) | 6/6 | 824 | `0.9380` | `0.9144` | `0.9261` | `0.9244` | `0.4889` | — |
| **HRIPCB** | `test_original` (204 imgs)* | 6/6 | 882 | `0.9665` | `0.9092` | `0.9370` | `0.9292` | `0.4831` | — |
| **TDD-PCB** | `val_original` (3,414 imgs) | 6/6 | 7,009 | `0.9862` | `0.9838` | `0.9850` | `0.9878` | `0.6450` | — |
| **TDD-PCB** | `test_original` (2,134 imgs)* | 6/6 | 4,349 | `0.9834` | `0.9880` | `0.9857` | `0.9884` | `0.6476` | — |
| **TDD-PCB** | `test_dedup_exact` (2,126 imgs)* | 6/6 | 4,338 | `0.9833` | `0.9879` | `0.9856` | `0.9883` | `0.6477` | — |

*\*Contains confirmed template/parent-board overlap with training/validation — familiar-template diagnostic only.*  
*†Ultralytics `val()` auto-removed `1` duplicate label in `s14_front1.png` (`3,938 → 3,937` GT instances).*  
*Note on `max_det`: On `Component val_original`, Ultralytics `8.4.183` emitted a warning because an image contains `479` GT objects (`> max_det=300`) and automatically raised `max_det=479` during validation.*  
*Note on `DeepPCB\val\` legacy artifact (Phase 1 mystery solved!):* Our `DeepPCB test_original` per-class AP@50 (`open 0.97401, short 0.94120, mousebite 0.98118, spur 0.97893, copper 0.98560, pin_hole 0.90891, all 0.9616`) matches the pre-existing `DeepPCB\val\BoxPR_curve.png` (`0.974, 0.941, 0.981, 0.979, 0.986, 0.909, all 0.962`) to **3 decimal places across all 6 classes**, confirming that legacy folder was a test-split evaluation of `DeepPCB.pt`.

### Key Scientific Takeaways from Exposure-Filtered Subsets
- **`Component`:** Removing the 28 confirmed common parent-board tiles drops **`mAP@50-95` by `-0.0348` (`0.4157 → 0.3809`, and `-0.0818` below `val_original`!)**, proving parent-board overlap measurably inflates performance.
- **`DeepPCB`:** On the **332 genuine unseen-template test images** (`12000`, `12100`, `12300`, `90100` — absent from train/val), `mAP@50 = 0.9566` and `mAP@50-95 = 0.7730` (**only `-0.0039` mAP@50-95 drop vs. full test!**), demonstrating strong cross-template transfer within the DeepPCB binary-style domain.
- **`DsPCBSD+`:** Removing the 7 test images with `dHash=0 & pixel MAE<5.0` yields virtually identical metrics (`mAP@50-95 = 0.5056` vs `0.5054`), confirming DsPCBSD+ is the cleanest large benchmark currently available.
- **`HRIPCB` & `TDD-PCB`:** **0** unseen-template test images exist; removing 8 exact duplicate images from TDD-PCB leaves `mAP@50-95` unchanged (`0.6476 → 0.6477`) because all 10 base PCB templates remain shared.

---

## 2. Regime B — Operational Application Inference (`conf=0.25, NMS IoU=0.45, Match IoU=0.50, imgsz=640`)

Fixed-threshold one-to-one same-class greedy matching (NOT comparable to low-conf AP/mAP).  
Chart: [`charts/operational_metrics_and_count_mae.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/charts/operational_metrics_and_count_mae.png)

| Model | Test Imgs | GT | Pred | TP | FP | FN | Op Precision | Op Recall | Op F1 | Count MAE / Img | Total Bias (Pred−GT) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Component** | 122 | 3,938 | 3,579 | 2,882 | 697 | 1,056 | `0.8053` | `0.7318` | `0.7668` | **`5.074`** | **`-359`** |
| **DeepPCB** | 500 | 3,140 | 3,482 | 3,034 | 448 | 106 | `0.8713` | `0.9662` | `0.9163` | `0.852` | `+342` |
| **DsPCBSD+** | 2,006 | 4,007 | 4,268 | 3,273 | 995 | 734 | `0.7669` | `0.8168` | `0.7911` | `0.435` | `+261` |
| **HRIPCB** | 204 | 882 | 830 | 804 | 26 | 78 | `0.9687` | `0.9116` | `0.9393` | `0.363` | `-52` |
| **TDD-PCB** | 2,134 | 4,349 | 4,413 | 4,307 | 106 | 42 | `0.9760` | `0.9903` | `0.9831` | `0.057` | `+64` |

*(Note: On `Component`, `conf=0.25` predicts substantially fewer boxes than GT (`-359` net bias; `MAE = 5.074` objects/image), while `DeepPCB` slightly over-predicts (`+342` bias, largely `pin_hole` background FPs confirmed in Phase 1/2 confusion matrices).)*

---

## 3. Size-Stratified Operational Recall (`imgsz=640`, Letterbox)

Chart: [`charts/size_stratified_recall.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/charts/size_stratified_recall.png)

| Model | Tiny (`<16² px²`) | Small (`16²–<32² px²`) | Medium (`32²–<96² px²`) | Large (`≥96² px²`) |
|---|---|---|---|---|
| **Component** | **`0.6681`** (`1,514 / 2,266`, FN=`752`) | `0.8124` (`762 / 938`) | **`0.8368`** (`477 / 570`) | `0.7866` (`129 / 164`) |
| **DeepPCB** | N/A (`n=0`) | `0.9813` (`944 / 962`) | `0.9596` (`2,089 / 2,177`) | `1.0000` (`1 / 1`) |
| **DsPCBSD+** | `0.0000` (`0 / 4`) | **`0.7187`** (`465 / 647`) | `0.8170` (`1,697 / 2,077`) | **`0.8687`** (`1,111 / 1,279`) |
| **HRIPCB** | `0.9000` (`441 / 490`) | `0.9267` (`354 / 382`) | `0.9000` (`9 / 10`) | N/A (`n=0`) |
| **TDD-PCB** | `0.9600` (`24 / 25`) | `0.9893` (`2,507 / 2,534`) | `0.9922` (`1,775 / 1,789`) | `1.0000` (`1 / 1`) |

**Key observation (correlation — NOT yet proven causation):** In **both** `Component` (`0.668` tiny vs `0.837` medium, **+16.9 pts**) and `DsPCBSD+` (`0.719` small vs `0.869` large, **+15.0 pts**), smaller objects exhibit markedly lower recall than larger objects at `imgsz=640`. In `Component`, **71.2% (`752 / 1,056`) of all false negatives are Tiny objects (`<16² px²`)**. Controlled resolution/tiling ablations are required in Phase 3 to test causality.

---

## 4. Defect Model Per-Class Test AP@50 Highlights (`test_original`)
- **DeepPCB:** `copper 0.986`, `mousebite 0.981`, `spur 0.979`, `open 0.974`, `short 0.941`, **`pin_hole 0.909`** (weakest; lowest P=`0.809`).
- **DsPCBSD+:** `HB 0.975`, `BMFO 0.900`, `SH 0.891`, `OP 0.887`, `SP 0.834`, `SC 0.816`, `MB 0.791`, **`CS 0.686`**, **`CFO 0.669`** (weakest two classes — conductor scratch & conductor foreign object).
- **HRIPCB:** `missing_hole 0.995`, `short 0.973`, `open_circuit 0.960`, `spurious_copper 0.920`, `mouse_bite 0.912`, **`spur 0.815`** (weakest).
- **TDD-PCB:** All 6 classes `0.982–0.993` (inflated by 100% shared base PCB templates + 8 exact duplicate test images).
- Saved curves & confusion matrices for all 14 runs live in `val_runs/<model>_<label>/`.

---

## 5. Exact Executed Commands
- Regime A: `C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe D:\PCB\PCB_AOI\research\v3_2\phase_2_model_evaluation\scripts\run_baseline_val.py` (full per-run arguments logged in [`baseline_commands_log.json`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/baseline_commands_log.json)).
- Regime B: `C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe D:\PCB\PCB_AOI\research\v3_2\phase_2_model_evaluation\scripts\run_operational_and_errors.py`.
