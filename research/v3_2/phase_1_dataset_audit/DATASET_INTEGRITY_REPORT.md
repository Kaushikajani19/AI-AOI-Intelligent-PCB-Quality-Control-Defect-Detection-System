# PCB AOI V3.2 — Phase 1: Scientific Dataset Integrity Report

**Audit Date:** 2026-12-31  
**Project Baseline:** PCB AOI Suite V3.1.1 (Frozen — Read-Only Research Audit)  
**Output Directory:** `D:\PCB\PCB_AOI\research\v3_2\phase_1_dataset_audit\`  
**Reproducible Script:** [`scripts/audit_datasets.py`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/scripts/audit_datasets.py)

> [!IMPORTANT]
> **Read-Only Scientific Guarantee:** No dataset images, labels, splits, YAML files, model weights, or production application files were modified, deleted, relabeled, or retrained during this audit. All findings are strictly classified as **`VERIFIED`** (directly measured or confirmed from on-disk artifacts), **`SUSPECTED`** (strong indicator requiring manual visual or provenance review), or **`UNVERIFIED`** (missing metadata/provenance).

---

## 1. Executive Summary

We independently audited all **5 active YOLO object-detection datasets** totaling **24,685 images** and **87,443 annotated bounding-box instances** across `train`, `val`, and `test` splits (`Component`, `DeepPCB`, `DsPCBSD+`, `HRIPCB`, `TDD-PCB`). The backup 58-class component model/dataset is excluded from this benchmark.

| Dataset | Images (Tr / Va / Te) | Objects (Total) | Classes (`nc`) | Exact Cross-Split Dup Groups | Shared Board/Parent IDs Cross-Split | Annotation Issues | Test-Split Suitability Verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| **Component** | `670 / 125 / 122` (`917`) | `29,669` | `22` | **2** (`VERIFIED`) | **5 / 5** tiled parent boards (`VERIFIED`) | `239` | **NOT SUITABLE AS-IS** — requires deduplication, parent-board grouped re-split & rare-class audit |
| **DeepPCB** | `808 / 192 / 500` (`1,500`) | `10,013` | `6` | `0` | **7** template prefixes (`VERIFIED`) | `0` | **INVESTIGATE** — clean files/labels, but template-board families cross splits |
| **DsPCBSD+** | `6,575 / 1,633 / 2,006` (`10,214`) | `20,191` | `9` | `0` | `0` (heuristic); `178` dHash=0 (`SUSPECTED`) | `45` (orphan test labels) | **SUITABLE WITH CAVEATS** — review `178` dHash=0 pairs & `45` orphan test labels; add `test:` to YAML |
| **HRIPCB** | `978 / 204 / 204` (`1,386`) | `5,906` | `6` | `0` | **10 / 10** base PCB IDs (`VERIFIED`) | `0` | **NOT SUITABLE FOR CROSS-BOARD GENERALIZATION** — all 10 base boards appear in train, val & test |
| **TDD-PCB** | `5,120 / 3,414 / 2,134` (`10,668`) | `21,664` | `6` | **14** (`38` redundant imgs, `VERIFIED`) | **10 / 10** base PCB IDs (`VERIFIED`) | `0` | **NOT SUITABLE AS-IS** — confirmed exact cross-split duplicates & all 10 base boards cross splits |

---

## 2. Verified Active Dataset Locations & Provenance

| Dataset | Active Root Path | `data.yaml` Path | Layout | Dataset YAML Issues | Source / Version Provenance |
|---|---|---|---|---|---|
| **Component** | `D:\PCB\components_data_uncropped` | `D:\PCB\components_data_uncropped\data.yaml` | `<split>/{images,labels}` (`valid` for val) | Valid relative paths (`../train/images`, `../valid/images`, `../test/images`) | **`UNVERIFIED`** — no `README.dataset.txt` / Roboflow metadata inside folder; mix of `PCBA_*` (478 imgs), `1024×1024` tiles (190 imgs), `pcb_*` (53 imgs), and named board photos (`arduinomega`, `rpi3b`, `s11`–`s26`, etc.) |
| **DeepPCB** | `D:\PCB\Dataset\archive (1)\DeepPCB` | `D:\PCB\Dataset\archive (1)\DeepPCB\data.yaml` | `{images,labels}/<split>` | **Stale path:** `D:\PCB\archive (1)\DeepPCB\...` instead of `D:\PCB\Dataset\archive (1)\DeepPCB\...` (`VERIFIED`) | **`UNVERIFIED`** locally (no README/license file); filenames match public DeepPCB naming (`<5-digit-board><idx>_test.jpg`) |
| **DsPCBSD+** | `D:\PCB\Dataset\archive (1)\DsPCBSD+` | `D:\PCB\Dataset\archive (1)\DsPCBSD+\data.yaml` | `{images,labels}/<split>` | **Stale path** + **omits `test:` key** despite `images\test` & `labels\test` existing (`VERIFIED`) | **`UNVERIFIED`** locally (no README/license file) |
| **HRIPCB** | `D:\PCB\Dataset\archive (1)\HRIPCB` | `D:\PCB\Dataset\archive (1)\HRIPCB\data.yaml` | `{images,labels}/<split>` | **Stale path** + **omits `test:` key** despite `images\test` & `labels\test` existing (`VERIFIED`) | **`UNVERIFIED`** locally (no README/license file); 10 base PCB IDs (`01`, `04`–`12` pattern) |
| **TDD-PCB** | `D:\PCB\Dataset\archive (1)\TDD-PCB` | `D:\PCB\Dataset\archive (1)\TDD-PCB\data.yaml` | `{images,labels}/<split>` | **Stale path** (`path: TDD-PCB`, `D:\PCB\archive (1)\TDD-PCB\...`) (`VERIFIED`) | **`UNVERIFIED`** locally; shares the same 10 base PCB naming scheme (`01`, `04`, `05`, `06`, `07`, `08`, ...) with lighting/rotation augmentations (`l_light_*`, `light_*`, `rotation_90_*`, `rotation_270_*`) |

**Excluded non-active datasets discovered in workspace (for provenance clarity only):**
- `D:\PCB\Dataset\Component_Model\data.yaml` (`nc: 23` vs `22` class names — internal mismatch!)
- `D:\PCB\Dataset\archive (1)\merged\data.yaml` (6-class merged defect set used by non-active `FineTune` experiments)
- `D:\PCB\Dataset\Components.v1i.yolov11`, `PCB Components Detection.v6i.yolov11`, `PCB Components.v2i.yolov11` (contain Roboflow READMEs, not active in `configs/model.yaml`)
- `D:\PCB\results\results` (2,006 images + labels — matches DsPCBSD+ test split count; appears to be an inference output directory)

**Class name consistency (`VERIFIED`):** For all **5/5** active datasets, `data.yaml` class count and ordered class names match the corresponding active `.pt` checkpoint `model.names` **exactly**.

---

## 3. Actual Split Counts vs. Historically Reported Counts

Source: [`dataset_summary.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/dataset_summary.csv) | Chart: [`charts/split_distribution.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/charts/split_distribution.png)

| Dataset | Split | Actual Images | Reported Images | Diff | Label Files | Objects | Empty Labels | Missing Labels | Orphan Labels | Corrupt Images | Avg Obj/Img |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Component | train | 670 | 670 | 0 | 670 | 21,165 | 12 | 0 | 0 | 0 | 31.590 |
| Component | val (`valid`) | 125 | 125 | 0 | 125 | 4,566 | 3 | 0 | 0 | 0 | 36.528 |
| Component | test | 122 | 122 | 0 | 122 | 3,938 | 2 | 0 | 0 | 0 | 32.279 |
| DeepPCB | train | 808 | 808 | 0 | 808 | 5,528 | 0 | 0 | 0 | 0 | 6.842 |
| DeepPCB | val | 192 | 192 | 0 | 192 | 1,345 | 0 | 0 | 0 | 0 | 7.005 |
| DeepPCB | test | 500 | 500 | 0 | 500 | 3,140 | 0 | 0 | 0 | 0 | 6.280 |
| DsPCBSD+ | train | 6,575 | 6,575 | 0 | 6,575 | 13,017 | 0 | 0 | 0 | 0 | 1.980 |
| DsPCBSD+ | val | 1,633 | 1,633 | 0 | 1,633 | 3,167 | 0 | 0 | 0 | 0 | 1.939 |
| DsPCBSD+ | test | 2,006 | 2,006 | 0 | **2,051** | 4,007 | 0 | 0 | **45** | 0 | 1.998 |
| HRIPCB | train | 978 | 978 | 0 | 978 | 4,200 | 0 | 0 | 0 | 0 | 4.294 |
| HRIPCB | val | 204 | 204 | 0 | 204 | 824 | 0 | 0 | 0 | 0 | 4.039 |
| HRIPCB | test | 204 | 204 | 0 | 204 | 882 | 0 | 0 | 0 | 0 | 4.324 |
| TDD-PCB | train | 5,120 | 5,120 | 0 | 5,120 | 10,306 | 0 | 0 | 0 | 0 | 2.013 |
| TDD-PCB | val | 3,414 | 3,414 | 0 | 3,414 | 7,009 | 0 | 0 | 0 | 0 | 2.053 |
| TDD-PCB | test | 2,134 | 2,134 | 0 | 2,134 | 4,349 | 0 | 0 | 0 | 0 | 2.038 |

- **`VERIFIED`:** All 15 historical image split counts match disk exactly (`diff = 0`).
- **`VERIFIED`:** Zero corrupted/unreadable images and zero missing label files across all 24,685 images.
- **`VERIFIED`:** Only `Component` contains empty label files (**17 total**: 12 train, 3 val, 2 test). **16 of 17** belong to `1024×1024` cropped tile images (`00001__1024__*`, `00025__1024__*`, `00055__1024__*`) — i.e., **likely background/bare-substrate tiles** from larger PCBs, though whether any contain unlabeled components requires manual visual verification (`SUSPECTED` legitimate negatives vs. missed annotations).
- **Split ratio observation (`VERIFIED`):** `TDD-PCB` uses an unusual **48.0% / 32.0% / 20.0%** train/val/test split; `DeepPCB` uses **53.9% / 12.8% / 33.3%**.

---

## 4. Annotation Integrity Findings

Source: [`annotation_issues.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/annotation_issues.csv) (Total logged: **284 issues**)

| Dataset | Issue Type | Count | Status | Representative Example & Explanation |
|---|---|---:|---|---|
| **Component** | `box_exceeds_image_bounds` (`> 1e-4` tol.) | **233** | `VERIFIED` | Across 98 files (163 train, 37 val, 33 test). **232 / 233** occur inside `1024×1024` sliding-window tile images (e.g., `00001__1024__0___0.txt` L2: `x2=1.02071`; max overshoot `0.17090`). Consistent with unclipped tiling boundary coordinates. Ultralytics clips boxes to `[0, 1]` during loading, but boundary-clipped parts may have distorted box centers. |
| **Component** | `exact_duplicate_annotation` | **6** | `VERIFIED` | Identical `(cls, cx, cy, w, h)` repeated in same label file (e.g., `train/s15_back2.txt` L196: `cls=10`). |
| **DsPCBSD+** | `orphan_label_file` | **45** | `VERIFIED` | In `labels/test/` with no corresponding image in `train/`, `val/`, or `test/` (e.g., `0014089.txt`, `0032075.txt`). Safe for evaluation only if ignored when iterating images, but indicates 45 missing test images or leftover label files. |
| **DeepPCB** | All checks | **0** | `VERIFIED` | Clean YOLO annotations (0 out-of-range, 0 duplicates, 0 format errors). |
| **HRIPCB** | All checks | **0** | `VERIFIED` | Clean YOLO annotations. |
| **TDD-PCB** | All checks | **0** | `VERIFIED` | Clean YOLO annotations (note: format clean, but see Section 6 for duplicate images with different box coordinates!). |

Zero issues across all 5 datasets for: `wrong_token_count`, `polygon_or_extra_values`, `non_numeric_value`, `non_finite_value`, `non_integer_class_id`, `invalid_class_id`, `non_positive_wh`, `near_duplicate_annotation_iou99` (beyond exact duplicates), `corrupted_image`, `missing_label_file`.

---

## 5. Class Distribution Analysis

Source: [`class_distribution.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/class_distribution.csv)  
Charts: [`charts/component_class_imbalance.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/charts/component_class_imbalance.png) | [`charts/defect_class_distributions.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/charts/defect_class_distributions.png)

### 5.1 Imbalance Ratios (Max/Min Non-Zero Object Count)

| Dataset | All Splits | Train | Test | Assessment |
|---|---:|---:|---:|---|
| **Component (22 cls)** | **5,315.5 : 1** | 3,887.5 : 1 | 334.25 : 1 | **EXTREME imbalance** (`VERIFIED`) — top 3 classes (`capacitor` 35.83%, `resistor` 33.87%, `ic` 11.13%) = **80.83%** of all boxes |
| **DsPCBSD+ (9 cls)** | 5.19 : 1 | 4.84 : 1 | 6.81 : 1 | Moderate imbalance (`SP=4,568` vs `SH=880`) |
| **DeepPCB (6 cls)** | 1.33 : 1 | 1.34 : 1 | 1.42 : 1 | Well balanced (`mousebite=1,965` vs `copper=1,474`) |
| **TDD-PCB (6 cls)** | 1.05 : 1 | 1.10 : 1 | 1.22 : 1 | Very balanced |
| **HRIPCB (6 cls)** | 1.04 : 1 | 1.06 : 1 | 1.27 : 1 | Very balanced |

### 5.2 Critical Rare & Missing Classes in `Component` (22 Classes) — `VERIFIED`

| Class ID | Class Name | Train Objs | Val Objs | Test Objs | Total Objs | Total Imgs | Missing Splits | Severity |
|---:|---|---:|---:|---:|---:|---:|---|---|
| `9` | `heatsink` | 4 | **0** | **0** | 4 | 2 | `val, test` | **Un-evaluable** |
| `19` | `transducer` | **0** | **0** | 4 | 4 | 2 | `train, val` | **Un-learnable** (zero train examples!) |
| `20` | `transformer` | 2 | **0** | **0** | 2 | 2 | `val, test` | **Un-evaluable** |
| `0` | `battery` | 42 | 4 | **8** | 54 | 50 | — | Very low test count (`<20`) |
| `2` | `buzzer` | 45 | 7 | **8** | 60 | 56 | — | Very low test count (`<20`) |
| `16` | `relay` | 66 | 8 | **10** | 84 | 30 | — | Very low test count (`<20`) |
| `15` | `potentiometer` | 50 | 20 | **12** | 82 | 69 | — | Very low test count (`<20`) |
| `14` | `pins` | 261 | 42 | **14** | 317 | 19 | — | Very low test count (`<20`); only 19 imgs total |
| `7` | `display` | 63 | 9 | **14** | 86 | 66 | — | Very low test count (`<20`) |
| `4` | `clock` | 89 | 17 | **16** | 122 | 98 | — | Very low test count (`<20`) |
| `1` | `button` | 56 | 11 | **18** | 85 | 22 | — | Very low test count (`<20`) |

**Half of all 22 Component classes (11 / 22) have fewer than 20 test-split object instances.** Per-class test AP/recall for those 11 classes will carry very high sampling variance and cannot reliably establish generalization.

---

## 6. Data Leakage Investigation

Sources: [`exact_duplicates.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/exact_duplicates.csv) | [`suspected_near_duplicates.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/suspected_near_duplicates.csv) | [`audit_summary.json`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/audit_summary.json)

| Dataset | Exact File SHA-256 Cross-Split Groups | Pixel-Only Cross-Split Groups | Within-Split Exact Groups | dHash `hd=0` (Non-Exact) Cross Pairs | dHash `hd=1..4` Cross Pairs | dHash `hd=5..6` Cross Pairs | Shared Parent/Board IDs Cross-Split |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Component** | **2** (`VERIFIED`) | 0 | 1 | 1 | 9 | 27 | **5 / 5** tiled boards (`VERIFIED`) |
| **DeepPCB** | 0 | 0 | 0 | 6 | 50 | 74 | **7** template prefixes (`VERIFIED`) |
| **DsPCBSD+** | 0 | 0 | 0 | 178 | 1,666 | 2,597 | 0 (heuristic) |
| **HRIPCB** | 0 | 0 | 0 | **8,568** | **9,101** | 2,417 | **10 / 10** base PCB IDs (`VERIFIED`) |
| **TDD-PCB** | **14** (`38` extra imgs, `VERIFIED`) | 0 | 2 | **124,674** | **122,570** | 22,747 | **10 / 10** base PCB IDs (`VERIFIED`) |

*(Note: `suspected_near_duplicates.csv` is capped at 2,000 rows per dataset for file-size practicality; exact full pair counts are stored in `audit_summary.json`.)*

### 6.1 Confirmed Exact Cross-Split Leakage (`VERIFIED`)
1. **Component — 2 exact cross-split file SHA-256 duplicate pairs:**
   - `train/PCBA_168.jpg` == `val/PCBA_540.jpg` *(byte-for-byte identical image, **DIFFERENT annotations** — `exact_label_match=False`!)*
   - `train/PCBA_549.jpg` == `val/PCBA_241.jpg` *(byte-for-byte identical image, **DIFFERENT annotations** — `exact_label_match=False`!)*
   - Also 1 within-train duplicate: `train/PCBA_212.jpg` == `train/PCBA_98.jpg`.
   - *No exact SHA-256 duplicate crosses into `Component/test`.*
2. **TDD-PCB — 14 exact cross-split file SHA-256 duplicate groups (38 redundant images):**
   - Multiple defect-named files (e.g., `l_light_01_short_11_1_600.jpg`..`20_1_600.jpg` and their `light_`, `rotation_90_`, `rotation_270_` counterparts) are **byte-for-byte identical images** assigned across **`train`, `val`, AND `test`**!
   - Sample inspection revealed **inconsistent bounding-box coordinates across identical images** (e.g., `l_light_01_short_08_2_600.jpg` vs `09_3_600.jpg` and `11_1` vs `12_1` vs `13_1` shift boxes slightly by ~3–8 px on the exact same image bytes). This indicates potential annotation noise or crop-offset artifacts during synthetic dataset generation.

### 6.2 Confirmed Board-Family / Same-Board Split Overlap (`VERIFIED` provenance; visual impact `SUSPECTED`)
- **Component (`1024×1024` tiles — 190 of 917 images = 20.7%):** **ALL 5 out of 5** parent boards (`00001`, `00020`, `00025`, `00055`, `00147`) contribute tiles to **`train`, `val`, AND `test`**:
  - `00001`: train=40, val=14, test=10
  - `00020`: train=21, val=1, test=8
  - `00025`: train=16, val=2, test=2
  - `00055`: train=29, val=4, test=3
  - `00147`: train=27, val=8, test=5
  - Additionally, non-tiled named-board prefixes (`arduinomega`, `arty`, `s14`, `s12`, `s16`, `s4`, `s11`, `ml365`, `xlvdsprosupply`, `acm`) appear in multiple splits — e.g., front/back or multi-angle photos of the same board model (`SUSPECTED` same-board overlap pending visual verification).
- **HRIPCB:** All **10/10** base PCB board IDs (`01`, `04`, `05`, `06`, `07`, `08`, etc.) appear across `train`, `val`, and `test`, explaining **8,568** cross-split `dHash=0` pairs. Models trained on HRIPCB random image splits can memorize background copper trace layouts of the 10 templates.
- **TDD-PCB:** All **10/10** base PCB board IDs appear across `train`, `val`, and `test`, augmented with brightness/lighting and 90°/270° rotations, producing **124,674** `dHash=0` cross-split pairs.
- **DeepPCB:** All **7** template-board prefix families (`00041`, `13000`, `20085`, `44000`, `50600`, `77000`, etc.) span `train`, `val`, and `test`.
- **DsPCBSD+:** Zero heuristic family matches, **but** `178` cross-split `dHash=0` non-exact pairs and `1,666` `dHash=1..4` pairs exist (`SUSPECTED` — could reflect visually similar bare-copper backgrounds OR near-identical crops; **perceptual similarity alone does NOT prove leakage** without manual visual review).

### 6.3 Test-Set Usage During Training (`VERIFIED`)
All 5 active checkpoint `train_args` explicitly specify `split: "val"` (`val: true`), confirming validation-split evaluation was used for checkpoint selection and early stopping — no evidence of `test` split usage in training arguments.

---

## 7. Image Resolution & Object-Size Analysis

Sources: [`object_size_summary.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/object_size_summary.csv) | Charts: [`charts/image_resolutions.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/charts/image_resolutions.png), [`charts/object_size_distributions.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/charts/object_size_distributions.png), [`charts/component_class_object_sizes.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/charts/component_class_object_sizes.png), [`charts/objects_per_image.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/charts/objects_per_image.png)

### 7.1 Explicit Size Category Definitions (at `imgsz = 640`, Letterbox Scaled)
Given native image size $(W, H)$, letterbox scale is $r = \min(640/W,\, 640/H)$, giving $w_{640} = w_{\text{norm}} W r$, $h_{640} = h_{\text{norm}} H r$, and $\text{area}_{640} = w_{640} \cdot h_{640}$:
- **Tiny:** $\text{area}_{640} < 16^2 = 256\text{ px}^2$
- **Small:** $256 \le \text{area}_{640} < 32^2 = 1024\text{ px}^2$  *(COCO-Small combined = Tiny + Small = $< 32^2\text{ px}^2$)*
- **Medium:** $1024 \le \text{area}_{640} < 96^2 = 9216\text{ px}^2$
- **Large:** $\text{area}_{640} \ge 96^2 = 9216\text{ px}^2$

### 7.2 Cross-Dataset Image & Box Size Summary (`VERIFIED`)

| Dataset | Unique W×H | Median W×H (Range) | Image Modes | Objects | Tiny (`<16²`) | COCO-Small (`<32²`) | Medium | Large | Median `area_640` (px²) | Median `w×h` @640 (px) |
|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Component** | 597 | `866×853` (`26–8256 × 31–5504`) | RGB:906, RGBA:9, P:2 | 29,669 | **61.76%** (`18,325`) | **82.00%** | 13.67% | 4.33% | **181.3** | **`11.9 × 11.7`** |
| **DeepPCB** | 1 | `640×640` (fixed) | L:1462, RGB:38 | 10,013 | 0.00% (`0`) | 32.00% | 67.93% | 0.07% | 1,184.0 | `35.0 × 33.0` |
| **DsPCBSD+** | 2 | `226×226` (`108` or `226`) | RGB:10,214 | 20,191 | 0.12% (`25`) | 16.15% | 51.73% | 32.13% | 3,319.1 | `59.5 × 56.6` |
| **HRIPCB** | 109 | `2904×2295` (`2240–3437 × 1586–2957`) | RGB:1,386 | 5,906 | **54.98%** (`3,247`) | **98.65%** | 1.35% | 0.00% | **239.9** | **`15.3 × 15.0`** |
| **TDD-PCB** | 2 | `600×600` (`600` or `601`) | RGB:10,668 | 21,664 | 0.93% (`201`) | 59.88% | 40.08% | 0.04% | 886.3 | `29.9 × 29.9` |

### 7.3 Key Small-Object Observations (`VERIFIED` measurements; causal impact `SUSPECTED`)
- In **`Component`**, the 3 smallest classes at `imgsz=640` are:
  - **`pads`** (`n=332`): median `9.2 × 8.6 px` (`62.6 px²`), **95.48% `<32²`**, `270` tiny.
  - **`capacitor`** (`n=10,631`): median `8.4 × 8.1 px` (`69.5 px²`), **93.35% `<32²`**, `8,640` tiny!
  - **`resistor`** (`n=10,049`): median `10.2 × 10.2 px` (`95.6 px²`), **93.72% `<32²`**, `7,479` tiny!
- Together, `capacitor` and `resistor` alone represent **69.7% of all Component boxes**, and **>93%** of them fall below `32×32 px` at `imgsz=640` — shrinking to roughly **1×1 to 1.3×1.3 cells** on YOLO11m's finest P3 stride-8 feature map!
- In **`HRIPCB`**, high-resolution `~2904×2295` photos are downscaled by `~4.5×` during `640×640` letterboxing, compressing **98.65%** of all defects below `32×32 px` (`54.98%` tiny).
- Conversely, **`DsPCBSD+`** crops (`226×226`) are **upscaled by `2.83×`** to fill `640×640`, producing mostly medium/large boxes (`83.86% >= 32² px²`) — meaning small-object downscaling is NOT its primary bottleneck.

---

## 8. Test-Split Suitability Conclusions

| Dataset | Conclusion | Rationale & Required Investigation |
|---|---|---|
| **Component** | **Requires Major Revision Before Claiming Generalization** | Confirmed `train↔val` exact duplicates (with conflicting labels), **5/5 tiled parent boards crossing all 3 splits**, **3 classes missing from train or val/test**, **11/22 classes with `<20` test instances**, and **233 out-of-bounds boxes**. Current `test` split may still be evaluated strictly as a *benchmark baseline*, clearly caveated for tiled parent-board overlap and rare-class variance. |
| **DeepPCB** | **Usable as Baseline with Template-Overlap Caveat** | Zero duplicates, zero annotation errors, balanced classes, 500 test images (`3,140` objects). However, 7 board-prefix families span all 3 splits; true unseen-board generalization requires board-grouped splitting. |
| **DsPCBSD+** | **Best Current Candidate for Independent Test Evaluation** | Largest balanced-ish real defect split (`2,006` test images, `4,007` objects), 0 exact duplicates, 0 heuristic family overlap. Resolve/document `45` orphan test labels, add `test:` key to `data.yaml`, and visually spot-check a sample of `178` `dHash=0` cross-split pairs. |
| **HRIPCB** | **Unsuitable for Unseen-Board Generalization Claims** | All 10 base PCB templates appear in `train`, `val`, and `test`, generating `8,568` `dHash=0` pairs. A board-level leave-k-boards-out split is required for true generalization evidence. |
| **TDD-PCB** | **Requires Deduplication & Board-Grouped Re-Split** | **14 exact cross-split SHA-256 groups (`38` redundant images)** cross `train/val/test`, all 10 base PCB templates cross all splits, and identical images carry shifted bounding boxes. |

---

## 9. Complete Research Artifact Paths

- [`DATASET_INTEGRITY_REPORT.md`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/DATASET_INTEGRITY_REPORT.md)
- [`MODEL_TRAINING_AUDIT.md`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/MODEL_TRAINING_AUDIT.md)
- [`dataset_summary.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/dataset_summary.csv)
- [`class_distribution.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/class_distribution.csv)
- [`annotation_issues.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/annotation_issues.csv)
- [`exact_duplicates.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/exact_duplicates.csv)
- [`suspected_near_duplicates.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/suspected_near_duplicates.csv)
- [`object_size_summary.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/object_size_summary.csv)
- [`audit_summary.json`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/audit_summary.json)
- [`model_metadata.json`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/model_metadata.json)
- [`stats_cache.npz`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/stats_cache.npz)
- [`scripts/audit_datasets.py`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/scripts/audit_datasets.py)
- [`scripts/inspect_models_and_runs.py`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/scripts/inspect_models_and_runs.py)
- [`scripts/generate_charts.py`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_1_dataset_audit/scripts/generate_charts.py)
- Charts directory: `D:\PCB\PCB_AOI\research\v3_2\phase_1_dataset_audit\charts\`
