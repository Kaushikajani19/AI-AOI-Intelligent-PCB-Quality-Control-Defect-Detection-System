# PCB AOI Suite 3.1.0 GPU benchmark

## What the CPU label meant

Three repeated calls per channel using the previous prediction options, without a device argument, returned CUDA boxes on this workstation. The loaded YOLO object's device still read CPU on all six calls. V3 read that property before prediction. An old CPU label is insufficient evidence that a previous inspection ran on CPU.

V3.1 requests a device explicitly and measures the output tensor device. Settings shows the last successful prediction duration for each cached model in the current selection. A checkpoint load alone has no verified runtime. The inspection record retains the distinct devices used by successful channels. New inspection snapshots also store runtime metadata when available.

## Protocol

Run `python -m tests.benchmark_v31` in the application root. The recorded environment used Python 3.12.7, PyTorch 2.14.1+cu126, CUDA runtime 12.6, Ultralytics 8.4.183 and an NVIDIA GeForce RTX 4060 Laptop GPU (8,188 MiB reported by nvidia-smi). Both CPU and GPU trials used this same environment.

Each device and channel used two warm-ups followed by five predictions. CUDA was synchronized before each measurement and after the prediction returned. Times cover the predict call, including framework preprocessing and postprocessing. They exclude disk loading, UI, database writes, and application annotation. Prediction size 640, confidence 0.25 and IoU 0.45 stayed constant.


Processing includes predictions, annotations and comparison through the channel decision on a decoded image. Times are sample medians in milliseconds. Measurements on a shared workstation may vary with background load.

|Channel|Request|Observed|Predict|Processing|Count|Mean confidence|Decision|Peak allocated MiB|
|---|---|---|---:|---:|---:|---:|---|---:|
|CH01|CPU|cpu|318.09|333.32|45|0.63195503|PASS|-|
|CH01|CUDA|cuda:0|25.46|42.96|45|0.63192119|PASS|189.52|
|CH01|Auto|cuda:0|24.91|42.98|45|0.63192119|PASS|343.42|
|CH02|CPU|cpu|283.73|295.89|9|0.84596282|FAIL|-|
|CH02|CUDA|cuda:0|21.04|38.1|9|0.84592667|FAIL|265.05|
|CH02|Auto|cuda:0|25.5|42.24|9|0.84592667|FAIL|421.68|

CH01 on Arduino-uno.jpg found 15 capacitors, 1 clock, 7 connectors, 9 ICs, 10 resistors, 2 LEDs and 1 switch. CH02 on DeepPCB 00041028.jpg found 1 copper, 1 pin_hole, 3 spur, 2 mousebite, 1 short and 1 open. All timed class counts and verdicts agreed. Confidence differences below 0.00004 in the means had no observed decision impact. The peak is process allocation, including resident models. These independent images and controlled requirements establish execution and comparison behavior only.

[Raw measurements](v3_1_screenshots/benchmark.json)
