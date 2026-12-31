# PCB AOI Suite 3.1.0 implementation report

**Result: PASS for the requested software validation.** Hardware qualification remains open. Read [test results](V3_1_TEST_RESULTS.md) and [GPU measurements](V3_1_GPU_BENCHMARK.md) together with this report.

## Baseline and protection

The repository was on main with eight modified tracked files and multiple untracked modules, tests, documentation and data directories. The current V3 implementation uses images_correspondence_confirmed, opens New Inspection and already contains the XLSX extension fix. The older master guide and earlier audit refer to other working-tree states. No applicable AGENTS.md was found. No reset, staging, commit, training or production launch was performed.

The pre-change local archive pre_V3_1_20261230_231144.zip includes the working tree and the parent guide, excluding Git internals and common Python caches. The ZIP integrity check passed. The two pre-existing data files, 20 model-directory files and four repository dataset files matched their backed-up contents by SHA-256 after testing. The backup is private and must stay separate from the review archive.

## Implementation

| Files | Changes and rationale |
|---|---|
| src/ai/runtime.py, model_manager.py, detection_engine.py | Explicit device policy, per-session cache keyed by model identity and requested device, exact weight resolution, synchronized prediction timing and output device measurement. Recognized CUDA availability and memory failures can retry on CPU. Other inference errors remain errors. |
| src/app/main.py, pages/settings.py, pages/new_inspection.py | Persist requested device, show runtime details, distinguish unverified state, invalidate stale page data and bind confirmation to image contents. Capture only measured devices for successful runs. |
| src/app/pages/pcb_profiles.py, src/database/profile_repository.py | New approvals depend on inventory, board identity and reference detection generation. Re-detection, registration method switches, navigation and completed saves invalidate stale drafts. Manual approval starts unchecked. A duplicated revision starts in draft. An inventory or identity update without an explicit approval instruction invalidates approval. |
| src/inspection/inventory_checker.py, decision_engine.py | Reject invalid quantities and inconsistent summaries. Combined evaluation requires explicit True for board-level acceptance/rejection. Preserve individual findings and precedence for missing/error states. |
| src/database/inspection_repository.py | BEGIN IMMEDIATE serializes duplicate checks and writes. Same fingerprint returns the existing ID. Conflicting reuse of an ID fails. Exclusive image creation protects prior files and rollback callbacks remove newly created images on ordinary exceptions. Other integrity errors propagate. |
| src/app/pages/dashboard.py, history.py | Preserve the V3 layout while making display values consistent for Arrow. |
| docs/audit_artifacts/run_v3_audit_app.py, verify_v3_ui.py, tests/run_v31_ui.py | Fresh isolated browser databases, accessible dynamic download selectors, format-specific checks, responsive geometry, registration and session tests. The renderer and reports page did not require an Excel generation change. |
| tests/test_v3_1_regression.py, tests/test_upgraded_system.py, tests/benchmark_v31.py | Decision matrix, storage, cache, fallback, app startup, explicit same-board fixture and real inference benchmarks. |
| requirements.txt, requirements-dev.txt, scratch/test_ui_render.py, .gitignore, src/utils/constants.py | Declare direct PyTorch libraries and PDF test parser, use tested minimums, defer optional Selenium import for the separate scratch capture, ignore local data and validation directories and set version 3.1.0. |

The README, master guide, viva guide and post-upgrade audit now link or refer to the current evidence. Previous reports describe historical runs.

## Verification rules

CH-01 counts exact detected classes. For each included configured class, missing equals max(expected − detected, 0), extra equals max(detected − expected, 0) and matched equals min(expected, detected). A zero expectation remains configured. A blank quantity contributes no expected count and triggers review when detected. Excluded classes do not affect verification totals. Zero eligible classes return INCOMPLETE. Successful empty CH-01 results require review, while successful empty CH-02 results can pass. Failed inference cannot pass.

A combined result can pass only if both channels pass and same-board confirmation is explicit. Both absent gives READY. Two errors or one error with the other channel absent gives ERROR. Remaining unconfirmed combinations withhold a board verdict. A confirmed circuit defect preserves FAIL even when component inspection is incomplete. Confirmation is an operator declaration.

SQLite retains its existing V3 schema. A V2 fixture verifies that adding the nullable correspondence field preserves old records and unknown values. A fresh database is opened repeatedly to check idempotence, True/False/NULL persistence and foreign keys. Snapshot exports retain the original expected counts after profile changes. A failed parent or child insert leaves no committed inspection or newly created annotation in the test.

## Acceptance

| Criterion | Result | Evidence |
|---|---|---|
| AC01 | PASS | 46 baseline cases retained, 142 final passes in each environment |
| AC02 | PASS | Original 40 browser checks retained in the expanded suite |
| AC03 | PASS | Four downloaded files parsed and validated |
| AC04 | PASS | Fresh Python 3.12 CPU install, dependency check, imports, startup and suite |
| AC05 | PASS | Both channels returned CUDA tensors. CPU path exercised and fallback simulated |
| AC06 | PASS | Decision matrix and malformed input regressions |
| AC07 | PASS | Content, inventory and device signatures, paired image replacements, golden re-detection and save |
| AC08 | PASS | Isolated migration, rollback, restart, duplicate and snapshot tests |
| AC09 | PASS | Seven pages at three sizes with separate layout checks |
| AC10 | PASS | Current evidence and intermediate failures documented |
| AC11 | PASS | Timestamped backup and protected file checks |
| AC12 | PASS | Controlled counts and independent image samples clearly identified |

## Remaining engineering limits

The application uses uploaded images and cannot independently prove sample identity. No retraining or threshold adjustments were made. No genuine matched physical sample pair was available. The GPU trial uses two images and fixed settings. The cache uses path, size and nanosecond modification time plus device selection. A replacement preserving all file metadata should be followed by an application restart. Filesystem cleanup covers normal exceptions and cannot guarantee atomic recovery from power loss. The review ZIP excludes weights, image inputs, database records, installed environments and private backup contents.
