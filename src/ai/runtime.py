"""Device policy for the two YOLO channels. Measurements belong to the model instance."""
import time

import torch


def resolve_device(request):
    if request not in ("Auto", "CPU", "CUDA"):
        raise ValueError(f"Invalid inference device: {request}")
    if request == "CPU":
        return "cpu", ""
    if not torch.cuda.is_available():
        return "cpu", "CUDA unavailable in this runtime"
    return "cuda:0", ""


def predict(model, **options):
    request = vars(model).get("_aoi_request", "Auto")
    device, reason = resolve_device(request)
    model._aoi_run = None
    start = time.perf_counter()
    try:
        results = model.predict(device=device, **options)
    except (RuntimeError, ValueError) as exc:
        message = str(exc).lower()
        recoverable = isinstance(exc, torch.cuda.OutOfMemoryError) or any(
            phrase in message for phrase in (
                "cuda out of memory", "invalid cuda 'device=", "no kernel image is available",
                "cuda driver version is insufficient", "cuda is not available",
                "no cuda gpus are available", "cuda error: invalid device ordinal",
            )
        )
        if device == "cpu" or not recoverable:
            raise
        reason = f"CUDA unavailable during prediction: {str(exc).splitlines()[0]}"
        model.to("cpu")
        model.predictor = None
        device = "cpu"
        results = None

    if results is None and reason:
        results = model.predict(device="cpu", **options)
    # Use result tensors, including empty boxes, as evidence of execution.
    tensor = getattr(results[0].boxes, "data", None)
    actual = getattr(tensor, "device", None)
    if actual is not None and str(actual).startswith("cuda"):
        torch.cuda.synchronize(actual)
    if actual is not None and str(actual) != device:
        reason = f"Backend returned {actual} instead of {device}"
    model._aoi_run = {
        "device": str(actual) if actual is not None else "unverified",
        "duration_ms": round((time.perf_counter() - start) * 1000, 2),
        "fallback": reason,
    }
    return results
