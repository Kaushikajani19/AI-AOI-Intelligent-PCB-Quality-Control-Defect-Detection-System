# PCB AOI Suite 3.1.0 GPU benchmark

## What the CPU label meant

Three repeated calls per channel using the previous prediction options, without a device argument, returned CUDA boxes on this workstation. The loaded YOLO object's device still read CPU on all six calls. V3 read that property before prediction. An old CPU label is insufficient evidence that a previous inspection ran on CPU.

V3.1 requests a device explicitly and measures the output tensor device. Settings shows the last successful prediction duration for each cached model in the current selection. A checkpoint load alone has no verified runtime. The inspection record retains the distinct devices used by successful channels. Per-model durations and fallback messages are session telemetry.

## Protocol

Run `python -m tests.benchmark_v31` in the application root. The recorded environment used Python 3.12.7, PyTorch 2.14.1+cu126, CUDA runtime 12.6, Ultralytics 8.4.183 and an NVIDIA GeForce RTX 4060 Laptop GPU (8,188 MiB reported by nvidia-smi). Both CPU and GPU trials used this same environment.

Each device and channel used two warm-ups followed by five predictions. CUDA was synchronized before each measurement and after the prediction returned. Times cover the predict call, including framework preprocessing and postprocessing. They exclude disk loading, UI, database writes, and application annotation. Prediction size 640, confidence 0.25 and IoU 0.45 stayed constant.

| Channel | CPU median ms | CUDA median ms | Auto median ms | CPU/CUDA | Count | Verdict |
|---|---:|---:|---:|---:|---:|---|
| Component_best.pt on Arduino-uno.jpg | 274.03 | 24.38 | 23.11 | 11.24× | 45 | PASS |
| DeepPCB.pt on 00041028.jpg | 277.66 | 26.33 | 29.09 | 10.55× | 9 | FAIL |

All five samples per condition agreed on counts and decisions. Explicit CUDA and Auto both returned cuda:0. No fallback occurred. Mean confidence changed from 0.631955 to 0.631921 on CH-01 and from 0.845963 to 0.845927 on CH-02. These are averages over detections, not accuracy or box-level agreement.

Peak PyTorch process allocations during explicit CUDA were 189.52 MiB and 265.05 MiB respectively. Previously allocated models can remain resident. These figures do not measure total driver usage or isolated model size.

The initial trial measured CPU/CUDA medians of 255.29/19.16 ms and 282.20/17.79 ms. The table uses the final repeat. Timing varied with workstation activity. These ratios compare forced CPU with forced CUDA and do not establish a V3-to-V3.1 speedup.

[Initial and final raw measurements](v3_1_screenshots/benchmark.json)

## Scope

The component inventory is a controlled fixture. The DeepPCB validation image is from another board. Independent findings do not establish physical board correspondence, model accuracy on unseen boards, or production throughput. GPU unavailability and out-of-memory recovery have simulated regression coverage. No deliberate hardware exhaustion or driver changes were performed.
