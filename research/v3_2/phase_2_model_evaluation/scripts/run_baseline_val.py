"""Phase 2 — Regime A: Standard low-confidence Ultralytics val() baseline evaluation.

Evaluates all 5 frozen active YOLO11m checkpoints on:
  - original `val` split
  - original `test` split (historical-split baseline diagnostic!)
  - exposure-filtered `test` subsets (where meaningful and >= 10 images remain)

Saves:
  - val_runs/<model>_<split>/ (curves, confusion matrices, args, predictions)
  - baseline_metrics.csv
  - per_class_metrics.csv
  - baseline_commands_log.json
Does NOT modify any weights, configs, or original datasets.
"""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path

import numpy as np
import torch
from ultralytics import YOLO

P1_DIR = Path(r"D:\PCB\PCB_AOI\research\v3_2\phase_1_dataset_audit")
OUT_DIR = Path(r"D:\PCB\PCB_AOI\research\v3_2\phase_2_model_evaluation")
CFG_DIR = OUT_DIR / "evaluation_configurations"
VAL_RUNS = OUT_DIR / "val_runs"

MODELS = [
    ("Component", r"D:\PCB\PCB_AOI\models\trained\Component\Component_best.pt"),
    ("DeepPCB", r"D:\PCB\PCB_AOI\models\trained\DeepPCB\DeepPCB.pt"),
    ("DsPCBSD+", r"D:\PCB\PCB_AOI\models\trained\DsPCBSD+\DsPCBSD+.pt"),
    ("HRIPCB", r"D:\PCB\PCB_AOI\models\trained\HRIPCB\HRIPCB.pt"),
    ("TDD-PCB", r"D:\PCB\PCB_AOI\models\trained\TDD-PCB\PDD-PCB-best.pt"),
]

# Fixed standard Regime A evaluation parameters
VAL_KWARGS = {
    "imgsz": 640,
    "conf": 0.001,
    "iou": 0.7,
    "batch": 16,
    "max_det": 300,
    "half": False,
    "agnostic_nms": False,
    "plots": True,
    "save_json": False,
    "device": 0 if torch.cuda.is_available() else "cpu",
    "workers": 0,  # Windows deterministic/safe
    "verbose": False,
}


def run_one(model_name: str, ckpt_path: str, yaml_path: Path, split: str, run_label: str) -> tuple[dict, list[dict], dict]:
    t0 = time.perf_counter()
    model = YOLO(ckpt_path)
    run_name = f"{model_name}_{run_label}"
    kwargs = dict(VAL_KWARGS)
    kwargs.update({
        "data": str(yaml_path),
        "split": split,
        "project": str(VAL_RUNS),
        "name": run_name,
        "exist_ok": True,
    })
    print(f"\n[VAL] {model_name} | {run_label} | split={split} | yaml={yaml_path.name}", flush=True)
    res = model.val(**kwargs)
    elapsed = round(time.perf_counter() - t0, 2)

    box = res.box
    mp = float(box.mp)
    mr = float(box.mr)
    f1 = (2.0 * mp * mr / (mp + mr)) if (mp + mr) > 0 else 0.0
    map50 = float(box.map50)
    map50_95 = float(box.map)
    map75 = float(box.map75) if hasattr(box, "map75") else 0.0

    # Per-class GT counts & AP values
    names = model.names
    nc = len(names)
    ap_cls_idx = [int(i) for i in getattr(box, "ap_class_index", [])]
    nt_per_class = getattr(res, "nt_per_class", None)
    nt_per_image = getattr(res, "nt_per_image", None)
    # In ultralytics, box.p, box.r, box.f1, box.ap50, box.ap are aligned with ap_class_index
    ap_pos_map = {cid: pos for pos, cid in enumerate(ap_cls_idx)}

    per_class_rows: list[dict] = []
    tot_gt = 0
    absent_classes: list[str] = []
    for cid in range(nc):
        cname = names[cid]
        gt_cnt = int(nt_per_class[cid]) if (nt_per_class is not None and cid < len(nt_per_class)) else 0
        img_cnt = int(nt_per_image[cid]) if (nt_per_image is not None and cid < len(nt_per_image)) else 0
        tot_gt += gt_cnt
        if cid in ap_pos_map and gt_cnt > 0:
            pos = ap_pos_map[cid]
            cp = float(box.p[pos])
            cr = float(box.r[pos])
            cf1 = float(box.f1[pos])
            cap50 = float(box.ap50[pos])
            cap50_95 = float(box.ap[pos])
            status = "EVALUATED"
        else:
            cp = cr = cf1 = cap50 = cap50_95 = ""
            status = "NOT_EVALUABLE_ZERO_GT"
            absent_classes.append(cname)
        per_class_rows.append({
            "model": model_name,
            "eval_label": run_label,
            "split": split,
            "class_id": cid,
            "class_name": cname,
            "gt_instances": gt_cnt,
            "gt_images": img_cnt,
            "precision": round(cp, 5) if isinstance(cp, float) else "",
            "recall": round(cr, 5) if isinstance(cr, float) else "",
            "f1": round(cf1, 5) if isinstance(cf1, float) else "",
            "ap50": round(cap50, 5) if isinstance(cap50, float) else "",
            "ap50_95": round(cap50_95, 5) if isinstance(cap50_95, float) else "",
            "status": status,
        })

    n_imgs = int(getattr(res, "n_images", 0) or sum(1 for _ in []))
    # Pull actual processed image count from yaml/speed if needed
    speed = {k: round(float(v), 3) for k, v in (getattr(res, "speed", {}) or {}).items()}
    base_row = {
        "model": model_name,
        "eval_label": run_label,
        "split": split,
        "yaml_file": str(yaml_path),
        "device": str(kwargs["device"]),
        "imgsz": kwargs["imgsz"],
        "conf": kwargs["conf"],
        "nms_iou": kwargs["iou"],
        "max_det": kwargs["max_det"],
        "classes_total": nc,
        "classes_evaluated": len(ap_cls_idx),
        "classes_absent": ",".join(absent_classes),
        "gt_instances_total": tot_gt,
        "precision": round(mp, 5),
        "recall": round(mr, 5),
        "f1_from_pr": round(f1, 5),
        "map50": round(map50, 5),
        "map75": round(map75, 5),
        "map50_95": round(map50_95, 5),
        "inference_ms_per_img": speed.get("inference", ""),
        "preprocess_ms_per_img": speed.get("preprocess", ""),
        "postprocess_ms_per_img": speed.get("postprocess", ""),
        "elapsed_seconds": elapsed,
        "output_dir": str(VAL_RUNS / run_name),
    }
    print(
        f"  -> P={mp:.5f} R={mr:.5f} F1={f1:.5f} mAP50={map50:.5f} mAP50-95={map50_95:.5f} "
        f"cls_eval={len(ap_cls_idx)}/{nc} gt={tot_gt} ({elapsed:.1f}s)",
        flush=True,
    )
    cmd_log = {
        "model": model_name,
        "ckpt_path": ckpt_path,
        "eval_label": run_label,
        "kwargs": kwargs,
        "elapsed_seconds": elapsed,
        "speed_ms": speed,
    }
    return base_row, per_class_rows, cmd_log


def main() -> None:
    VAL_RUNS.mkdir(parents=True, exist_ok=True)
    prov_summary = json.loads((OUT_DIR / "provenance_summary.json").read_text(encoding="utf-8"))["provenance_by_dataset"]

    baseline_rows: list[dict] = []
    per_class_rows: list[dict] = []
    commands_log: list[dict] = []

    for model_name, ckpt_path in MODELS:
        eval_yaml = CFG_DIR / f"{model_name}_eval.yaml"
        # 1. Original val split
        b, pc, cl = run_one(model_name, ckpt_path, eval_yaml, "val", "val_original")
        baseline_rows.append(b); per_class_rows.extend(pc); commands_log.append(cl)
        # 2. Original test split (historical-split baseline diagnostic)
        b, pc, cl = run_one(model_name, ckpt_path, eval_yaml, "test", "test_original")
        baseline_rows.append(b); per_class_rows.extend(pc); commands_log.append(cl)
        # 3. Exposure-filtered subsets (where defined and >= 10 images)
        pinfo = prov_summary.get(model_name, {})
        if "filtered_yaml" in pinfo:
            fy = Path(pinfo["filtered_yaml"])
            lbl = "test_no_parent_overlap" if model_name == "Component" else (
                  "test_no_template_overlap" if model_name == "DeepPCB" else
                  "test_no_mae5_neardup")
            b, pc, cl = run_one(model_name, ckpt_path, fy, "test", lbl)
            baseline_rows.append(b); per_class_rows.extend(pc); commands_log.append(cl)
        if "dedup_exact_yaml" in pinfo:
            dy = Path(pinfo["dedup_exact_yaml"])
            b, pc, cl = run_one(model_name, ckpt_path, dy, "test", "test_dedup_exact")
            baseline_rows.append(b); per_class_rows.extend(pc); commands_log.append(cl)

    with (OUT_DIR / "baseline_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(baseline_rows[0].keys()))
        w.writeheader()
        w.writerows(baseline_rows)

    with (OUT_DIR / "per_class_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(per_class_rows[0].keys()))
        w.writeheader()
        w.writerows(per_class_rows)

    (OUT_DIR / "baseline_commands_log.json").write_text(json.dumps(commands_log, indent=2), encoding="utf-8")
    print(f"\n[DONE] Saved baseline_metrics.csv ({len(baseline_rows)} runs) and per_class_metrics.csv ({len(per_class_rows)} rows).")


if __name__ == "__main__":
    main()
