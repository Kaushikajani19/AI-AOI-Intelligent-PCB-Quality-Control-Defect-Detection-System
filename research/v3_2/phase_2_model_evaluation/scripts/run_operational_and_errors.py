"""Phase 2 — Regime B: Operational inference evaluation (conf=0.25, iou=0.45, imgsz=640),
size-stratified recall, Component error analysis + visual examples, and missing-only
inventory verification experiments (Experiment A & Experiment B).

Uses the REAL frozen production InventoryChecker and DecisionEngine (read-only import!).
Does NOT modify any weights, configs, original datasets, or production DB.
"""

from __future__ import annotations

import csv
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO

# Add PCB_AOI to sys.path so we test the REAL frozen InventoryChecker / DecisionEngine
sys.path.insert(0, r"D:\PCB\PCB_AOI")
from src.inspection.inventory_checker import InventoryChecker
from src.inspection.decision_engine import DecisionEngine
from src.utils.constants import MODE_COMPONENT_ONLY

OUT_DIR = Path(r"D:\PCB\PCB_AOI\research\v3_2\phase_2_model_evaluation")
PRED_DIR = OUT_DIR / "predictions"
ERR_DIR = OUT_DIR / "error_examples"
CFG_DIR = OUT_DIR / "evaluation_configurations"
P1_DIR = Path(r"D:\PCB\PCB_AOI\research\v3_2\phase_1_dataset_audit")

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}

MODELS = [
    ("Component", r"D:\PCB\PCB_AOI\models\trained\Component\Component_best.pt",
     Path(r"D:\PCB\components_data_uncropped\test\images"),
     Path(r"D:\PCB\components_data_uncropped\test\labels")),
    ("DeepPCB", r"D:\PCB\PCB_AOI\models\trained\DeepPCB\DeepPCB.pt",
     Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\images\test"),
     Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\labels\test")),
    ("DsPCBSD+", r"D:\PCB\PCB_AOI\models\trained\DsPCBSD+\DsPCBSD+.pt",
     Path(r"D:\PCB\Dataset\archive (1)\DsPCBSD+\images\test"),
     Path(r"D:\PCB\Dataset\archive (1)\DsPCBSD+\labels\test")),
    ("HRIPCB", r"D:\PCB\PCB_AOI\models\trained\HRIPCB\HRIPCB.pt",
     Path(r"D:\PCB\Dataset\archive (1)\HRIPCB\images\test"),
     Path(r"D:\PCB\Dataset\archive (1)\HRIPCB\labels\test")),
    ("TDD-PCB", r"D:\PCB\PCB_AOI\models\trained\TDD-PCB\PDD-PCB-best.pt",
     Path(r"D:\PCB\Dataset\archive (1)\TDD-PCB\images\test"),
     Path(r"D:\PCB\Dataset\archive (1)\TDD-PCB\labels\test")),
]

# Verified defaults from configs/inference.yaml & detection_engine.py
OP_IMGSZ = 640
OP_CONF = 0.25
OP_NMS_IOU = 0.45
OP_MAX_DET = 300
MATCH_IOU = 0.50


def list_images(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def load_gt_xyxy(lbl_path: Path, iw: int, ih: int) -> tuple[list[dict], int]:
    """Load GT boxes clipped in-memory to [0, 1] (matching Ultralytics loader). Returns (boxes, oob_count)."""
    if not lbl_path.exists():
        return [], 0
    boxes = []
    oob = 0
    for ln in lbl_path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = ln.strip().split()
        if len(parts) != 5:
            continue
        cid = int(float(parts[0]))
        cx, cy, bw, bh = map(float, parts[1:5])
        x1, y1 = cx - bw / 2.0, cy - bh / 2.0
        x2, y2 = cx + bw / 2.0, cy + bh / 2.0
        if x1 < -1e-4 or y1 < -1e-4 or x2 > 1.0 + 1e-4 or y2 > 1.0 + 1e-4:
            oob += 1
        # Clip in memory only
        x1c, y1c = max(0.0, min(1.0, x1)), max(0.0, min(1.0, y1))
        x2c, y2c = max(0.0, min(1.0, x2)), max(0.0, min(1.0, y2))
        if x2c <= x1c or y2c <= y1c:
            continue
        # Scaled size at 640x640 letterbox
        r = min(OP_IMGSZ / iw, OP_IMGSZ / ih)
        w640 = (x2c - x1c) * iw * r
        h640 = (y2c - y1c) * ih * r
        area640 = w640 * h640
        if area640 < 256.0:
            scat = "tiny"
        elif area640 < 1024.0:
            scat = "small"
        elif area640 < 9216.0:
            scat = "medium"
        else:
            scat = "large"
        boxes.append({
            "cls": cid,
            "xyxy": (x1c * iw, y1c * ih, x2c * iw, y2c * ih),
            "area640": area640,
            "size_cat": scat,
            "matched": False,
        })
    return boxes, oob


def iou_xyxy(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    aa = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    ab = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    u = aa + ab - inter
    return inter / u if u > 0.0 else 0.0


def match_one_to_one(gt_boxes: list[dict], preds: list[dict], match_iou: float = MATCH_IOU):
    """Greedy confidence-sorted same-class one-to-one matching.
    Also records class-agnostic confusion (wrong-class overlap >= match_iou) for error analysis!
    """
    preds_sorted = sorted(preds, key=lambda d: d["conf"], reverse=True)
    tp = fp = 0
    misclass_pairs: list[tuple[int, int]] = []  # (gt_cls, pred_cls)
    fp_details: list[dict] = []
    for pr in preds_sorted:
        best_iou = 0.0
        best_gi = -1
        for gi, g in enumerate(gt_boxes):
            if g["matched"] or g["cls"] != pr["cls"]:
                continue
            ov = iou_xyxy(pr["xyxy"], g["xyxy"])
            if ov > best_iou:
                best_iou = ov
                best_gi = gi
        if best_gi >= 0 and best_iou >= match_iou:
            gt_boxes[best_gi]["matched"] = True
            pr["status"] = "TP"
            pr["match_iou"] = best_iou
            tp += 1
        else:
            pr["status"] = "FP"
            fp += 1
            # Check if this FP overlaps an unmatched GT of a DIFFERENT class
            best_wc_iou = 0.0
            best_wc_cls = None
            for g in gt_boxes:
                if g["cls"] == pr["cls"]:
                    continue
                ov = iou_xyxy(pr["xyxy"], g["xyxy"])
                if ov > best_wc_iou:
                    best_wc_iou = ov
                    best_wc_cls = g["cls"]
            if best_wc_cls is not None and best_wc_iou >= match_iou:
                pr["error_kind"] = "misclassified"
                pr["conf_gt_cls"] = best_wc_cls
                misclass_pairs.append((best_wc_cls, pr["cls"]))
            else:
                pr["error_kind"] = "background_or_loc"
            fp_details.append(pr)
    fn_boxes = [g for g in gt_boxes if not g["matched"]]
    return tp, fp, len(fn_boxes), fn_boxes, fp_details, misclass_pairs


def draw_error_panel(img_path: Path, gt_boxes: list[dict], preds: list[dict], names: dict[int, str], out_path: Path, title: str) -> None:
    """Save side-by-side Ground Truth (green) vs Operational Preds (TP=green, FP=red, FN=orange dashed-like) panel."""
    with Image.open(img_path) as im:
        rgb = im.convert("RGB")
        W, H = rgb.size
    # Resize for readable panel (max side 760)
    scale = min(760.0 / max(W, H), 1.5)
    nw, nh = max(200, int(W * scale)), max(200, int(H * scale))
    left = rgb.resize((nw, nh), Image.Resampling.BILINEAR)
    right = rgb.resize((nw, nh), Image.Resampling.BILINEAR)
    dl = ImageDraw.Draw(left)
    dr = ImageDraw.Draw(right)

    for g in gt_boxes:
        x1, y1, x2, y2 = [v * scale for v in g["xyxy"]]
        dl.rectangle([x1, y1, x2, y2], outline=(22, 163, 74), width=2)
        if not g["matched"]:
            # Mark FN on right panel in amber/orange
            dr.rectangle([x1, y1, x2, y2], outline=(245, 158, 11), width=2)

    for p in preds:
        x1, y1, x2, y2 = [v * scale for v in p["xyxy"]]
        if p.get("status") == "TP":
            col = (22, 163, 74)
        elif p.get("error_kind") == "misclassified":
            col = (168, 85, 247)  # purple = wrong class
        else:
            col = (220, 38, 38)   # red = FP
        dr.rectangle([x1, y1, x2, y2], outline=col, width=2)

    hdr = 34
    canvas = Image.new("RGB", (nw * 2 + 12, nh + hdr), (15, 23, 42))
    canvas.paste(left, (0, hdr))
    canvas.paste(right, (nw + 12, hdr))
    dc = ImageDraw.Draw(canvas)
    dc.text((8, 9), f"GT ({len(gt_boxes)} boxes) — {title}", fill=(255, 255, 255))
    dc.text((nw + 20, 9), f"Preds ({len(preds)}) | Green=TP  Orange=FN  Red=FP  Purple=Misclass", fill=(255, 255, 255))
    canvas.save(out_path)


def run_controlled_shortage_experiment(checker: InventoryChecker, engine: DecisionEngine, class_names: list[str]) -> dict:
    """Experiment B: Strictly controlled inventory shortage scenarios (NO YOLO claim, NO physical defect claim)."""
    scenarios = [
        # (name, expected_dict, observed_dict, true_shortage_total)
        ("B1_all_met_exact", {"resistor": 10, "capacitor": 8, "ic": 2}, {"resistor": 10, "capacitor": 8, "ic": 2}, 0),
        ("B2_above_minimum_ok", {"resistor": 10, "capacitor": 8}, {"resistor": 14, "capacitor": 11}, 0),
        ("B3_single_class_shortage", {"resistor": 10, "capacitor": 8, "led": 4}, {"resistor": 8, "capacitor": 8, "led": 4}, 2),
        ("B4_multi_class_shortage", {"resistor": 10, "capacitor": 8, "ic": 2}, {"resistor": 7, "capacitor": 6, "ic": 2}, 5),
        ("B5_complete_absence_one_cls", {"resistor": 5, "diode": 3}, {"resistor": 5}, 3),
        ("B6_zero_minimum_ignored", {"resistor": 5, "buzzer": 0}, {"resistor": 5, "buzzer": 2}, 0),
        ("B7_all_zero_incomplete", {"resistor": 0, "capacitor": 0}, {"resistor": 3}, 0),
        ("B8_compensated_totals_classwise", {"resistor": 10, "capacitor": 10}, {"resistor": 8, "capacitor": 12}, 2),
        ("B9_excluded_class_ignored", {"resistor": 5, "capacitor": 10}, {"resistor": 5, "capacitor": 2}, 0),  # cap excluded
    ]
    rows = []
    tp_rev = fp_rev = fn_rev = tn_rev = 0
    for sc_name, exp_d, obs_d, true_short in scenarios:
        exp_rows = []
        for cls in sorted(exp_d.keys()):
            incl = (sc_name != "B9_excluded_class_ignored" or cls != "capacitor")
            exp_rows.append({"class_name": cls, "expected_qty": exp_d[cls], "is_included": incl, "notes": ""})
        inv = checker.compare(exp_rows, obs_d, available_classes=class_names)
        comp_payload = {"success": True, "component_statistics": {"total_detected": sum(obs_d.values())}}
        dec = engine.evaluate_overall(MODE_COMPONENT_ONLY, comp_payload, None, inv, True)
        pred_short = inv["missing_total"]
        verdict = dec["overall_status"]
        has_true_short = true_short > 0
        flagged_review = (verdict == "REVIEW REQUIRED")
        if has_true_short and flagged_review:
            tp_rev += 1
        elif (not has_true_short) and flagged_review:
            fp_rev += 1
        elif has_true_short and (not flagged_review):
            fn_rev += 1
        else:
            tn_rev += 1
        rows.append({
            "scenario": sc_name,
            "true_shortage": true_short,
            "predicted_missing": pred_short,
            "exact_shortage_match": pred_short == true_short,
            "overall_verdict": verdict,
            "reason": dec["reason"],
        })
    prec = tp_rev / (tp_rev + fp_rev) if (tp_rev + fp_rev) else 1.0
    rec = tp_rev / (tp_rev + fn_rev) if (tp_rev + fn_rev) else 1.0
    return {
        "scenarios": rows,
        "shortage_detection_confusion": {"TP": tp_rev, "FP": fp_rev, "FN": fn_rev, "TN": tn_rev},
        "shortage_detection_precision": round(prec, 5),
        "shortage_detection_recall": round(rec, 5),
    }


def main() -> None:
    PRED_DIR.mkdir(parents=True, exist_ok=True)
    ERR_DIR.mkdir(parents=True, exist_ok=True)
    t_all = time.perf_counter()

    device = 0 if torch.cuda.is_available() else "cpu"
    op_rows: list[dict] = []
    size_rows: list[dict] = []
    count_err_rows: list[dict] = []
    comp_error_summary: dict[str, Any] = {}
    exp_a_summary: dict[str, Any] = {}

    checker = InventoryChecker()
    engine = DecisionEngine()

    for model_name, ckpt_path, img_dir, lbl_dir in MODELS:
        print(f"\n[OP] === {model_name} (conf={OP_CONF}, iou={OP_NMS_IOU}, imgsz={OP_IMGSZ}) ===", flush=True)
        t0 = time.perf_counter()
        model = YOLO(ckpt_path)
        names = {int(k): v for k, v in model.names.items()}
        nc = len(names)
        img_files = list_images(img_dir)

        tot_tp = tot_fp = tot_fn = tot_gt = tot_pred = 0
        abs_img_count_errs: list[int] = []
        gt_cls_total = Counter()
        pred_cls_total = Counter()
        cls_abs_err_sum = Counter()
        cls_signed_err_sum = Counter()
        size_stats = {cat: {"gt": 0, "tp": 0, "fn": 0} for cat in ("tiny", "small", "medium", "large")}
        per_cls_size = defaultdict(lambda: {cat: {"gt": 0, "tp": 0, "fn": 0} for cat in ("tiny", "small", "medium", "large")})
        per_cls_op = defaultdict(lambda: {"gt": 0, "tp": 0, "fp": 0, "fn": 0})
        misclass_counter = Counter()
        oob_imgs = 0
        dense_gt_gt300_imgs = 0
        dense_gt_cap_loss = 0
        raw_preds_jsonl: list[dict] = []
        img_error_records: list[dict] = []

        # Experiment A accumulators (Component only)
        exp_a_false_missing_total = 0
        exp_a_expected_total = 0
        exp_a_review_imgs = 0
        exp_a_eval_imgs = 0
        exp_a_false_missing_by_cls = Counter()

        # Run batched predict on GPU for speed
        batch_sz = 16
        for i0 in range(0, len(img_files), batch_sz):
            batch_paths = img_files[i0:i0 + batch_sz]
            results = model.predict(
                source=[str(p) for p in batch_paths],
                imgsz=OP_IMGSZ,
                conf=OP_CONF,
                iou=OP_NMS_IOU,
                max_det=OP_MAX_DET,
                device=device,
                half=False,
                agnostic_nms=False,
                verbose=False,
            )
            for p_img, res in zip(batch_paths, results):
                orig_h, orig_w = res.orig_shape
                lp = lbl_dir / f"{p_img.stem}.txt"
                gt_boxes, oob_cnt = load_gt_xyxy(lp, orig_w, orig_h)
                if oob_cnt > 0:
                    oob_imgs += 1
                if len(gt_boxes) > OP_MAX_DET:
                    dense_gt_gt300_imgs += 1
                    dense_gt_cap_loss += (len(gt_boxes) - OP_MAX_DET)

                preds: list[dict] = []
                if res.boxes is not None and len(res.boxes) > 0:
                    xyxy_np = res.boxes.xyxy.cpu().numpy()
                    cls_np = res.boxes.cls.cpu().numpy().astype(int)
                    conf_np = res.boxes.conf.cpu().numpy()
                    for b_xy, b_c, b_cf in zip(xyxy_np, cls_np, conf_np):
                        preds.append({
                            "cls": int(b_c),
                            "conf": float(b_cf),
                            "xyxy": tuple(float(v) for v in b_xy),
                        })

                tp, fp, fn, fn_boxes, fp_details, mc_pairs = match_one_to_one(gt_boxes, preds, MATCH_IOU)
                tot_tp += tp; tot_fp += fp; tot_fn += fn
                tot_gt += len(gt_boxes); tot_pred += len(preds)
                abs_img_count_errs.append(abs(len(preds) - len(gt_boxes)))

                # Class counts
                g_cnt = Counter(g["cls"] for g in gt_boxes)
                p_cnt = Counter(pr["cls"] for pr in preds)
                for cid in range(nc):
                    gv, pv = g_cnt[cid], p_cnt[cid]
                    gt_cls_total[cid] += gv
                    pred_cls_total[cid] += pv
                    cls_abs_err_sum[cid] += abs(pv - gv)
                    cls_signed_err_sum[cid] += (pv - gv)
                    if gv > 0 or pv > 0:
                        per_cls_op[cid]["gt"] += gv
                for g in gt_boxes:
                    sc = g["size_cat"]
                    size_stats[sc]["gt"] += 1
                    per_cls_size[g["cls"]][sc]["gt"] += 1
                    if g["matched"]:
                        size_stats[sc]["tp"] += 1
                        per_cls_size[g["cls"]][sc]["tp"] += 1
                    else:
                        size_stats[sc]["fn"] += 1
                        per_cls_size[g["cls"]][sc]["fn"] += 1
                        per_cls_op[g["cls"]]["fn"] += 1
                for pr in preds:
                    if pr.get("status") == "TP":
                        per_cls_op[pr["cls"]]["tp"] += 1
                    else:
                        per_cls_op[pr["cls"]]["fp"] += 1
                for gc, pc in mc_pairs:
                    misclass_counter[(names[gc], names[pc])] += 1

                if model_name == "Component":
                    # Save per-image summary for error analysis & Experiment A
                    raw_preds_jsonl.append({
                        "image": p_img.name,
                        "orig_wh": [int(orig_w), int(orig_h)],
                        "gt_count": len(gt_boxes),
                        "pred_count": len(preds),
                        "tp": tp, "fp": fp, "fn": fn,
                        "oob_gt_boxes": oob_cnt,
                        "misclassified": len(mc_pairs),
                    })
                    img_error_records.append({
                        "path": p_img,
                        "gt_boxes": gt_boxes,
                        "preds": preds,
                        "tp": tp, "fp": fp, "fn": fn,
                        "misclass": len(mc_pairs),
                        "tiny_fn": sum(1 for g in fn_boxes if g["size_cat"] == "tiny"),
                        "oob": oob_cnt,
                    })
                    # Experiment A: verified GT counts as expected inventory on that image
                    if len(gt_boxes) > 0:
                        exp_a_eval_imgs += 1
                        exp_rows = [
                            {"class_name": names[cid], "expected_qty": int(gv), "is_included": True, "notes": ""}
                            for cid, gv in g_cnt.items() if gv > 0
                        ]
                        det_map = {names[cid]: int(pv) for cid, pv in p_cnt.items() if pv > 0}
                        inv = checker.compare(exp_rows, det_map, available_classes=list(names.values()))
                        comp_payload = {"success": True, "component_statistics": {"total_detected": sum(det_map.values())}}
                        dec = engine.evaluate_overall(MODE_COMPONENT_ONLY, comp_payload, None, inv, True)
                        exp_a_false_missing_total += inv["missing_total"]
                        exp_a_expected_total += inv["expected_total"]
                        if dec["overall_status"] == "REVIEW REQUIRED":
                            exp_a_review_imgs += 1
                        for mr in inv["missing_classes"]:
                            exp_a_false_missing_by_cls[mr["class_name"]] += mr["missing_qty"]

        prec = tot_tp / (tot_tp + tot_fp) if (tot_tp + tot_fp) else 0.0
        rec = tot_tp / (tot_tp + tot_fn) if (tot_tp + tot_fn) else 0.0
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        mae = float(np.mean(abs_img_count_errs)) if abs_img_count_errs else 0.0
        elapsed = round(time.perf_counter() - t0, 2)

        op_rows.append({
            "model": model_name,
            "split": "test",
            "images": len(img_files),
            "imgsz": OP_IMGSZ,
            "conf": OP_CONF,
            "nms_iou": OP_NMS_IOU,
            "match_iou": MATCH_IOU,
            "max_det": OP_MAX_DET,
            "gt_total": tot_gt,
            "pred_total": tot_pred,
            "tp": tot_tp,
            "fp": tot_fp,
            "fn": tot_fn,
            "precision": round(prec, 5),
            "recall": round(rec, 5),
            "f1": round(f1, 5),
            "count_mae_per_img": round(mae, 4),
            "signed_count_bias_total": tot_pred - tot_gt,
            "oob_gt_images": oob_imgs,
            "gt_exceeds_max_det_images": dense_gt_gt300_imgs,
            "gt_capped_excess_objects": dense_gt_cap_loss,
            "elapsed_seconds": elapsed,
        })
        print(
            f"  -> TP={tot_tp} FP={tot_fp} FN={tot_fn} | P={prec:.5f} R={rec:.5f} F1={f1:.5f} "
            f"| MAE={mae:.3f}/img | bias={tot_pred-tot_gt:+d} ({elapsed:.1f}s)",
            flush=True,
        )

        # Size-stratified recall rows (overall + Component per-class)
        for cat in ("tiny", "small", "medium", "large"):
            st = size_stats[cat]
            rc = st["tp"] / st["gt"] if st["gt"] else ""
            size_rows.append({
                "model": model_name, "class_name": "__ALL__", "size_category": cat,
                "gt_count": st["gt"], "tp": st["tp"], "fn": st["fn"],
                "recall": round(rc, 5) if isinstance(rc, float) else "",
            })
        if model_name == "Component":
            for cid in range(nc):
                for cat in ("tiny", "small", "medium", "large"):
                    st = per_cls_size[cid][cat]
                    if st["gt"] == 0:
                        continue
                    size_rows.append({
                        "model": model_name, "class_name": names[cid], "size_category": cat,
                        "gt_count": st["gt"], "tp": st["tp"], "fn": st["fn"],
                        "recall": round(st["tp"] / st["gt"], 5),
                    })

        # Class-wise count error rows
        for cid in range(nc):
            gv = gt_cls_total[cid]
            pv = pred_cls_total[cid]
            op_c = per_cls_op[cid]
            cp = op_c["tp"] / (op_c["tp"] + op_c["fp"]) if (op_c["tp"] + op_c["fp"]) else ""
            cr = op_c["tp"] / (op_c["tp"] + op_c["fn"]) if (op_c["tp"] + op_c["fn"]) else ""
            count_err_rows.append({
                "model": model_name,
                "class_id": cid,
                "class_name": names[cid],
                "gt_total": gv,
                "pred_total": pv,
                "net_diff_pred_minus_gt": pv - gv,
                "sum_abs_img_err": cls_abs_err_sum[cid],
                "mae_per_img": round(cls_abs_err_sum[cid] / len(img_files), 4) if img_files else 0.0,
                "tp": op_c["tp"],
                "fp": op_c["fp"],
                "fn": op_c["fn"],
                "op_precision": round(cp, 5) if isinstance(cp, float) else "",
                "op_recall": round(cr, 5) if isinstance(cr, float) else "",
            })

        # Component deep error analysis & visual panels
        if model_name == "Component":
            (PRED_DIR / "component_test_operational_summary.jsonl").write_text(
                "\n".join(json.dumps(r) for r in raw_preds_jsonl), encoding="utf-8"
            )
            top_mc = [{"gt_class": a, "pred_class": b, "count": c} for (a, b), c in misclass_counter.most_common(20)]
            comp_error_summary = {
                "total_misclassified_pairs_iou50": int(sum(misclass_counter.values())),
                "top_misclassifications": top_mc,
                "oob_gt_images_test": oob_imgs,
                "gt_gt_max_det_300_images_test": dense_gt_gt300_imgs,
                "gt_capped_excess_objects_test": dense_gt_cap_loss,
            }
            exp_a_summary = {
                "evaluated_positive_gt_images": exp_a_eval_imgs,
                "expected_gt_objects_total": exp_a_expected_total,
                "false_missing_objects_total": exp_a_false_missing_total,
                "false_missing_rate_pct": round(100.0 * exp_a_false_missing_total / exp_a_expected_total, 2) if exp_a_expected_total else 0.0,
                "images_flagged_review_required": exp_a_review_imgs,
                "false_review_rate_pct": round(100.0 * exp_a_review_imgs / exp_a_eval_imgs, 2) if exp_a_eval_imgs else 0.0,
                "top_false_missing_classes": [{"class_name": k, "false_missing_qty": v} for k, v in exp_a_false_missing_by_cls.most_common(15)],
            }
            # Select 4 informative real error example panels (no invented boxes!)
            if img_error_records:
                # 1. Most tiny false negatives (hard small-object image, capped at reasonable GT <= 120 for visibility)
                small_cands = [r for r in img_error_records if 10 <= len(r["gt_boxes"]) <= 120]
                if small_cands:
                    worst_fn = max(small_cands, key=lambda r: r["tiny_fn"])
                    draw_error_panel(worst_fn["path"], worst_fn["gt_boxes"], worst_fn["preds"], names,
                                     ERR_DIR / "comp_01_small_object_fn.png", f"{worst_fn['path'].name} (tiny_FN={worst_fn['tiny_fn']})")
                # 2. Most misclassifications
                worst_mc = max(img_error_records, key=lambda r: r["misclass"])
                draw_error_panel(worst_mc["path"], worst_mc["gt_boxes"], worst_mc["preds"], names,
                                 ERR_DIR / "comp_02_misclassification.png", f"{worst_mc['path'].name} (misclass={worst_mc['misclass']})")
                # 3. Most false positives
                worst_fp = max(img_error_records, key=lambda r: r["fp"])
                draw_error_panel(worst_fp["path"], worst_fp["gt_boxes"], worst_fp["preds"], names,
                                 ERR_DIR / "comp_03_false_positives.png", f"{worst_fp['path'].name} (FP={worst_fp['fp']})")
                # 4. Out-of-bounds tile image (if any) or densest GT image
                oob_cands = [r for r in img_error_records if r["oob"] > 0 and len(r["gt_boxes"]) >= 10]
                if oob_cands:
                    ex_oob = max(oob_cands, key=lambda r: r["oob"])
                    draw_error_panel(ex_oob["path"], ex_oob["gt_boxes"], ex_oob["preds"], names,
                                     ERR_DIR / "comp_04_oob_tile_example.png", f"{ex_oob['path'].name} (OOB_boxes={ex_oob['oob']})")
                # 5. Good/balanced example (high TP ratio, >= 10 GT)
                good_cands = [r for r in img_error_records if len(r["gt_boxes"]) >= 10]
                if good_cands:
                    best = max(good_cands, key=lambda r: r["tp"] / max(len(r["gt_boxes"]), 1) - 0.1 * r["fp"] / max(len(r["gt_boxes"]), 1))
                    draw_error_panel(best["path"], best["gt_boxes"], best["preds"], names,
                                     ERR_DIR / "comp_05_strong_detection.png", f"{best['path'].name} (TP={best['tp']}/{len(best['gt_boxes'])})")

    # Save CSVs & JSON
    with (OUT_DIR / "operational_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(op_rows[0].keys()))
        w.writeheader(); w.writerows(op_rows)

    with (OUT_DIR / "size_stratified_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(size_rows[0].keys()))
        w.writeheader(); w.writerows(size_rows)

    with (OUT_DIR / "inventory_count_errors.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(count_err_rows[0].keys()))
        w.writeheader(); w.writerows(count_err_rows)

    # Experiment B (controlled shortage scenarios)
    comp_names = list(YOLO(MODELS[0][1]).names.values())
    exp_b_summary = run_controlled_shortage_experiment(checker, engine, comp_names)

    analysis_bundle = {
        "runtime_seconds": round(time.perf_counter() - t_all, 2),
        "operational_settings": {"imgsz": OP_IMGSZ, "conf": OP_CONF, "nms_iou": OP_NMS_IOU, "match_iou": MATCH_IOU, "max_det": OP_MAX_DET},
        "component_error_summary": comp_error_summary,
        "missing_verification_experiment_a_detection_induced": exp_a_summary,
        "missing_verification_experiment_b_controlled_shortage": exp_b_summary,
    }
    (OUT_DIR / "error_and_missing_analysis.json").write_text(json.dumps(analysis_bundle, indent=2), encoding="utf-8")
    print(f"\n[DONE] Operational + size + error + missing-only experiments finished in {analysis_bundle['runtime_seconds']}s")
    print("Exp A (Component test, GT as expected):", exp_a_summary["false_missing_objects_total"], "/", exp_a_summary["expected_gt_objects_total"], f"({exp_a_summary['false_missing_rate_pct']}%) | False Review Rate: {exp_a_summary['false_review_rate_pct']}%")
    print("Exp B (Controlled shortages):", exp_b_summary["shortage_detection_confusion"])


if __name__ == "__main__":
    main()
