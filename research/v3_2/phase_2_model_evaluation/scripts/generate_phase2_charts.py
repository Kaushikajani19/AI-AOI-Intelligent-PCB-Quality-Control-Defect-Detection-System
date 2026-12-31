"""Generate publication-quality Phase 2 evaluation charts from saved CSV/JSON outputs."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT_DIR = Path(r"D:\PCB\PCB_AOI\research\v3_2\phase_2_model_evaluation")
CHART_DIR = OUT_DIR / "charts"

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "#F8FAFC",
    "axes.edgecolor": "#CBD5E1",
    "axes.grid": True,
    "grid.color": "#E2E8F0",
    "grid.linewidth": 0.7,
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "savefig.dpi": 220,
    "savefig.bbox": "tight",
})

DS_ORDER = ["Component", "DeepPCB", "DsPCBSD+", "HRIPCB", "TDD-PCB"]


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def plot_baseline_val_vs_test(base_rows: list[dict[str, str]]) -> None:
    lookup = {(r["model"], r["eval_label"]): r for r in base_rows}
    fig, axes = plt.subplots(1, 2, figsize=(14.8, 5.6), sharey=True)
    x = np.arange(len(DS_ORDER))
    w = 0.25

    for ax, metric, title in [
        (axes[0], "map50", "mAP@50 (Low-Conf Regime A, conf=0.001, NMS IoU=0.7)"),
        (axes[1], "map50_95", "mAP@50-95 (Low-Conf Regime A, conf=0.001, NMS IoU=0.7)"),
    ]:
        val_v = [float(lookup[(d, "val_original")][metric]) for d in DS_ORDER]
        tst_v = [float(lookup[(d, "test_original")][metric]) for d in DS_ORDER]
        flt_v = []
        flt_lbls = []
        for d in DS_ORDER:
            for cand in ("test_no_parent_overlap", "test_no_template_overlap", "test_no_mae5_neardup", "test_dedup_exact"):
                if (d, cand) in lookup:
                    flt_v.append(float(lookup[(d, cand)][metric]))
                    flt_lbls.append(cand.replace("test_", ""))
                    break
            else:
                flt_v.append(np.nan)
                flt_lbls.append("")

        b1 = ax.bar(x - w, val_v, w, color="#2563EB", label="Val (original)")
        b2 = ax.bar(x, tst_v, w, color="#0D9488", label="Test (original — see caveats)")
        b3_vals = [0 if np.isnan(v) else v for v in flt_v]
        b3 = ax.bar(x + w, b3_vals, w, color="#F59E0B", label="Exposure-filtered test subset")
        for bar, v in zip(b1, val_v):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 0.015, f"{v:.3f}", ha="center", va="bottom", fontsize=7.0, rotation=90)
        for bar, v in zip(b2, tst_v):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 0.015, f"{v:.3f}", ha="center", va="bottom", fontsize=7.0, rotation=90)
        for bar, v in zip(b3, flt_v):
            if np.isnan(v):
                bar.set_alpha(0.0)
                ax.text(bar.get_x() + bar.get_width() / 2, 0.03, "N/A", ha="center", va="bottom", fontsize=6.8, color="#64748B", rotation=90)
            else:
                ax.text(bar.get_x() + bar.get_width() / 2, v + 0.015, f"{v:.3f}", ha="center", va="bottom", fontsize=7.0, rotation=90)

        ax.set_xticks(x)
        ax.set_xticklabels(DS_ORDER, fontweight="bold")
        ax.set_title(title, pad=10)
        ax.set_ylim(0, 1.32)
        ax.legend(frameon=True, facecolor="white", fontsize=7.9, loc="upper center", ncol=3)
    axes[0].set_ylabel("AP Score (0–1)")
    fig.suptitle("Frozen YOLO11m Checkpoints — Validation vs. Test vs. Exposure-Filtered Subset\nSeparate datasets & taxonomies (no cross-dataset average computed)", fontsize=12.5, fontweight="bold", y=1.03)
    fig.savefig(CHART_DIR / "baseline_val_vs_test_map.png")
    plt.close(fig)


def plot_operational_vs_baseline(base_rows: list[dict[str, str]], op_rows: list[dict[str, str]]) -> None:
    b_map = {r["model"]: r for r in base_rows if r["eval_label"] == "test_original"}
    o_map = {r["model"]: r for r in op_rows}

    fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.4))
    x = np.arange(len(DS_ORDER))
    w = 0.25

    ax = axes[0]
    p_v = [float(o_map[d]["precision"]) for d in DS_ORDER]
    r_v = [float(o_map[d]["recall"]) for d in DS_ORDER]
    f_v = [float(o_map[d]["f1"]) for d in DS_ORDER]
    for idx, (vals, lbl, col) in enumerate([(p_v, "Precision (op)", "#1D4ED8"), (r_v, "Recall (op)", "#0D9488"), (f_v, "F1 (op)", "#7C3AED")]):
        bars = ax.bar(x + (idx - 1) * w, vals, w, color=col, label=lbl)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.015, f"{v:.3f}", ha="center", va="bottom", fontsize=7.0, rotation=90)
    ax.set_xticks(x); ax.set_xticklabels(DS_ORDER, fontweight="bold")
    ax.set_ylim(0, 1.16); ax.set_ylabel("Score (0–1)")
    ax.set_title("Operational Test Operating Point (conf=0.25, NMS=0.45, Match IoU=0.50)")
    ax.legend(frameon=True, facecolor="white", fontsize=8.2)

    ax2 = axes[1]
    mae_v = [float(o_map[d]["count_mae_per_img"]) for d in DS_ORDER]
    bars2 = ax2.bar(x, mae_v, width=0.55, color="#DC2626", alpha=0.88)
    for b, v in zip(bars2, mae_v):
        ax2.text(b.get_x() + b.get_width() / 2, v + max(mae_v) * 0.025, f"{v:.2f}", ha="center", va="bottom", fontsize=8.6, fontweight="bold")
    ax2.set_xticks(x); ax2.set_xticklabels(DS_ORDER, fontweight="bold")
    ax2.set_ylim(0, max(mae_v) * 1.22)
    ax2.set_ylabel("Mean Absolute Count Error (objects / image)")
    ax2.set_title("Per-Image Total Detection Count MAE (Operational Defaults)")

    fig.suptitle("Phase 2 — Operational Application Inference Diagnostics (Original Test Splits)", fontsize=12.5, fontweight="bold", y=1.03)
    fig.savefig(CHART_DIR / "operational_metrics_and_count_mae.png")
    plt.close(fig)


def plot_size_stratified_recall(size_rows: list[dict[str, str]]) -> None:
    cats = ["tiny", "small", "medium", "large"]
    cat_labels = ["Tiny\n(<16² px²)", "Small\n(16²–<32² px²)", "Medium\n(32²–<96² px²)", "Large\n(≥96² px²)"]
    colors = ["#DC2626", "#F97316", "#2563EB", "#16A34A"]
    lookup = {(r["model"], r["size_category"]): r for r in size_rows if r["class_name"] == "__ALL__"}

    fig, ax = plt.subplots(figsize=(14.0, 5.8))
    x = np.arange(len(DS_ORDER))
    w = 0.19
    for idx, (cat, lbl, col) in enumerate(zip(cats, cat_labels, colors)):
        vals = []
        gts = []
        for d in DS_ORDER:
            r = lookup.get((d, cat))
            if r and r["recall"] != "":
                vals.append(float(r["recall"]))
                gts.append(int(r["gt_count"]))
            else:
                vals.append(np.nan)
                gts.append(0)
        bars = ax.bar(x + (idx - 1.5) * w, [0 if np.isnan(v) else v for v in vals], w, color=col, label=lbl)
        for b, v, g in zip(bars, vals, gts):
            if np.isnan(v):
                b.set_alpha(0.0)
                ax.text(b.get_x() + b.get_width() / 2, 0.02, "n=0", ha="center", va="bottom", fontsize=6.5, color="#64748B", rotation=90)
            else:
                ax.text(b.get_x() + b.get_width() / 2, v + 0.015, f"{v:.2f} (n={g})", ha="center", va="bottom", fontsize=6.7, rotation=90)
    ax.set_xticks(x); ax.set_xticklabels(DS_ORDER, fontweight="bold")
    ax.set_ylim(0, 1.24); ax.set_ylabel("Operational Recall (conf=0.25, IoU=0.50)")
    ax.set_title("Operational Recall Stratified by Object Size at 640×640 Letterbox Input (Test Splits)", pad=46)
    ax.legend(ncol=4, loc="lower center", bbox_to_anchor=(0.5, 1.01), frameon=True, facecolor="white", fontsize=8.4)
    fig.savefig(CHART_DIR / "size_stratified_recall.png")
    plt.close(fig)


def plot_component_per_class_ap(pc_rows: list[dict[str, str]]) -> None:
    comp = [r for r in pc_rows if r["model"] == "Component" and r["eval_label"] == "test_original"]
    comp.sort(key=lambda r: (float(r["ap50"]) if r["ap50"] != "" else -1.0))

    names = []
    ap50 = []
    ap95 = []
    for r in comp:
        gt = int(r["gt_instances"])
        flag = " [N/E: n=0]" if gt == 0 else (f" [n={gt}]")
        names.append(f"{r['class_name']}{flag}")
        ap50.append(float(r["ap50"]) if r["ap50"] != "" else 0.0)
        ap95.append(float(r["ap50_95"]) if r["ap50_95"] != "" else 0.0)

    y = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(12.2, 8.2))
    h = 0.38
    ax.barh(y + h / 2, ap50, height=h, color="#16A34A", label="AP@50")
    ax.barh(y - h / 2, ap95, height=h, color="#F59E0B", label="AP@50-95")
    for i, (r, a5, a9) in enumerate(zip(comp, ap50, ap95)):
        if r["ap50"] == "":
            ax.text(0.01, i, "NOT EVALUABLE (0 GT in test)", va="center", fontsize=7.6, color="#B91C1C", fontweight="bold")
        else:
            ax.text(a5 + 0.012, i + h / 2, f"{a5:.3f}", va="center", fontsize=7.3)
            ax.text(a9 + 0.012, i - h / 2, f"{a9:.3f}", va="center", fontsize=7.3)
    ax.set_yticks(y); ax.set_yticklabels(names, fontsize=8.8)
    ax.set_xlim(0, 1.15); ax.set_xlabel("Average Precision (Low-Conf Regime A, conf=0.001, NMS=0.7)")
    ax.set_title("Component_best.pt — Per-Class Test-Split AP@50 & AP@50-95 (Historical Split Diagnostic)")
    ax.legend(loc="lower right", frameon=True, facecolor="white")
    fig.savefig(CHART_DIR / "component_per_class_test_ap.png")
    plt.close(fig)


def plot_component_false_missing(analysis_json: dict) -> None:
    top_fm = analysis_json["missing_verification_experiment_a_detection_induced"]["top_false_missing_classes"]
    if not top_fm:
        return
    top_fm = list(reversed(top_fm))
    names = [r["class_name"] for r in top_fm]
    vals = [r["false_missing_qty"] for r in top_fm]
    fig, ax = plt.subplots(figsize=(11.0, 6.0))
    bars = ax.barh(names, vals, color="#DC2626", alpha=0.86)
    for b, v in zip(bars, vals):
        ax.text(v + max(vals) * 0.015, b.get_y() + b.get_height() / 2, f"{v:,}", va="center", fontsize=8.2, fontweight="bold")
    ax.set_xlim(0, max(vals) * 1.15)
    ax.set_xlabel("Cumulative False 'Suspected Missing' Component Quantity (GT Used as Expected Inventory)")
    ea = analysis_json["missing_verification_experiment_a_detection_induced"]
    ax.set_title(
        f"Experiment A: Detection-Induced False Missing Quantities (Component Test Split, conf=0.25)\n"
        f"Total False Missing: {ea['false_missing_objects_total']:,} / {ea['expected_gt_objects_total']:,} ({ea['false_missing_rate_pct']}%) | "
        f"False Review Rate: {ea['false_review_rate_pct']}% ({ea['images_flagged_review_required']}/{ea['evaluated_positive_gt_images']} imgs)"
    )
    fig.savefig(CHART_DIR / "component_false_missing_experiment_a.png")
    plt.close(fig)


def main() -> None:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    base_rows = load_csv(OUT_DIR / "baseline_metrics.csv")
    op_rows = load_csv(OUT_DIR / "operational_metrics.csv")
    size_rows = load_csv(OUT_DIR / "size_stratified_metrics.csv")
    pc_rows = load_csv(OUT_DIR / "per_class_metrics.csv")
    analysis_json = json.loads((OUT_DIR / "error_and_missing_analysis.json").read_text(encoding="utf-8"))

    plot_baseline_val_vs_test(base_rows)
    plot_operational_vs_baseline(base_rows, op_rows)
    plot_size_stratified_recall(size_rows)
    plot_component_per_class_ap(pc_rows)
    plot_component_false_missing(analysis_json)

    print("Generated Phase 2 charts:")
    for p in sorted(CHART_DIR.glob("*.png")):
        print(f"  {p.name} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
