"""Generate high-resolution scientific audit charts from Phase 1 CSV/JSON/NPZ outputs.

Does NOT invent values, does NOT average mAP across disparate datasets, and explicitly
labels validation metrics as validation-split results (not independent test metrics).
Saves all PNGs strictly under D:\\PCB\\PCB_AOI\\research\\v3_2\\phase_1_dataset_audit\\charts\\.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT_DIR = Path(r"D:\PCB\PCB_AOI\research\v3_2\phase_1_dataset_audit")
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
    "axes.labelsize": 9.5,
    "savefig.dpi": 220,
    "savefig.bbox": "tight",
})

DS_ORDER = ["Component", "DeepPCB", "DsPCBSD+", "HRIPCB", "TDD-PCB"]
SPLIT_COLORS = {"train": "#2563EB", "val": "#0D9488", "test": "#F59E0B"}
CAT_COLORS = {
    "tiny": "#DC2626",
    "small": "#F97316",
    "medium": "#2563EB",
    "large": "#16A34A",
}


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def plot_split_distribution(summary_rows: list[dict[str, str]]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.6))
    x = np.arange(len(DS_ORDER))
    w = 0.25

    lookup = {(r["dataset"], r["split"]): r for r in summary_rows}

    # Panel 1: Actual Images per Split (with reported count markers if different)
    ax = axes[0]
    for idx, sp in enumerate(("train", "val", "test")):
        vals = [int(lookup[(d, sp)]["images_count"]) for d in DS_ORDER]
        rep_vals = [int(lookup[(d, sp)]["reported_images_count"]) if lookup[(d, sp)]["reported_images_count"] else 0 for d in DS_ORDER]
        bars = ax.bar(x + (idx - 1) * w, vals, width=w, color=SPLIT_COLORS[sp], label=sp.capitalize(), edgecolor="white", linewidth=0.5)
        reported_legend_done = False
        for b, v, rv in zip(bars, vals, rep_vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 80, f"{v:,}", ha="center", va="bottom", fontsize=7.0, rotation=90)
            if rv and rv != v:
                lbl = "Reported ≠ Actual" if (idx == 0 and not reported_legend_done) else ""
                ax.scatter(b.get_x() + b.get_width() / 2, rv, marker="D", s=26, color="#DC2626", zorder=5, label=lbl)
                if lbl:
                    reported_legend_done = True
    ax.set_xticks(x)
    ax.set_xticklabels(DS_ORDER, fontweight="bold")
    ax.set_ylabel("Number of Images")
    ax.set_title("Image Counts per Split (Actual vs. Reported)")
    ymax = max(int(r["images_count"]) for r in summary_rows)
    ax.set_ylim(0, ymax * 1.24)
    ax.legend(frameon=True, facecolor="white")

    # Panel 2: Annotated Object Instances per Split
    ax = axes[1]
    for idx, sp in enumerate(("train", "val", "test")):
        vals = [int(lookup[(d, sp)]["annotated_objects"]) for d in DS_ORDER]
        bars = ax.bar(x + (idx - 1) * w, vals, width=w, color=SPLIT_COLORS[sp], label=sp.capitalize(), edgecolor="white", linewidth=0.5)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 300, f"{v:,}", ha="center", va="bottom", fontsize=7.0, rotation=90)
    ax.set_xticks(x)
    ax.set_xticklabels(DS_ORDER, fontweight="bold")
    ax.set_ylabel("Number of Annotated Object Instances")
    ax.set_title("Annotated Object Counts per Split")
    ymax2 = max(int(r["annotated_objects"]) for r in summary_rows)
    ax.set_ylim(0, ymax2 * 1.24)
    ax.legend(frameon=True, facecolor="white")

    fig.suptitle("Active PCB AOI Datasets — Split Distribution Overview (Phase 1 Audit)", fontsize=13, fontweight="bold", y=1.02)
    fig.savefig(CHART_DIR / "split_distribution.png")
    plt.close(fig)


def plot_component_class_imbalance(class_rows: list[dict[str, str]]) -> None:
    comp = [r for r in class_rows if r["dataset"] == "Component"]
    comp.sort(key=lambda r: int(r["total_objects"]), reverse=False)  # largest at top

    names = [r["class_name"] for r in comp]
    tr = np.array([int(r["train_objects"]) for r in comp])
    va = np.array([int(r["val_objects"]) for r in comp])
    te = np.array([int(r["test_objects"]) for r in comp])
    tot = tr + va + te
    y = np.arange(len(names))

    fig, axes = plt.subplots(1, 2, figsize=(15.5, 8.2), gridspec_kw={"width_ratios": [1.55, 1.0]})

    # Left: stacked linear bar of object counts
    ax = axes[0]
    ax.barh(y, tr, color=SPLIT_COLORS["train"], label="Train", height=0.68)
    ax.barh(y, va, left=tr, color=SPLIT_COLORS["val"], label="Val", height=0.68)
    ax.barh(y, te, left=tr + va, color=SPLIT_COLORS["test"], label="Test", height=0.68)
    max_tot = int(tot.max()) if len(tot) else 1
    for i, (t_v, te_v) in enumerate(zip(tot, te)):
        flag = "  [!LOW TEST]" if te_v < 20 else ""
        color = "#B91C1C" if te_v < 20 else "#0F172A"
        ax.text(t_v + max_tot * 0.012, i, f"{t_v:,} (test={te_v}){flag}", va="center", fontsize=7.6, color=color, fontweight="bold" if te_v < 20 else "normal")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=9)
    ax.set_xlabel("Annotated Object Instances")
    ax.set_title("Object Instances per Class (Stacked: Train / Val / Test)")
    ax.set_xlim(0, max_tot * 1.32)
    ax.legend(loc="lower right", frameon=True, facecolor="white")

    # Right: log-scale total object count vs unique images containing class
    ax2 = axes[1]
    imgs = np.array([int(r["total_images"]) for r in comp])
    h = 0.36
    ax2.barh(y + h / 2, np.maximum(tot, 0.5), height=h, color="#1D4ED8", label="Object instances (log)")
    ax2.barh(y - h / 2, np.maximum(imgs, 0.5), height=h, color="#0F766E", label="Images containing class (log)")
    ax2.set_xscale("log")
    ax2.set_yticks(y)
    ax2.set_yticklabels(names, fontsize=9)
    ax2.set_xlabel("Count (Log10 Scale)")
    ax2.set_title("Instances vs. Positive Images per Class")
    ax2.legend(loc="lower right", frameon=True, facecolor="white")
    for i, (tv, iv) in enumerate(zip(tot, imgs)):
        ax2.text(max(tv, iv) * 1.12, i, f"{tv}/{iv}", va="center", fontsize=7.0, color="#334155")

    nz = [v for v in tot if v > 0]
    ratio = (max(nz) / min(nz)) if len(nz) >= 2 else 1.0
    fig.suptitle(
        f"Component Dataset (22 Classes) — Severe Class Imbalance (Max/Min Ratio = {ratio:,.1f}:1)\n"
        "Red labels mark classes with < 20 test-split object instances",
        fontsize=12.5, fontweight="bold", y=1.02,
    )
    fig.savefig(CHART_DIR / "component_class_imbalance.png")
    plt.close(fig)


def plot_defect_class_distributions(class_rows: list[dict[str, str]], audit_meta: dict) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(14.5, 9.2))
    defect_ds = ["DeepPCB", "DsPCBSD+", "HRIPCB", "TDD-PCB"]
    for ax, ds_name in zip(axes.flat, defect_ds):
        rows = [r for r in class_rows if r["dataset"] == ds_name]
        rows.sort(key=lambda r: int(r["total_objects"]))
        names = [r["class_name"] for r in rows]
        tr = np.array([int(r["train_objects"]) for r in rows])
        va = np.array([int(r["val_objects"]) for r in rows])
        te = np.array([int(r["test_objects"]) for r in rows])
        tot = tr + va + te
        y = np.arange(len(names))

        ax.barh(y, tr, color=SPLIT_COLORS["train"], label="Train", height=0.66)
        ax.barh(y, va, left=tr, color=SPLIT_COLORS["val"], label="Val", height=0.66)
        ax.barh(y, te, left=tr + va, color=SPLIT_COLORS["test"], label="Test", height=0.66)
        mt = int(tot.max()) if len(tot) else 1
        for i, (tv, tev) in enumerate(zip(tot, te)):
            ax.text(tv + mt * 0.015, i, f"{tv:,} (test={tev:,})", va="center", fontsize=8.0)
        ax.set_yticks(y)
        ax.set_yticklabels(names, fontsize=9)
        ax.set_xlim(0, mt * 1.44)
        ratio = audit_meta["image_stats_summary"][ds_name]["imbalance_ratio_all"]
        ax.set_title(f"{ds_name} ({len(rows)} classes) — Max/Min Ratio: {ratio:.2f}:1")
        ax.set_xlabel("Annotated Object Instances")
        ax.legend(loc="lower right", frameon=True, facecolor="white", fontsize=8)

    fig.suptitle("Bare-Board Defect Datasets — Class Distributions (Object Instances per Split)", fontsize=13, fontweight="bold", y=1.01)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "defect_class_distributions.png")
    plt.close(fig)


def plot_image_resolutions(npz_data: dict, audit_meta: dict) -> None:
    fig, axes = plt.subplots(1, 5, figsize=(17.5, 4.4))
    for ax, ds_name in zip(axes, DS_ORDER):
        w = npz_data[f"{ds_name}__widths"]
        h = npz_data[f"{ds_name}__heights"]
        # Subsample only for scatter overplotting clarity; report exact stats in title
        if len(w) > 3000:
            rng = np.random.default_rng(42)
            idx = rng.choice(len(w), size=3000, replace=False)
            wp, hp = w[idx], h[idx]
        else:
            wp, hp = w, h
        ax.scatter(wp, hp, s=12, alpha=0.45, color="#2563EB", edgecolors="none")
        st = audit_meta["image_stats_summary"][ds_name]
        uniq = st["unique_resolutions"]
        ax.set_title(f"{ds_name}\n({uniq} unique W×H)")
        ax.set_xlabel("Width (px)")
        if ds_name == DS_ORDER[0]:
            ax.set_ylabel("Height (px)")
        med_w = st["width"]["median"]
        med_h = st["height"]["median"]
        min_w, max_w = st["width"]["min"], st["width"]["max"]
        min_h, max_h = st["height"]["min"], st["height"]["max"]
        txt = f"Med: {int(med_w)}×{int(med_h)}\nW: {int(min_w)}–{int(max_w)}\nH: {int(min_h)}–{int(max_h)}"
        ax.text(0.04, 0.96, txt, transform=ax.transAxes, va="top", fontsize=7.6,
                bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.88, edgecolor="#CBD5E1"))
        # Add clean margin when all images share exact single resolution
        if min_w == max_w:
            ax.set_xlim(min_w * 0.85, max_w * 1.15)
        if min_h == max_h:
            ax.set_ylim(min_h * 0.85, max_h * 1.15)

    fig.suptitle("Native Image Resolution Distributions Across Active Datasets", fontsize=13, fontweight="bold", y=1.04)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "image_resolutions.png")
    plt.close(fig)


def plot_object_sizes(size_rows: list[dict[str, str]], npz_data: dict) -> None:
    all_rows = {r["dataset"]: r for r in size_rows if r["class_name"] == "__ALL__"}

    fig, axes = plt.subplots(2, 1, figsize=(14.5, 10.2), gridspec_kw={"height_ratios": [1.05, 1.35], "hspace": 0.48})

    # Top: stacked % bars of COCO-adapted 640px size categories
    ax = axes[0]
    x = np.arange(len(DS_ORDER))
    tiny_pct, small_pct, med_pct, large_pct = [], [], [], []
    for d in DS_ORDER:
        r = all_rows[d]
        nb = max(int(r["box_count"]), 1)
        tiny_pct.append(100.0 * int(r["tiny_lt_16sq_count"]) / nb)
        small_pct.append(100.0 * int(r["small_16_32sq_count"]) / nb)
        med_pct.append(float(r["medium_32_96sq_pct"]))
        large_pct.append(float(r["large_ge_96sq_pct"]))
    tiny_a = np.array(tiny_pct)
    small_a = np.array(small_pct)
    med_a = np.array(med_pct)
    large_a = np.array(large_pct)

    ax.bar(x, tiny_a, color=CAT_COLORS["tiny"], label="Tiny (<16² px² = <256 px²)", width=0.58)
    ax.bar(x, small_a, bottom=tiny_a, color=CAT_COLORS["small"], label="Small (16²–<32² px²)", width=0.58)
    ax.bar(x, med_a, bottom=tiny_a + small_a, color=CAT_COLORS["medium"], label="Medium (32²–<96² px²)", width=0.58)
    ax.bar(x, large_a, bottom=tiny_a + small_a + med_a, color=CAT_COLORS["large"], label="Large (≥96² px²)", width=0.58)

    for i in range(len(DS_ORDER)):
        cs = tiny_a[i] + small_a[i]
        ax.text(i, 102.0, f"COCO-Small (<32²): {cs:.1f}%", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color="#9A3412")
        if tiny_a[i] >= 8:
            ax.text(i, tiny_a[i] / 2, f"{tiny_a[i]:.1f}%", ha="center", va="center", color="white", fontsize=8, fontweight="bold")
        if small_a[i] >= 8:
            ax.text(i, tiny_a[i] + small_a[i] / 2, f"{small_a[i]:.1f}%", ha="center", va="center", color="white", fontsize=8, fontweight="bold")
        if med_a[i] >= 8:
            ax.text(i, tiny_a[i] + small_a[i] + med_a[i] / 2, f"{med_a[i]:.1f}%", ha="center", va="center", color="white", fontsize=8, fontweight="bold")
        if large_a[i] >= 8:
            ax.text(i, tiny_a[i] + small_a[i] + med_a[i] + large_a[i] / 2, f"{large_a[i]:.1f}%", ha="center", va="center", color="white", fontsize=8, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels([f"{d}\n(n={int(all_rows[d]['box_count']):,})" for d in DS_ORDER], fontweight="bold")
    ax.set_ylabel("Share of Bounding Boxes (%)")
    ax.set_ylim(0, 114)
    ax.set_title("Bounding-Box Size Categories After Letterbox Resizing to 640×640 Input", pad=30)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=4, frameon=True, facecolor="white", fontsize=8.2)

    # Bottom: histograms of sqrt(area_640) across datasets (small multiples)
    gs = axes[1].get_subplotspec().subgridspec(1, 5, wspace=0.22)
    axes[1].set_visible(False)
    for j, d in enumerate(DS_ORDER):
        sub = fig.add_subplot(gs[0, j])
        a640 = npz_data[f"{d}__area640"]
        s640 = np.sqrt(np.maximum(a640, 0.0))
        sub.hist(np.clip(s640, 0, 220), bins=35, color="#3B82F6", edgecolor="white", linewidth=0.35, alpha=0.88)
        sub.axvline(16, color=CAT_COLORS["tiny"], linestyle="--", linewidth=1.1, label="16px")
        sub.axvline(32, color=CAT_COLORS["small"], linestyle="--", linewidth=1.1, label="32px")
        sub.axvline(96, color=CAT_COLORS["large"], linestyle="--", linewidth=1.1, label="96px")
        sub.set_title(f"{d}\nmed={np.median(s640):.1f} px", fontsize=9.8)
        sub.set_xlabel("√area₆₄₀ (px)")
        if j == 0:
            sub.set_ylabel("Object Count")
            sub.legend(fontsize=7.3, frameon=True, facecolor="white")

    fig.suptitle("Object Size Distributions at Model Input Resolution (imgsz = 640, Letterbox)", fontsize=13, fontweight="bold", y=1.01)
    fig.savefig(CHART_DIR / "object_size_distributions.png")
    plt.close(fig)


def plot_component_class_object_sizes(size_rows: list[dict[str, str]], npz_data: dict) -> None:
    comp_rows = [r for r in size_rows if r["dataset"] == "Component" and r["class_name"] != "__ALL__"]
    a640 = npz_data["Component__area640"]
    cids = npz_data["Component__cls_ids"]
    s640 = np.sqrt(np.maximum(a640, 0.0))

    items = []
    for r in comp_rows:
        cid = int(r["class_id"])
        vals = s640[cids == cid]
        items.append((r["class_name"], vals, float(np.median(vals)) if len(vals) else 0.0, float(r["coco_small_lt_32sq_pct"])))
    items.sort(key=lambda t: t[2])  # smallest median at bottom

    fig, ax = plt.subplots(figsize=(13.0, 8.2))
    data_list = [it[1] for it in items]
    labels = [f"{it[0]}  (n={len(it[1]):,}, <32²={it[3]:.0f}%)" for it in items]

    bp = ax.boxplot(data_list, orientation="horizontal", patch_artist=True, showfliers=False,
                    medianprops=dict(color="#0F172A", linewidth=1.6),
                    whiskerprops=dict(color="#64748B"), capprops=dict(color="#64748B"))
    for patch, it in zip(bp["boxes"], items):
        if it[2] < 16:
            patch.set_facecolor("#FCA5A5")
        elif it[2] < 32:
            patch.set_facecolor("#FDBA74")
        elif it[2] < 96:
            patch.set_facecolor("#93C5FD")
        else:
            patch.set_facecolor("#86EFAC")
        patch.set_edgecolor("#334155")
        patch.set_linewidth(0.8)

    ax.axvline(16, color=CAT_COLORS["tiny"], linestyle="--", linewidth=1.3, label="16 px (Tiny threshold)")
    ax.axvline(32, color=CAT_COLORS["small"], linestyle="--", linewidth=1.3, label="32 px (COCO-Small threshold)")
    ax.axvline(96, color=CAT_COLORS["large"], linestyle="--", linewidth=1.3, label="96 px (Large threshold)")
    ax.set_yticklabels(labels, fontsize=8.4)
    ax.set_xlabel("Effective Box Side Length √area₆₄₀ (pixels at 640×640 letterbox; outliers hidden)")
    ax.set_title("Component Dataset (22 Classes) — Per-Class Object Size Distribution at imgsz=640\nBox color reflects median size category (red=tiny, orange=small, blue=medium, green=large)")
    ax.legend(loc="lower right", frameon=True, facecolor="white")
    fig.savefig(CHART_DIR / "component_class_object_sizes.png")
    plt.close(fig)


def plot_objects_per_image(npz_data: dict, audit_meta: dict) -> None:
    fig, axes = plt.subplots(1, 5, figsize=(17.5, 4.3))
    for ax, ds_name in zip(axes, DS_ORDER):
        arr = npz_data[f"{ds_name}__objs_per_img"]
        p99 = float(np.percentile(arr, 99)) if len(arr) else 1
        clip_hi = max(int(np.ceil(p99)), 5)
        if clip_hi <= 20:
            bins = np.arange(0.5, clip_hi + 1.5, 1.0)
            if (arr == 0).any():
                bins = np.arange(-0.5, clip_hi + 1.5, 1.0)
        else:
            bins = 30
        counts, edges, _ = ax.hist(np.clip(arr, 0, clip_hi), bins=bins, color="#0D9488", edgecolor="white", linewidth=0.5, alpha=0.9)
        ax.set_ylim(0, float(counts.max()) * 1.28)
        st = audit_meta["image_stats_summary"][ds_name]["objects_per_image"]
        txt = f"Mean: {st['mean']:.2f}\nMed: {st['median']:.1f}\nP90: {st['p90']:.1f}\nMax: {int(st['max'])}"
        ax.text(0.96, 0.96, txt, transform=ax.transAxes, ha="right", va="top", fontsize=7.6,
                bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.92, edgecolor="#CBD5E1"))
        ax.set_title(f"{ds_name}\n(n={len(arr):,} imgs)")
        ax.set_xlabel(f"Objects / img (clipped@{clip_hi})")
        if ds_name == DS_ORDER[0]:
            ax.set_ylabel("Image Count")
    fig.suptitle("Annotated Objects per Image Across Active Datasets", fontsize=13, fontweight="bold", y=1.04)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "objects_per_image.png")
    plt.close(fig)


def plot_historical_validation_metrics(model_meta: dict) -> None:
    names = DS_ORDER
    metrics = {"Precision": [], "Recall": [], "Derived F1": [], "mAP@50": [], "mAP@50-95": []}
    best_eps = []
    for d in names:
        m = model_meta["active_models"][d]
        tm = m["train_metrics"]
        p = float(tm["metrics/precision(B)"])
        r = float(tm["metrics/recall(B)"])
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
        metrics["Precision"].append(p)
        metrics["Recall"].append(r)
        metrics["Derived F1"].append(f1)
        metrics["mAP@50"].append(float(tm["metrics/mAP50(B)"]))
        metrics["mAP@50-95"].append(float(tm["metrics/mAP50-95(B)"]))
        best_eps.append(f"ep {m.get('train_results_best_map50_95_epoch_1based')}/{m.get('train_results_epochs')}")

    fig, ax = plt.subplots(figsize=(14.0, 6.2))
    x = np.arange(len(names))
    w = 0.16
    colors = ["#1D4ED8", "#0D9488", "#7C3AED", "#16A34A", "#F59E0B"]
    for i, (mname, col) in enumerate(zip(metrics.keys(), colors)):
        vals = metrics[mname]
        bars = ax.bar(x + (i - 2) * w, vals, width=w, color=col, label=mname, edgecolor="white", linewidth=0.5)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.012, f"{v:.3f}", ha="center", va="bottom", fontsize=6.9, rotation=90)

    ax.set_xticks(x)
    ax.set_xticklabels([f"{d}\n({be}, nc={model_meta['active_models'][d]['num_classes']})" for d, be in zip(names, best_eps)], fontweight="bold")
    ax.set_ylabel("Validation Metric Score (0–1)")
    ax.set_ylim(0, 1.15)
    ax.legend(ncol=5, loc="upper center", frameon=True, facecolor="white")
    ax.set_title(
        "Active Checkpoint Validation-Split Metrics (NOT Independent Test Metrics)\n"
        "Each model is evaluated on its own dataset & class taxonomy — no cross-dataset average is computed",
        fontsize=12, fontweight="bold",
    )
    fig.savefig(CHART_DIR / "historical_validation_metrics.png")
    plt.close(fig)


def plot_training_curves_from_checkpoints(model_meta: dict) -> None:
    import torch
    fig, axes = plt.subplots(1, 5, figsize=(18.0, 4.0), sharey=True)
    for ax, d in zip(axes, DS_ORDER):
        ckpt_path = Path(model_meta["active_models"][d]["path"])
        ckpt = torch.load(str(ckpt_path), map_location="cpu", weights_only=False)
        tr = ckpt.get("train_results") or {}
        ep = tr.get("epoch") or list(range(1, len(tr.get("metrics/mAP50(B)", [])) + 1))
        if not ep:
            ax.set_title(f"{d}\n(no curve)")
            continue
        ax.plot(ep, tr["metrics/mAP50(B)"], color="#16A34A", lw=1.6, label="mAP@50")
        ax.plot(ep, tr["metrics/mAP50-95(B)"], color="#F59E0B", lw=1.6, label="mAP@50-95")
        ax.plot(ep, tr["metrics/precision(B)"], color="#2563EB", lw=1.0, alpha=0.75, label="Precision")
        ax.plot(ep, tr["metrics/recall(B)"], color="#DC2626", lw=1.0, alpha=0.75, label="Recall")
        best_ep = model_meta["active_models"][d].get("train_results_best_map50_95_epoch_1based")
        if best_ep:
            ax.axvline(best_ep, color="#0F172A", linestyle="--", lw=1.0, alpha=0.7, label=f"Best ep {best_ep}")
        ax.set_title(f"{d}\n(best ep {best_ep}/{len(ep)})", fontsize=10)
        ax.set_xlabel("Epoch")
        ax.set_ylim(0, 1.05)
        if d == DS_ORDER[0]:
            ax.set_ylabel("Validation Metric")
        ax.legend(fontsize=6.8, loc="lower right", frameon=True, facecolor="white")
    fig.suptitle("Embedded Checkpoint Validation Curves (train_results from Active .pt Weights)", fontsize=12.5, fontweight="bold", y=1.04)
    fig.tight_layout()
    fig.savefig(CHART_DIR / "training_curves_from_checkpoints.png")
    plt.close(fig)


def main() -> None:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    summary_rows = load_csv(OUT_DIR / "dataset_summary.csv")
    class_rows = load_csv(OUT_DIR / "class_distribution.csv")
    size_rows = load_csv(OUT_DIR / "object_size_summary.csv")
    audit_meta = json.loads((OUT_DIR / "audit_summary.json").read_text(encoding="utf-8"))
    model_meta = json.loads((OUT_DIR / "model_metadata.json").read_text(encoding="utf-8"))
    npz_data = np.load(OUT_DIR / "stats_cache.npz")

    plot_split_distribution(summary_rows)
    plot_component_class_imbalance(class_rows)
    plot_defect_class_distributions(class_rows, audit_meta)
    plot_image_resolutions(npz_data, audit_meta)
    plot_object_sizes(size_rows, npz_data)
    plot_component_class_object_sizes(size_rows, npz_data)
    plot_objects_per_image(npz_data, audit_meta)
    plot_historical_validation_metrics(model_meta)
    plot_training_curves_from_checkpoints(model_meta)

    print("Generated charts:")
    for p in sorted(CHART_DIR.glob("*.png")):
        print(f"  {p.name} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
