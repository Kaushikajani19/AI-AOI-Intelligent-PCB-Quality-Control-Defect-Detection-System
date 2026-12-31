# V3.1 test results

Windows, Python 3.12.7. The baseline began on December 30, 2026. Final evidence was captured on December 31, 2026 using the workstation clock. The repository root was D:\PCB\PCB_AOI.

## Baseline and outcomes

| Command | V3 baseline | Final | Exit |
|---|---|---|---:|
| python -m pytest -q tests | 46 passed | 142 passed, 0 skipped | 0 |
| python -m pytest -q | Baseline scoped to tests | 142 passed, 0 skipped, 18.52 s | 0 |
| .v31/env/Scripts/python -m pytest -q | New environment | 142 passed, 0 skipped, 16.97 s | 0 |
| python tests/validate_run.py | Passed | Passed | 0 |
| python tests/test_thresholds.py | Passed | Passed, mock propagation | 0 |
| python tests/test_workflow_scenarios.py | Passed | Passed, controlled legacy scenarios | 0 |
| python tests/test_real_inference.py | Passed | Passed, real models on blank synthetic input | 0 |
| python -m tests.benchmark_v31 | New | Two real image samples, CPU/CUDA/Auto | 0 |
| python tests/run_v31_ui.py | 40/40 original checks in isolated copy | 71/71, no skips | 0 |
| Fresh imports, pip check, Streamlit health | New | Passed | 0 |

The earlier 40-pytest claim referred to narrower coverage. Both original test modules remain present. The V2 failure-preservation case now passes explicit same-board confirmation, with the original FAIL assertion retained. The matrix separately exercises absent, false and true confirmation. The 84 matrix entries cover seven component scenarios, four circuit outcomes and three confirmation states. Other regressions cover malformed summaries, duplicates, failed inserts, rollback, profile changes, cache identities, fallback and startup.

## Installation and reproduction

Run these commands in PowerShell from the repository root. The Python launcher did not locate the installed interpreter, so use its explicit path. Use an unused virtual environment directory for another clean run.

```powershell
$py = 'C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe'
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = "$PWD"
& $py -m venv .v31/env
$cpu = '.\.v31\env\Scripts\python.exe'
& $cpu -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu --retries 2
& $cpu -m pip install -r requirements-dev.txt pypdf
& $cpu -m pip install --no-index -r requirements-dev.txt
& $cpu -m pip check
& $cpu -c "import streamlit,torch,torchvision,ultralytics,cv2,pandas,openpyxl,reportlab,yaml,numpy,altair,PIL,playwright,pypdf,pytest"
& $cpu -m pytest -q
& $py -m pytest -q
& $py -m pytest -q tests
& $py tests/validate_run.py
& $py tests/test_thresholds.py
& $py tests/test_workflow_scenarios.py
& $py tests/test_real_inference.py
& $py -m tests.benchmark_v31
```

The CPU environment had system site packages disabled. It installed torch 2.16.0+cpu, torchvision 0.29.2+cpu, Streamlit 1.69.0 and Ultralytics 8.4.267. The install completed after network access was available. The final declarations were checked against that environment without additional downloads. The requirements include pypdf directly now. The existing CUDA environment was left intact.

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

The runner creates a unique directory under .v31 and sets AOI_AUDIT before starting the server. The fresh health check used the following equivalent command with a separate temporary AOI_AUDIT directory. A GET of /_stcore/health returned HTTP 200 and body ok. Streamlit AppTest separately executed application initialization, opened New Inspection and navigated to Dashboard in both environments.

```powershell
$env:AOI_AUDIT = (New-Item -ItemType Directory -Path (Join-Path $PWD ".v31/smoke-$([guid]::NewGuid())")).FullName
& $cpu -m streamlit run docs/audit_artifacts/run_v3_audit_app.py --server.port=18533 --server.headless=true --server.address=127.0.0.1
```

## Browser evidence

The test requires local trained weights and these external fixture paths.

- D:\PCB\New folder\Arduino-uno.jpg
- D:\PCB\Dataset\archive (1)\DeepPCB\images\val\00041028.jpg

All seven pages passed at 1366×768, 1440×900 and 1920×1080. There were 21 overflow/exception checks and 21 additional geometry checks on section headings, verdicts, KPI values and sidebar buttons. The suite checks sidebar navigation, empty reports, missing uploads, five reconciled inspections, matched and edited reference counts, unconfirmed combined results, replacing each uploaded image, enlargement, history filtering, golden detection and save, renewed confirmation, settings and exports. Manual entry was opened. The automated browser did not exercise every possible editor operation or every pixel of the layout.

The combined fixture had 45 components, 9 defects, PASS/FAIL channel statuses, and INCOMPLETE overall. It was deliberately unconfirmed. No physical defect was introduced into a board.

| Browser file for INS-20261231-103138-23D4 | Bytes | Verification |
|---|---:|---|
| XLSX | 12,442 | OpenPyXL, all four sheets, headers, 22 inventory rows, 45 detection rows, nine defects, counts, ID, decision and correspondence |
| JSON | 27,701 | Parsed metadata, arrays and inventory total |
| CSV | 7,135 | Parsed sections, metadata, totals and row counts |
| PDF | 389,050 | Parsed pages and extracted ID, verdict, independent confirmation, resistor and count text |

[Machine-readable checks](v3_1_screenshots/results.json) and [34 screenshots](v3_1_screenshots/) are available locally. The archive omits screenshots that could show input imagery. The browser logs and generated reports remain in .v31/browser-qgto2y1t.

## Intermediate failures and resolution

- Sandboxed pip initially reported getaddrinfo 11001. The authorized network retry succeeded. Initial sandbox browser launch exited 1 because its private Playwright directory had no browser. The installed Chromium path resolved this.
- The current baseline browser script passed 40/40. The historical 39/40 was not reproduced unchanged. An exact unsized label on the actual download button matched zero elements. The visible text was Download Excel (12.2 KB). The former visibility-only check could not establish file validity.
- The initial 139-test pass was followed by a standalone validate_run exit 1. Assigning identity attributes to an immutable model stand-in failed. The cache now owns the identity. The final script exited 0.
- New startup test attempts failed with 140 passed/1 failed and later 141 passed/1 failed, exit 1. AppTest resolved the path relative to tests, and the next attempt expected Dashboard on startup. The test now uses an absolute path, verifies New Inspection and explicitly navigates to Dashboard.
- A 69/69 intermediate browser run revealed a server-side Arrow conversion warning for mixed numeric and placeholder text. Display columns were normalized. The final 71/71 server log had no traceback or ArrowInvalid entry.

## Limits

Physical matched-channel samples, electrical function, independent full-dataset accuracy, actual GPU exhaustion and arbitrary screen dimensions remain unverified. Timing and accuracy are distinct. The browser verification used the host installation. The clean CPU install used its own startup and automated tests.
