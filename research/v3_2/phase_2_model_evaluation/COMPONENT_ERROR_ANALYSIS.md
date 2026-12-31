# PCB AOI V3.2 — Phase 2: Component Detector Error Analysis (`Component_best.pt`)

**Checkpoint:** `models/trained/Component/Component_best.pt` (22 classes, frozen)  
**Test Split Diagnostics:** `122` images (`3,938` GT objects; `3,937` in Ultralytics `val()` after removing 1 duplicate label in `s14_front1.png`)  
**Charts & Panels:** [`charts/component_per_class_test_ap.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/charts/component_per_class_test_ap.png) · `error_examples/comp_01..05_*.png`

---

## 1. Per-Class Test Performance & Support (`Regime A: conf=0.001, NMS=0.7`)

| Tier | Classes (with test GT count, AP@50, AP@50-95) |
|---|---|
| **Not Evaluable (`GT=0`)** | `heatsink` (`n=0`), `transformer` (`n=0`) — **marked `NOT_EVALUABLE_ZERO_GT`** |
| **Zero-Shot Failure (`0` train GT)** | `transducer` (`n=4`, AP@50=`0.000`, AP@50-95=`0.000`, **0/4 detected**) |
| **Weak High/Medium-Support Classes** | `pads` (`n=43`, AP50=`0.214`), `inductor` (`n=57`, AP50=`0.261`), `button` (`n=18`, AP50=`0.365`), `transistor` (`n=77`, AP50=`0.530`), `clock` (`n=16`, AP50=`0.551`), `diode` (`n=91`, AP50=`0.559`), `led` (`n=113`, AP50=`0.571`), `connector` (`n=228`, AP50=`0.643`) |
| **Core High-Support Classes (`n>=500`)** | `resistor` (`n=1,300`, AP50=`0.748`, AP50-95=`0.459`), `ic` (`n=514`, AP50=`0.825`, AP50-95=`0.565`), `capacitor` (`n=1,337`, AP50=`0.835`, AP50-95=`0.517`) |
| **High AP but Low Support (`n<=20`, high variance!)** | `buzzer` (`n=8`, `0.995`), `relay` (`n=10`, `0.968`), `display` (`n=14`, `0.936`), `potentiometer` (`n=12`, `0.894`), `fuse` (`n=20`, `0.862`), `battery` (`n=8`, `0.758`), `pins` (`n=14`, `0.675`) |

---

## 2. Operational Error Breakdown (`conf=0.25, NMS=0.45, Match IoU=0.50`)

- **Total GT:** `3,938` · **Total Pred:** `3,579` · **TP:** `2,882` · **FP:** `697` · **FN:** `1,056`
- **Misclassification (`207` wrong-class overlaps at `IoU ≥ 0.50`, = `29.7%` of all 697 FPs!):**
  - Top confusion pairs: **`capacitor → resistor` (`20`)**, **`resistor → capacitor` (`14`)**, **`inductor → resistor` (`14`)** — classic small 2-terminal SMD passive look-alike confusion at `640×640`.
- **Small-object false negatives:**
  - `Tiny (<16² px²)`: **`752 / 2,266` missed** (`recall = 66.81%`) — **71.2% of ALL 1,056 false negatives!**
  - `Small (16²–<32² px²)`: `176 / 938` missed (`recall = 81.24%`).
  - `Medium (32²–<96² px²)`: `93 / 570` missed (`recall = 83.68%`).
  - `Large (≥96² px²)`: `35 / 164` missed (`recall = 78.66%`).
- **Invalid/OOB annotation & `max_det=300` checks:**
  - `14` test images contained out-of-bounds GT boxes (clipped in memory to `[0, 1]`).
  - `0` test images exceeded `max_det=300` (maximum test image GT count = `289` on `Virtex6.jpg`), whereas `val` reached `479` objects (auto-raised by Ultralytics `8.4.183` during `val()`).
- **Per-class count MAE on test (top 5):** `resistor` (`2.041/img`, net **`-157`**), `capacitor` (`1.344/img`, net **`-48`**), `ic` (`1.213/img`, net `+8`), `connector` (`0.656/img`, net `-16`), `inductor` (`0.467/img`, net `-19`).

---

## 3. Visual Error Examples (Real Frozen Predictions — No Invented Boxes)

1. [`error_examples/comp_01_small_object_fn.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/error_examples/comp_01_small_object_fn.png) (`PCBA_184.png`): Large black canvas padding shrinks the PCB dramatically, causing clusters of small SMD parts to be missed (`orange FN`).
2. [`error_examples/comp_02_misclassification.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/error_examples/comp_02_misclassification.png) (`Virtex6.jpg`, 289 GT boxes, `38` misclassified): Dense unseen FPGA board showing widespread wrong-class overlaps (`purple`) and missed tiny passives (`orange`).
3. [`error_examples/comp_03_false_positives.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/error_examples/comp_03_false_positives.png) (`HackRF.JPG`, 242 GT boxes, `78` FP): Tightly packed RF board with localization-shifted connector/header FPs (`red`) and dense SMD false negatives (`orange`).
4. [`error_examples/comp_04_oob_tile_example.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/error_examples/comp_04_oob_tile_example.png): Tiled `1024×1024` board image with boundary-clipped boxes (`OOB`).
5. [`error_examples/comp_05_strong_detection.png`](file:///D:/PCB/PCB_AOI/research/v3_2/phase_2_model_evaluation/error_examples/comp_05_strong_detection.png): Strong baseline example where larger well-framed components achieve high TP rate.
