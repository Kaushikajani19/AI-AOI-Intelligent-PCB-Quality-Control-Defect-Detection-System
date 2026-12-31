"""Run from the repo with python -m tests.benchmark_v31. No persistence."""
import json
import statistics
from collections import Counter
from time import perf_counter
from pathlib import Path

from PIL import Image
import torch
import ultralytics

from src.ai.model_manager import ModelManager
from src.ai.detection_engine import run_component_inspection, run_circuit_inspection
from src.inspection.inventory_checker import InventoryChecker
from src.inspection.decision_engine import DecisionEngine

BASE = Path(__file__).resolve().parents[2]
EXPECTED = dict(capacitor=15, clock=1, connector=7, ic=9, led=2, resistor=10, switch=1)


def benchmark():
    decision = DecisionEngine()
    data = {"torch": torch.__version__, "ultralytics": ultralytics.__version__,
            "cuda": torch.version.cuda, "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}
    for request in ("CPU", "CUDA", "Auto"):
        if request == "CUDA" and not data["gpu"]:
            continue
        mm = ModelManager(request)
        data[request] = {}
        for channel, path in [
            ("CH01", "New folder/Arduino-uno.jpg"),
            ("CH02", "Dataset/archive (1)/DeepPCB/images/val/00041028.jpg"),
        ]:
            img = Image.open(BASE / path).convert("RGB")
            component = channel == "CH01"
            model = mm.get_component_model() if component else mm.get_defect_model_by_name("DeepPCB")
            gpu = request != "CPU" and data["gpu"]
            times, counts, statuses, confidences = [], [], [], []
            elapsed, classes = [], []
            for i in range(7):
                if gpu:
                    torch.cuda.synchronize()
                    if i == 2:
                        torch.cuda.reset_peak_memory_stats()
                start = perf_counter()
                if component:
                    result = run_component_inspection(img, model, 0.25, 0.45, {"components": []}, 1.5)
                    inventory = InventoryChecker().compare(
                        [dict(class_name=k, expected_qty=v) for k, v in EXPECTED.items()], result["detected_counts"])
                    status = decision.evaluate_component_channel(result, inventory, True)
                    detections = result["detected_components"]
                else:
                    result = run_circuit_inspection(uploaded_image=img, defect_model=model,
                                                   conf_slider=0.25, iou_slider=0.45, defect_mode=False)
                    status = decision.evaluate_circuit_channel(result)
                    detections = result["defects"]
                assert result["success"], result["error"]
                if i >= 2:
                    if gpu:
                        torch.cuda.synchronize()
                    elapsed.append(round((perf_counter() - start) * 1000, 2))
                    classes.append(dict(Counter(d["class_name"] for d in detections)))
                    times.append(result["runtime"]["duration_ms"])
                    counts.append(len(detections))
                    statuses.append(status["status"])
                    confidences.append(statistics.mean(d["confidence"] for d in detections))
            data[request][channel] = dict(runtime=result["runtime"], ms=times, median_ms=statistics.median(times),
                counts=counts, decisions=statuses, classes=classes,
                channel_ms=elapsed, median_channel_ms=statistics.median(elapsed), mean_confidence=statistics.mean(confidences),
                peak_process_MiB=torch.cuda.max_memory_allocated()/2**20 if gpu else None)
    print("BENCHMARK " + json.dumps(data))


if __name__ == "__main__":
    benchmark()
