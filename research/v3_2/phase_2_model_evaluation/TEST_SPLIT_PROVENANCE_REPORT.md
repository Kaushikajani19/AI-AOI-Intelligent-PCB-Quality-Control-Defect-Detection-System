# PCB AOI V3.2 — Phase 2: Test-Split Provenance & Independence Report

**Sources:** [`test_sample_provenance.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/test_sample_provenance.csv) · [`excluded_samples.csv`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/excluded_samples.csv) · [`provenance_summary.json`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/provenance_summary.json)  
**Visual Evidence:** [`error_examples/dspcbsd_dhash0_visual_review.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/error_examples/dspcbsd_dhash0_visual_review.png) · [`error_examples/component_dhash_visual_review.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/error_examples/component_dhash_visual_review.png)

---

## 1. Test-Image Classification Across All 5 Datasets (`VERIFIED`)

| Dataset | Test Total | Exact Overlap (`train`/`val`) | Common Parent Board | Shared Base Template | Suspected Near-Dup / Named Board | No Detected Overlap | Unknown Provenance |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Component** | `122` | `0` *(2 in train↔val)* | **`28`** (`5/5` boards) | `0` | `11` | `65` *(prov. limited)* | `18` |
| **DeepPCB** | `500` | `0` | `0` | **`168`** (`7` prefixes) | `0` | **`332`** (`4` unseen prefixes) | `0` |
| **DsPCBSD+** | `2,006` | `0` | `0` | `0` | **`11`** (`7` MAE<5.0) | **`1,995`** | `0` |
| **HRIPCB** | `204` | `0` | `0` | **`204`** (`100%` shared!) | `0` | `0` | `0` |
| **TDD-PCB** | `2,134` | **`8`** | `0` | **`2,126`** (`99.6%` shared!) | `0` | `0` | `0` |

*(Note: `Component` has `65` `PCBA_*`/`pcb_*` images classified as `NO_DETECTED_OVERLAP_PROVENANCE_LIMITED` because `PCBA_*` filenames hide source board identity.)*

---

## 2. Visual & Pixel-MAE Audit of Perceptual-Hash Candidates

### 2.1 `DsPCBSD+` — All `178` Cross-Split `dHash = 0` Pairs
Perceptual hashing alone flagged 178 pairs; computing exact RGB pixel MAE (`0–255`) and visually inspecting contact sheets separated **true visual duplicates** from **hash collisions**:
- **`MAE < 5.0`:** **`10` pairs** (`7` involving `test`, e.g., `[train] Y_001807.jpg` vs `[test] Y_001811.jpg`, `MAE=0.1`; `[train] S_11861650.jpg` vs `[test] S_11861666.jpg`, `MAE=2.8`). Visually confirmed as **near-identical re-captures / repeated crops of the exact same physical trace defect**.
- **`MAE 5.0–10.0`:** `9` pairs (`5` involving `test`). Marked `SUSPECTED` for manual check.
- **`MAE >= 10.0`:** **`159` pairs** (median `MAE = 36.98`, max `MAE = 89.66`). Visually confirmed as **different boards/traces sharing coincidental coarse parallel-trace gradients** (NOT leakage!).

### 2.2 `Component` — All `10` Cross-Split `dHash <= 4` Pairs
Visual inspection confirmed:
- `[train] s15_front2.png` vs `[test] s14_front1.png` (`dH=0, MAE=6.0`) → **same PCB design/layout**.
- `[train] PCBA_577.jpg` vs `[val] PCBA_579.jpg` (`dH=4, MAE=9.7`) → **same LDR sensor module design**.
- `[val] pcb-vision-48.png` vs `[test] pcb-vision-51.png` (`dH=3, MAE=22.0`) → **same RAM module board**.
- `[train] PCBA_384.jpg` vs `[test] PCBA_251.jpg` (`dH=2, MAE=19.1`) → **NOT duplicates** (keypad vs OLED display on white background).
- `00147__1024__*` pairs → **different crops of shared parent board `00147`**.

---

## 3. DeepPCB Prefix Audit (`VERIFIED`)
- **Shared across train, val, and test (7 prefixes, 168 test imgs):** `00041`, `13000`, `20085`, `44000`, `50600`, `77000`, `92000`.
- **Unseen in train and val (4 prefixes, `332` test imgs — 2,095 GT objects):** `12000` (14), `12100` (146), `12300` (98), `90100` (74).

---

## 4. Evaluation Target Availability Matrix

| Dataset | Target A (Familiar Designs) | Target B (Unseen Physical Boards) | Target C (Unseen Designs / Templates) | Recommended Untouched Holdout? |
|---|---|---|---|---|
| **Component** | `test_original` (122 imgs) | **Partial / Unknown** (PCBA provenance missing) | **Unavailable** (no verified design-disjoint split) | Build new board-grouped split in Phase 3 |
| **DeepPCB** | `test_original` (500 imgs) | **Probable** | **AVAILABLE** — `332` imgs (`12000/12100/12300/90100`) | **Yes** (`DeepPCB_test_filtered.yaml`) |
| **DsPCBSD+** | `test_original` (2,006 imgs) | **Best current proxy** (`1,999` imgs ex-`MAE<5`) | **Unverified** (board IDs unavailable) | **Yes** (`DsPCBSD+_test_no_mae5_neardup.yaml`) |
| **HRIPCB** | `test_original` (204 imgs) | **Unavailable** (100% shared templates) | **Unavailable** (`0` images left) | Requires board-grouped re-split |
| **TDD-PCB** | `test_original` / `test_dedup_exact` | **Unavailable** (100% shared templates) | **Unavailable** (`0` images left) | Requires dedup + board-grouped re-split |

> **Important:** No retrospective filtering can prove an already-trained model has never seen visually similar boards unless physical board IDs are known from collection time.
