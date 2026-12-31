# PCB AOI Suite V3.1.0 implementation report

**PASS for AC01–AC18.** The scope is software behavior on uploaded images. Physical qualification remains open.

## Starting point and preservation

The main branch at d5515af0dfa98f2d68ca4da33b277fafba8c5e7f had uncommitted modifications and untracked work. The checkout already contained V3.1 runtime selection, reference fingerprinting, report fixes and a 142-test suite. Inventory equality still affected decisions. No applicable AGENTS.md was present. Port 8501 did not return a healthy response and the historical PID 20596 was absent. Tests used isolated storage and loopback ports 18532 and 18533. No production process was stopped. No commit, push, training or driver changes were made.

Private archives at the application root are before_minimum_20261231_104450.zip and pre_V3_1_20261230_231144.zip. The first retains the prior review ZIP, data, source, guide and prior reports. The second contains the original protected models and repository datasets. Two data files and 24 model and dataset files matched their backups by SHA-256. Prior V3.1 reports in history refer to their original snapshots. V2/V3 reports retain their original results.

## Changes and evidence

[Minimum verification and status matrix](MISSING_ONLY_IMPLEMENTATION_REPORT.md) · [Installation, failures and tests](V3_1_TEST_RESULTS.md) · [GPU measurements](V3_1_GPU_BENCHMARK.md) · [Diagrams](architecture.md)

The removed module was src/inspection/extra_checker.py. Callers, mock results, comparison tables, decision logic and report schemas now use minimum quantities. A source search retained an unrelated geometry offset comment and a compatibility filter for a retired SQL column. Tests retain historical fixtures and negative assertions. Existing standalone spatial helpers remain outside the production count verdict. Historical explanations may still describe previous findings.

New inspections begin in New Inspection. Run from the application root with Python 3.12 and local weights installed.

```powershell
& 'C:\Users\Legion\AppData\Local\Programs\Python\Python312\python.exe' -m streamlit run src/app/main.py --server.address=127.0.0.1 --server.port=8501
```

Settings separates hardware availability from measured inference. Each model and device request has a distinct cache identity. Unavailable CUDA resolves to CPU with a reason. A recognized GPU failure permits one CPU retry after resetting the predictor. Unrelated errors propagate. GPU exhaustion was simulated. The accelerator measurement used physical RTX hardware.

|Criterion|Result|Evidence|
|---|---|---|
|AC01|PASS|Active code search and inventory tests|
|AC02|PASS|Dedicated checker deleted, no imports|
|AC03|PASS|Lower Minimum browser PASS and 10/15 regression|
|AC04|PASS|Two missing resistors despite higher capacitor count|
|AC05|PASS|Browser golden and manual approved saves|
|AC06|PASS|Approval guards and invalid reference regressions|
|AC07|PASS|84 matrix cases and real circuit rejection|
|AC08|PASS|Legacy migration repeated with raw SQL comparisons|
|AC09|PASS|Seven-page text assertions and source review|
|AC10|PASS|Four parsed report formats|
|AC11|PASS|Five downloaded files compared with UI and SQLite|
|AC12|PASS|Both channels produced cuda:0 tensors, fallback tests|
|AC13|PASS|Clean Python 3.12 CPU install, imports, pip check, startup and real models|
|AC14|PASS|155 tests per environment, 73 browser checks and editor run|
|AC15|PASS|21 layout and viewport pairs|
|AC16|PASS|Scope, master guide, viva, architecture and release notes|
|AC17|PASS|Protected hashes, backup and working-tree record|
|AC18|PASS|Controlled minima and separate real images documented|

The review ZIP includes a SHA-256 inventory of its payload. The working-tree record distinguishes the base commit from local changes. Reproduction requires separately supplied model weights and the documented sample inputs. The 34 local screenshots include input imagery. Only selected captures without uploaded images are distributed.
