# V3.1.0 verification on Windows, 31 December 2026

Python 3.12.7. All final commands below exited 0. Pytest reported no failures or skips. Times in seconds are elapsed command times where recorded. Subsets overlap the full runs.

|Run|Result|Seconds|
|---|---|---:|
|Pre-edit host pytest|142 passed|18.75 pytest|
|Host pytest|155 passed|32.16|
|Fresh CPU pytest|155 passed|32.92|
|test_upgraded_system|21 passed|19.52|
|test_v3_regression|19 passed|19.86|
|validate_run|All validations passed|11.44|
|test_thresholds|Five threshold checks|12.52|
|test_workflow_scenarios|Eight legacy combinations|8.52|
|test_real_inference|Blank synthetic image, real weights|13.36|
|benchmark_v31|Real images, 30 measured predictions|18.66|
|run_v31_ui|73/73, no skips|142.50|

## Installation and reproduction

Run these commands in PowerShell from the repository root. The Python launcher did not locate the installed interpreter, so use its explicit path. Use an unused virtual environment directory for another clean run.

```powershell
$py = 'C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe'
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = "$PWD"
& $py -m venv .v31/minenv
$cpu = '.\.v31\minenv\Scripts\python.exe'
& $cpu -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
& $cpu -m pip install -r requirements.txt
& $cpu -m pip install -r requirements-dev.txt
& $cpu -m pip check
& $cpu -c "import streamlit,torch,torchvision,ultralytics,cv2,pandas,openpyxl,reportlab,yaml,numpy,altair,PIL,playwright,pypdf,pytest"
& $cpu -m pytest -q
& $py -m pytest -q
& $py -m pytest -q tests/test_upgraded_system.py
& $py -m pytest -q tests/test_v3_regression.py
& $py tests/validate_run.py
& $py tests/test_thresholds.py
& $py tests/test_workflow_scenarios.py
& $py tests/test_real_inference.py
& $py -m tests.benchmark_v31
```

The CPU environment had system site packages disabled. It installed torch 2.16.0+cpu, torchvision 0.29.2+cpu, Streamlit 1.69.0 and Ultralytics 8.4.268. The install completed after network access was available. The tested combination of pandas 2.3.3 and NumPy 2.5.5 passed imports and regression checks. Major version 3 compatibility remains untested. The requirements include pypdf directly now. The existing CUDA environment was left intact.

For a separate compatible CUDA 12.6 installation, replace the CPU index command with the following command in that separate environment before installing requirements.

```powershell
& $gpuPython -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
```

Here $gpuPython is the new environment's python.exe. This alternative clean GPU install was not run. The existing CUDA build was tested with real inference. Host packages and drivers were unchanged.

For an ordinary new environment that includes Playwright and pypdf, run the following after dependency installation. The original CUDA host used its existing Chromium installation and an isolated copy of the clean environment's pypdf package on PYTHONPATH.

```powershell
& $cpu -m playwright install chromium
& $cpu tests/run_v31_ui.py
# Exact host invocation used for final browser evidence
$env:PLAYWRIGHT_BROWSERS_PATH = 'C:\Users\Legion\AppData\Local\ms-playwright'
$env:PYTHONPATH = "$PWD\.v31\pdf"
& $py tests/run_v31_ui.py
```

The isolated server used a unique AOI_AUDIT folder. The clean Streamlit health endpoint returned HTTP 200. AppTest executed the UI in both environments.

```powershell
$env:AOI_AUDIT = (New-Item -ItemType Directory -Path (Join-Path $PWD ".v31/smoke-$([guid]::NewGuid())")).FullName
& $cpu -m streamlit run docs/audit_artifacts/run_v3_audit_app.py --server.port=18533 --server.headless=true --server.address=127.0.0.1
```

## Browser evidence

The test requires local trained weights and these external fixture paths.

- D:\PCB\New folder\Arduino-uno.jpg
- D:\PCB\Dataset\archive (1)\DeepPCB\images\val\00041028.jpg

The seven pages passed 1366×768, 1440×900 and 1920×1080 checks for exceptions, overflow and selected visible title, KPI and sidebar bounding boxes. The isolated browser run covered empty reports, three manual fixtures, five saved inspections, golden registration, enlarged images, stale state, analytics and history. No traceback or ArrowInvalid appeared in the final server log. See [results](v3_1_screenshots/results.json) and local screenshots. Image-bearing captures are withheld from the review archive.

An exact unsized Excel button matched zero controls. The historic 39/40 result was not independently reproduced on the newer baseline. The size-tolerant accessible selector received actual downloads. For INS-20261231-105418-7919, Excel was 12,358 bytes, JSON 27,130, CSV 7,242 and PDF 392,411. INS-20261231-105400-757F produced an 11,560-byte workbook with two suspected missing resistors. Both workbooks opened with openpyxl. Summary, Inventory Comparison, Detected Components and Circuit Defects headers, class quantities, ID, verdict and correspondence were checked against isolated SQLite and UI values. CSV and JSON were parsed and compared. pypdf read the PDF pages and verified policy, ID, component count, class, verdict and correspondence. Files remain in .v31/browser-4ksxqmbh.

## Regression coverage

- T01–T10 cover per-class boundaries, neutral rows, no eligible minimum and empty predictions in test_v3_1_regression and test_v3_regression.
- T11–T20 cover errors, invalid inputs, profiles, fingerprints, edited approval, threshold, profile and pair invalidation with automated tests and browser checks.
- T21–T25 use real circuit inference and 84 controlled status combinations.
- T26–T30 and T34 cover exports, repeated migration, old values, transactional snapshots, reruns and intentional repeats.
- T31–T32 combine actual output devices with simulated failure paths. No physical GPU exhaustion was induced.
- T33 and T35–T37 use dashboard checks, all seven pages, enlargement and five downloads. T38 uses fresh health and startup tests.

## Intermediate failures

The first post-edit regression run exited 1 with 141 passes and one failure in 22.30 seconds. Restoring the inadvertently removed empty inventory fixture corrected it. The first browser run exited 1 after 98.8 seconds because the selected ID was absent from accessible page text. Reports now explicitly identifies the selected inspection and policy. The focused download rerun exited 0 in 25.51 seconds before the complete rerun.

## Supplemental editor test

The new Playwright package expected a missing Chromium revision (exit 1, 7.16 s). The installed host browser drove the clean CPU server. A canvas click hit the grid overlay (exit 1, 50.04 s). Single-key entry left the total unchanged (exit 1, 20.86 s). Another attempt saved the first quantity but the second keystroke did not update that cell (exit 1, 25.86 s). The final test double-clicked numeric cells on two rows and asserted both rendered totals. It saved CPU then Auto to SQLite, verified disabled approval for blank quantities, reviewed 5, added 7, verified approval was cleared, reconfirmed and saved. Exit 0 in 32.09 s. A separate SQLite read confirmed approved manual profile PRF-00F3FF00 with battery 5 and button 7. The isolated run directory is .v31/browser-67bfg09q.

```powershell
$env:AOI_BROWSER_PYTHON = $py
$env:PLAYWRIGHT_BROWSERS_PATH = 'C:\Users\Legion\AppData\Local\ms-playwright'
& $cpu tests/run_editor_ui.py
```

The [tested CPU packages](v3_1_packages.txt) record the completed installation. Use the bundled browser version for a new installation. The CUDA setup instructions describe an alternative environment. No driver or global package changes were made.
