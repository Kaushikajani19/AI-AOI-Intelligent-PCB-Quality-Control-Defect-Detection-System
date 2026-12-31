# PCB AOI System — Master's Final Viva & Upgraded Architecture Guide

## 3.1.0 viva update

Why did the old device label say CPU? The loaded checkpoint and the prediction backend can reside on different devices. We inspected returned box tensors, synchronized CUDA timing and compared repeated predictions with identical inputs. [Benchmark details](V3_1_GPU_BENCHMARK.md).

Why can two individually valid images yield INCOMPLETE? The operator must explicitly confirm the pair. Without confirmation the system retains both channel findings and withholds a board verdict. Physical identity is not inferred from images. A new revision starts in draft. A changed inventory or reference must be reviewed again.

How do we know saving succeeded? The inspection repository serializes duplicate checks, commits parent and child rows together and removes newly created evidence files on ordinary write failures. Tests cover rollback, restart, historical exports and legacy unknown correspondence. [Verification evidence](V3_1_TEST_RESULTS.md).

---

## V3.1.0 minimum quantities

Use a manual inventory or detect a known-good golden image, correct its counts and confirm approval. At least one included positive integer is required. Blank, excluded and zero rows impose no minimum. For each required class, suspected missing = max(expected - detected, 0). Ten required resistors and eight detected leave two suspected missing even if another class exceeds its minimum. All detections remain visible. Higher counts alone have no verdict effect because the approved quantities specify lower bounds. Spurious detections could otherwise cause unnecessary reviews and can still mask a shortage.

The system cannot guarantee exact component inventory equality.

The system cannot identify the physical location of a missing component using count-based verification.

YOLO false negatives can produce suspected missing findings.

The current model's validation metrics are not independent real-world verification results.

Extra component detection and position-based verification are future enhancements.

## Decision priority

CH-01 starts READY. Invalid input or inference failure gives ERROR. A missing required input or unusable approved inventory gives INCOMPLETE. Successful inference without approval gives DETECTION ONLY. With a valid approved reference, any shortfall gives REVIEW REQUIRED, including a successful empty prediction. Otherwise CH-01 passes. CH-02 rejects detected defects and passes a successful clear prediction.

Combined checks run in this order. Each channel retains its own outcome.

|First applicable condition|Overall|
|---|---|
|Neither started|READY|
|Both errors or one error with the other absent|ERROR|
|Pair unconfirmed|INCOMPLETE|
|Confirmed circuit defect, including when CH-01 failed|FAIL|
|Any required channel absent, incomplete or errored|INCOMPLETE|
|CH-02 passes and CH-01 requires review|REVIEW REQUIRED|
|CH-02 passes and CH-01 has no approval|DETECTION ONLY|
|Both explicitly pass|PASS|
|Other states|INCOMPLETE|

Changing either image clears pair confirmation. Confirmation is an operator assertion. The application cannot establish physical identity.

## Storage and runtime

See [architecture](architecture.md) for relationships and [minimum verification](MISSING_ONLY_IMPLEMENTATION_REPORT.md) for migration details. Device and model identity separate cached predictors. Use [setup and tests](V3_1_TEST_RESULTS.md) for reproduction.

## Historical V3 notes (superseded)

## V3 Viva Preparation Addendum (Reliability & Verification Upgrades)

### Q: What critical decision-engine bug was discovered and fixed in V3?
If every component class in an approved profile was excluded (`is_included = False`) or blank (`expected_qty = None`), V2 returned `PASS (0/0)`. V3 enforces `count_eligible_classes() >= 1` directly inside `DecisionEngine.evaluate_component_channel()` (independent of UI/DB validation) and returns `INCOMPLETE` instead. In Combined Mode, `PASS` is now permitted **only** when both CH-01 and CH-02 explicitly return `PASS`.

### Q: Why does Combined Inspection require operator confirmation of image correspondence?
Because CH-01 (component detection) and CH-02 (bare-board circuit defect detection) accept independent uploaded images. For example, combining an Arduino Uno photo with a DeepPCB trace image demonstrates both AI models, but attributing DeepPCB trace faults to the Arduino Uno board would be scientifically invalid. Without operator confirmation, V3 records `images_correspondence_confirmed = 0`, shows both channel findings independently, and returns `INCOMPLETE` instead of a board-level `PASS`/`FAIL`.

### Q: How does V3 prevent stale or empty golden reference approvals?
1. The golden reference fingerprint computes a **SHA-256 hash** over the raw image bytes plus `conf`, `iou`, and active model metadata (`name`, `path_rel`, `file_size`, `file_mtime`). Replacing an image with another file of the same name and byte length still triggers a full draft reset.
2. Zero detections on a golden reference image display a prominent warning and disable approval so empty all-zero inventories cannot be silently saved.
3. The confirmation checkbox key encodes both the file fingerprint and a SHA-256 hash of the edited inventory table, so editing any count immediately invalidates confirmation.

### Q: Why does Settings display both `Preferred Inference Device: cuda:0` and `Actual Inference Device: cpu`?
`torch.cuda.is_available()` reports `True` on the RTX 4060 laptop GPU, so PyTorch CUDA is available (`preferred_device = cuda:0`). However, when `ultralytics.YOLO(path)` runs inference without an explicit device override or after lazy init, `model.device` reports `cpu`. Reporting both honestly avoids fake telemetry claims and accurately describes runtime behavior.

### Q: What did the V3 regression test suite catch during implementation?
`test_20_historical_report_preserved_after_profile_edit` caught a real bug in `BaseReportExporter.export_bytes()`: using a `.tmp` suffix broke `pandas.ExcelWriter(..., engine="openpyxl")` inside Streamlit's Excel export button. Adding per-exporter `file_extension` (`.json`, `.csv`, `.pdf`, `.xlsx`) fixed Excel downloads cleanly.


---

## V3.1.1 Stabilization Addendum

### Q: Why was `NO MINIMUM` separated from `REQUIREMENT MET` in V3.1.1?
Under the missing-only policy, an included class with `expected_qty = 0` imposes **no** minimum requirement. Labeling it `REQUIREMENT MET` implied a positive check passed when none existed. V3.1.1 enforces five distinct statuses in exact priority order: `EXCLUDED` → `UNCONFIGURED` → `NO MINIMUM` → `MISSING` → `REQUIREMENT MET`.

### Q: How does V3.1.1 keep Dashboard verdicts readable across laptop and desktop screens?
Streamlit's Glide Data Grid `st.dataframe` slightly clipped rightmost status values (`INCOM`, `REVIEW`) at 1440px. V3.1.1 renders `Recent Inspections` as a clean responsive HTML table (`.aoi-table`) with styled non-wrapping verdict pills (`status_badge_html`) so every status displays completely at `1366×768`, `1440×900`, and `1920×1080`.

### Q: What is the difference between `Verification Policy` and `Item Status` for legacy inspections?
Legacy rows migrated from V2/V3 keep their original stored `overall_status`, `verdict_reason`, and `item_status` untouched (with `verification_policy` displayed as `Legacy - policy unrecorded`). Only new V3.1.1 runs emit `NO MINIMUM` and stamp `V3.1 minimum quantities`.
