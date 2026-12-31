# PCB AOI Suite V3.1.1 — Test Results

**Date:** 2026-12-31  
**Baseline Version:** `3.1.0` → **Patched Version:** `3.1.1`  
**Verification Type:** Self-verification pass (executed by the implementing agent). Not an independent external audit.

---

## 1. Automated Test Suites

| Environment | Command | Result | Duration | Exit Code |
| :--- | :--- | :--- | ---: | ---: |
| Host CUDA (`Python 3.12.7`, `torch 2.14.1+cu126`, `pandas 2.2.3`, `numpy 2.2.6`) | `python -m pytest -v` | **163 passed** (0 failed, 0 skipped) | 51 s (suite+legacy batch) | `0` |
| Isolated CPU (`.v31\minenv`, `torch 2.16.0+cpu`, `pandas 2.3.3`, `numpy 2.5.5`) | `.\.v31\minenv\Scripts\python.exe -m pytest -q` | **163 passed** (0 failed, 0 skipped) | 17.60 s pytest (20.33 s cmd) | `0` |
| Clean CUDA 12.6 (`D:\PCB\_clean_cuda_v311`, `torch 2.14.1+cu126`, `pandas 2.3.3`, `numpy 2.5.5`) | `pytest -q` | **163 passed** (0 failed, 0 skipped) | 13.90 s pytest | `0` |

### Legacy Verification Scripts (Host CUDA Python 3.12)
| Script | Result | Duration | Exit Code |
| :--- | :--- | ---: | ---: |
| `tests/validate_run.py` | PASS (all 5 models loaded, caching & separation verified) | verified | `0` |
| `tests/test_thresholds.py` | PASS (5 threshold checks propagated) | 5.67 s | `0` |
| `tests/test_workflow_scenarios.py` | PASS (8/8 legacy combinations) | 5.66 s | `0` |
| `tests/test_real_inference.py` | PASS (blank synthetic image, real weights) | 8.88 s | `0` |

---

## 2. Clean CUDA 12.6 Virtual Environment Verification (AC13)

Executed in a brand-new disposable venv (`D:\PCB\_clean_cuda_v311`, `SYSTEM_SITE: False`, removed after verification):

1. `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126` → `TORCH_CUDA_EXIT=0` (`torch 2.14.1+cu126`, `torchvision 0.29.1+cu126`).
2. `pip install -r requirements.txt` & `pip install -r requirements-dev.txt` → exit `0`.
3. `pip check` → `No broken requirements found.` (`PIP_CHECK_EXIT=0`).
4. All 15 imports succeeded (`streamlit 1.69.0`, `ultralytics 8.4.268`, `numpy 2.5.5`, `pandas 2.3.3`, `opencv-python 5.1.0.95`, `openpyxl 3.1.5`, `reportlab 5.2.0`, `pypdf 7.4.2`, `playwright 1.66.1`, `pytest 9.2.0`).
5. `torch.cuda.is_available() == True`, GPU: `NVIDIA GeForce RTX 4060 Laptop GPU`.
6. Real CUDA inference executed:
   - `CH01 TENSOR_DEVICE: cuda:0 COUNT: 45 RUN: {'device': 'cuda:0', 'duration_ms': 2870.83, 'fallback': ''}` (cold first run)
   - `CH02 TENSOR_DEVICE: cuda:0 COUNT: 9 RUN: {'device': 'cuda:0', 'duration_ms': 246.61, 'fallback': ''}`
7. Isolated Streamlit startup health check (`http://127.0.0.1:18536/_stcore/health`) → `HTTP 200`.
8. Full `pytest -q` → `163 passed in 13.90s` (`exit 0`).

---

## 3. Fresh Live Browser Verification (Playwright, port `18535`, isolated DB)

Script: `docs/audit_artifacts/verify_v3_1_1_ui.py` (with `PYTHONPATH=D:\PCB\PCB_AOI\.v31\pdf` because `pypdf` is in `requirements-dev.txt` rather than global host CUDA env).

- **Summary:** **49/50 checks passed**, 1 initial-load timing check failed (`sidebar_version_3_1_1`).
- **Visual confirmation of `Version 3.1.1`:** Confirmed rendered crisply in sidebar footer of `04_golden_registration.png`, `06_no_minimum_filter.png`, `07_missing_components.png`, `11_analytics.png`, `12_reports.png`, `13_settings.png`, and `1440x900_Dashboard.png` / `1920x1080_Dashboard.png`.
- **Key Verified Workflows:**
  - `def01_no_minimum_filter_ui`: PASS (dropdown shows `No Minimum`, zero rows display neutral grey `No Minimum`)
  - `workflow_minimum_met_pass`, `workflow_missing_review`, `workflow_above_minimum_pass`, `workflow_circuit_fail`, `workflow_combined_unconfirmed_incomplete`: PASS
  - `correspondence_reset_both_channels`, `stale_result_cleared_on_profile`, `enlarge_image_dialog`: PASS
  - `golden_detect_populated`, `golden_redetect_resets_approval`, `golden_save_ok`: PASS
  - Actual parsed browser downloads vs SQLite (`NO MINIMUM` verified inside all 4 formats):
    - `download_xlsx` (`12,371` bytes), `second_excel_size` (`11,564` bytes), `download_json` (`27,057` bytes), `download_csv` (`7,167` bytes), `download_pdf` (`392,433` bytes): ALL PASS
  - `dashboard_reconciled_7_of_7`, `analytics_filter_combined`, `settings_version_3_1_1`, `settings_runtime_devices`: ALL PASS
  - All 21 viewport checks (`1366×768`, `1440×900`, `1920×1080` × 7 pages): **21/21 PASS** (`0` overflow, `0` exceptions, `extra_ok=True`)
  - Dashboard `Recent Inspections` table clipping checks across all 3 viewports (`PASS`, `FAIL`, `REVIEW REQUIRED`, `ERROR`, `INCOMPLETE`, `DETECTION ONLY`):
    - `dashboard_table_no_clip:1366x768`: PASS (`wrap=874/874 bad=[] all6=True`)
    - `dashboard_table_no_clip:1440x900`: PASS (`wrap=948/948 bad=[] all6=True`)
    - `dashboard_table_no_clip:1920x1080`: PASS (`wrap=1248/1248 bad=[] all6=True`)

> **Stitching Artifact Note:** `1366x768_Dashboard.png` was captured via viewport-slice stitching; because the sidebar was taller than `1366×768` scroll slices, the stitcher repeated the bottom footer strip in the left margin of that screenshot. `1440x900_Dashboard.png` and `1920x1080_Dashboard.png` are clean, and the actual live DOM had zero duplicate sidebars.

---

## 4. Test Category Separation

- **Unit / Controlled Fixtures:** `test_v3_1_1_regression.py` (`8` new tests), `test_v3_1_regression.py` (84-case matrix, mock CUDA OOM recovery), `test_v3_regression.py`, `test_upgraded_system.py`.
- **Isolated SQLite Integration:** Fresh init, V2/V3 migrations, rollback, dedup/repeat, snapshot exports, `NO MINIMUM` persistence.
- **Real Model Inference:** CH-01 `Component_best.pt` on `Arduino-uno.jpg` (`45` detections), CH-02 `DeepPCB.pt` on `00041028.jpg` (`9` defects), `test_real_inference.py`.
- **Simulated Fault Injection:** `test_gpu_fallback_then_subsequent_cuda_request_recovers` (no physical GPU VRAM exhaustion induced).
- **Not Executed (Future Physical Validation):** Physically reworked/missing-component PCB photographs and genuine same-physical-PCB dual-channel image pairs.


---

## 5. Final Verification Closure Update (2026-12-31)

> **Self-verification** — not an independent external audit. Application version remains **`3.1.1`**.

### Automated Tests (Final)
| Environment | Result | Duration | Exit Code |
| :--- | :--- | ---: | ---: |
| Host CUDA Python 3.12 | **164 passed** (`0` failed, `0` skipped) | 16.85 s | `0` |
| Isolated CPU `.v31\minenv` | **164 passed** (`0` failed, `0` skipped) | 15.60 s | `0` |
| Clean CUDA 12.6 venv (prior run, pre-HTML-escape test) | 163 passed (disposable venv removed before final HTML escape patch) | 13.90 s | `0` |

### Final Live Browser Verification (`verify_v3_1_1_ui.py`)
- **Result:** **`79/79 passed, 0 failed`** (`exit 0`, duration `2m12s`).
- `sidebar_version_3_1_1`: **PASS** using Playwright element-based wait (`page.locator('[data-testid="stSidebar"] .aoi-sidebar-footer').get_by_text("Version 3.1.1", exact=True).wait_for(state="visible", timeout=20000)`).
- All 7 pages × 3 viewports: **`21/21` `viewport:*` PASS**, **`21/21` `layout:*` PASS**, **`3/3` `dashboard_table_no_clip:*` PASS (`bad=[] all6=True`)**.

### V3.1 (73 Checks) → V3.1.1 (79 Checks) Reconciliation
- **Exact identical check names (58):** `empty_reports`, `sidebar_no_radio_circles`, `sidebar_no_duplicate_nav`, `reject_empty_inspection`, `enlarge_image_dialog`, `workflow_above_minimum_pass`, `workflow_combined_unconfirmed_incomplete`, `second_excel_size`, `history_filter`, `analytics_filters`, `no_exception:{pcb_profiles,dashboard,inspection_history,analytics,reports,settings}` (6), `viewport:{1366x768,1440x900,1920x1080}:{7 pages}` (21), and `layout:{1366x768,1440x900,1920x1080}:{7 pages}` (21). Total: `58`.
- **Renamed 1:1 with equivalent coverage (15):**
  - `no_exception:new_inspection_initial` → `no_exception:new_inspection`
  - `workflow_matched_inventory_pass` → `workflow_minimum_met_pass`
  - `stale_result_cleared_on_profile_change` → `stale_result_cleared_on_profile`
  - `workflow_missing_components_review` → `workflow_missing_review`
  - `workflow_circuit_defects_fail` → `workflow_circuit_fail`
  - `pair_reset` → `correspondence_reset_both_channels`
  - `golden_reference_auto_detect` → `golden_detect_populated`
  - `redetect_requires_review` → `golden_redetect_resets_approval`
  - `golden_save` → `golden_save_ok`
  - `dashboard_reconciled_5_of_5` → `dashboard_reconciled_7_of_7` (expanded to include `ERROR` & `DETECTION ONLY`)
  - `reports_generate_{excel,json,csv,pdf}_ui` (4) → `download_{xlsx,json,csv,pdf}` (4)
  - `runtime_devices` → `settings_runtime_devices`
- **Removed checks:** **0** (`58 + 15 = 73` V3.1 checks fully accounted for).
- **New V3.1.1 checks (+6 → `58 + 15 + 6 = 79` total):**
  1. `sidebar_version_3_1_1`
  2. `def01_no_minimum_filter_ui`
  3. `settings_version_3_1_1`
  4. `dashboard_table_no_clip:1366x768`
  5. `dashboard_table_no_clip:1440x900`
  6. `dashboard_table_no_clip:1920x1080`

### Custom HTML Rendering Safety Findings
- `src/app/pages/dashboard.py` (`Recent Inspections` HTML table): **SAFE** — every dynamic cell (`inspection_id`, `created_at`, `profile_name`, `profile_revision`, `inspection_mode`, `missing_total`, `defect_count`) is wrapped in `html.escape()`, and `overall_status` goes through `status_badge_html()` (escaped label + constant dict colors).
- `src/app/components/sidebar.py`: **SAFE** — `current_operator`, `comp_state`, `APP_VERSION`, and group labels escaped via `html.escape()`.
- **Two pre-existing unescaped sites caught & fixed:**
  - `src/app/pages/pcb_profiles.py` (`profile['name']`, `profile['revision']`, `profile['profile_id']`, `method_disp`, `profile['updated_at']`) → wrapped with `html.escape()`.
  - `src/app/pages/history.py` (`detail['operator_name']`, `detail['reference_method']`) → wrapped with `html.escape()`.
- **Regression test added:** `test_dashboard_and_html_escaping_safety` in `tests/test_v3_1_1_regression.py` (`try/finally: st.cache_resource.clear()` prevents cache leakage into `test_startup`).
