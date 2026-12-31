"""Read-only scientific audit of the 5 active PCB AOI datasets.

Computes:
- Exact split counts (images, label files, objects, empty/missing/orphan labels, corrupt images)
- Full YOLO annotation validation (class IDs, token counts, finite/normalized coords, containment, duplicates)
- Class distribution per split (object counts, image counts, frequency %, missing classes, imbalance)
- Cross-split & within-split leakage analysis:
    1) Exact file SHA-256
    2) Decoded RGB pixel SHA-256
    3) 64-bit dHash (exact vectorized Hamming distance <= 4; also tracks <= 6 summary)
    4) Filename / Roboflow-stem / board-ID provenance checks
- Image resolution, aspect ratio, objects per image, and object size distributions
  (absolute, relative, and letterbox-scaled at model input imgsz=640)

Writes outputs strictly to D:\\PCB\\PCB_AOI\\research\\v3_2\\phase_1_dataset_audit\\.
Does NOT modify any dataset, model, config, or production file.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from PIL import Image

OUT_DIR = Path(r"D:\PCB\PCB_AOI\research\v3_2\phase_1_dataset_audit")
MODEL_META_PATH = OUT_DIR / "model_metadata.json"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
MODEL_INPUT_SIZE = 640
BOX_BOUND_TOL = 1e-4

DATASETS: list[dict[str, Any]] = [
    {
        "name": "Component",
        "root": Path(r"D:\PCB\components_data_uncropped"),
        "yaml": Path(r"D:\PCB\components_data_uncropped\data.yaml"),
        "layout": "roboflow",  # <root>/<split>/{images,labels}
        "splits": {"train": "train", "val": "valid", "test": "test"},
    },
    {
        "name": "DeepPCB",
        "root": Path(r"D:\PCB\Dataset\archive (1)\DeepPCB"),
        "yaml": Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\data.yaml"),
        "layout": "ultralytics",  # <root>/{images,labels}/<split>
        "splits": {"train": "train", "val": "val", "test": "test"},
    },
    {
        "name": "DsPCBSD+",
        "root": Path(r"D:\PCB\Dataset\archive (1)\DsPCBSD+"),
        "yaml": Path(r"D:\PCB\Dataset\archive (1)\DsPCBSD+\data.yaml"),
        "layout": "ultralytics",
        "splits": {"train": "train", "val": "val", "test": "test"},
    },
    {
        "name": "HRIPCB",
        "root": Path(r"D:\PCB\Dataset\archive (1)\HRIPCB"),
        "yaml": Path(r"D:\PCB\Dataset\archive (1)\HRIPCB\data.yaml"),
        "layout": "ultralytics",
        "splits": {"train": "train", "val": "val", "test": "test"},
    },
    {
        "name": "TDD-PCB",
        "root": Path(r"D:\PCB\Dataset\archive (1)\TDD-PCB"),
        "yaml": Path(r"D:\PCB\Dataset\archive (1)\TDD-PCB\data.yaml"),
        "layout": "ultralytics",
        "splits": {"train": "train", "val": "val", "test": "test"},
    },
]

# Historical counts cited in project documentation / prompt for comparison
REPORTED_SPLITS: dict[str, dict[str, int]] = {
    "Component": {"train": 670, "val": 125, "test": 122},
    "DeepPCB": {"train": 808, "val": 192, "test": 500},
    "DsPCBSD+": {"train": 6575, "val": 1633, "test": 2006},
    "HRIPCB": {"train": 978, "val": 204, "test": 204},
    "TDD-PCB": {"train": 5120, "val": 3414, "test": 2134},
}


def load_yaml_names(yaml_path: Path) -> tuple[int, list[str], dict[str, Any]]:
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    nc = int(data.get("nc", 0))
    raw_names = data.get("names", [])
    if isinstance(raw_names, dict):
        names = [raw_names[k] for k in sorted(raw_names.keys(), key=lambda x: int(x))]
    else:
        names = list(raw_names)
    return nc, names, data


def compute_dhash_64(img_gray: Image.Image) -> int:
    small = img_gray.resize((9, 8), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = diff.reshape(-1)
    val = 0
    for b in bits:
        val = (val << 1) | int(bool(b))
    return val


def compute_ahash_64(img_gray: Image.Image) -> int:
    small = img_gray.resize((8, 8), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.float32)
    avg = float(arr.mean())
    bits = (arr >= avg).reshape(-1)
    val = 0
    for b in bits:
        val = (val << 1) | int(bool(b))
    return val


def popcount_uint64_matrix(x: np.ndarray) -> np.ndarray:
    """Exact bit popcount for a uint64 numpy array."""
    y = x.copy()
    y = y - ((y >> np.uint64(1)) & np.uint64(0x5555555555555555))
    y = (y & np.uint64(0x3333333333333333)) + ((y >> np.uint64(2)) & np.uint64(0x3333333333333333))
    y = (y + (y >> np.uint64(4))) & np.uint64(0x0F0F0F0F0F0F0F0F)
    return ((y * np.uint64(0x0101010101010101)) >> np.uint64(56)).astype(np.uint8)


def normalize_roboflow_stem(stem: str) -> str:
    """Strip Roboflow `.rf.<hash>` and common augmentation suffixes."""
    s = re.sub(r"\.rf\.[0-9a-fA-F]{16,}$", "", stem)
    # Remove known suffix pattern like _jpg / _png generated by Roboflow
    s = re.sub(r"_(jpg|jpeg|png|webp|bmp)$", "", s, flags=re.IGNORECASE)
    return s


def extract_board_family_id(dataset_name: str, stem: str) -> str | None:
    """Heuristic source/board-group identifier (for provenance inspection only)."""
    s = stem
    if dataset_name == "Component":
        base = normalize_roboflow_stem(s)
        return base if base != s else None
    if dataset_name == "DeepPCB":
        # e.g., 00041000_test -> board 00041, or 00041000 -> 00041
        m = re.match(r"^(\d{5})\d+", s)
        return m.group(1) if m else None
    if dataset_name == "HRIPCB":
        # e.g., 01_missing_hole_01 or l_light_01_missing_hole_01_1_600
        m = re.match(r"^(?:[a-z]+_light_)?(\d{2})_", s, flags=re.IGNORECASE)
        if m:
            return m.group(1)
        m = re.match(r"^(\d{2})_", s)
        return m.group(1) if m else None
    if dataset_name == "TDD-PCB":
        # e.g., 01_missing_hole_01_... or 1000001_...
        m = re.match(r"^(?:[a-z]+_light_)?(\d{2})_", s, flags=re.IGNORECASE)
        if m:
            return m.group(1)
        m = re.match(r"^(\d+)[_-]", s)
        return m.group(1) if m else None
    if dataset_name == "DsPCBSD+":
        # e.g., Y_001234 or 0063678 or rot/aug suffixes
        m = re.match(r"^([A-Za-z]*\d+)[_-]", s)
        return m.group(1) if m else None
    return None


def inspect_single_image(path: Path) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "path": str(path),
        "name": path.name,
        "stem": path.stem,
        "ext": path.suffix.lower(),
        "size_bytes": 0,
        "file_sha256": None,
        "pixel_sha256": None,
        "dhash": None,
        "ahash": None,
        "width": None,
        "height": None,
        "mode": None,
        "corrupt": False,
        "error": None,
    }
    try:
        raw = path.read_bytes()
        rec["size_bytes"] = len(raw)
        rec["file_sha256"] = hashlib.sha256(raw).hexdigest()
    except Exception as exc:
        rec["corrupt"] = True
        rec["error"] = f"read_error: {exc}"
        return rec

    try:
        with Image.open(path) as img:
            img.load()
            w, h = img.size
            rec["width"] = int(w)
            rec["height"] = int(h)
            rec["mode"] = str(img.mode)
            # Decoded pixel hash in canonical RGB mode to detect re-encoded/re-compressed exact pixel matches
            rgb = img.convert("RGB")
            ph = hashlib.sha256()
            ph.update(f"{w}x{h}:".encode("ascii"))
            ph.update(rgb.tobytes())
            rec["pixel_sha256"] = ph.hexdigest()
            gray = rgb.convert("L")
            rec["dhash"] = compute_dhash_64(gray)
            rec["ahash"] = compute_ahash_64(gray)
    except Exception as exc:
        rec["corrupt"] = True
        rec["error"] = f"image_decode_error: {exc}"
    return rec


def bbox_iou_xywh(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = a[0] - a[2] / 2, a[1] - a[3] / 2, a[0] + a[2] / 2, a[1] + a[3] / 2
    bx1, by1, bx2, by2 = b[0] - b[2] / 2, b[1] - b[3] / 2, b[0] + b[2] / 2, b[1] + b[3] / 2
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def size_category_640(area_640: float) -> str:
    if area_640 < 256.0:      # < 16^2
        return "tiny"
    if area_640 < 1024.0:     # 16^2 .. < 32^2
        return "small"
    if area_640 < 9216.0:     # 32^2 .. < 96^2
        return "medium"
    return "large"            # >= 96^2


def quantiles_dict(vals: list[float] | np.ndarray) -> dict[str, Any]:
    if len(vals) == 0:
        return {k: "" for k in ["min", "p10", "p25", "median", "mean", "p75", "p90", "max"]}
    arr = np.asarray(vals, dtype=np.float64)
    return {
        "min": round(float(np.min(arr)), 4),
        "p10": round(float(np.percentile(arr, 10)), 4),
        "p25": round(float(np.percentile(arr, 25)), 4),
        "median": round(float(np.median(arr)), 4),
        "mean": round(float(np.mean(arr)), 4),
        "p75": round(float(np.percentile(arr, 75)), 4),
        "p90": round(float(np.percentile(arr, 90)), 4),
        "max": round(float(np.max(arr)), 4),
    }


def main() -> None:
    t_start = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    model_meta = json.loads(MODEL_META_PATH.read_text(encoding="utf-8"))

    dataset_summary_rows: list[dict[str, Any]] = []
    class_dist_rows: list[dict[str, Any]] = []
    annotation_issues: list[dict[str, Any]] = []
    exact_duplicates_rows: list[dict[str, Any]] = []
    near_duplicates_rows: list[dict[str, Any]] = []
    object_size_rows: list[dict[str, Any]] = []

    class_consistency_report: dict[str, Any] = {}
    leakage_summary: dict[str, Any] = {}
    image_stats_summary: dict[str, Any] = {}
    npz_payload: dict[str, np.ndarray] = {}

    for ds in DATASETS:
        ds_name = ds["name"]
        ds_t0 = time.perf_counter()
        print(f"\n[AUDIT] === {ds_name} ===", flush=True)

        nc, yaml_names, yaml_raw = load_yaml_names(ds["yaml"])
        model_names_dict = model_meta["active_models"][ds_name]["names"]
        model_names = [model_names_dict[str(i)] for i in range(len(model_names_dict))]
        names_match = (yaml_names == model_names) and (nc == len(yaml_names))
        class_consistency_report[ds_name] = {
            "yaml_path": str(ds["yaml"]),
            "yaml_nc": nc,
            "yaml_names_count": len(yaml_names),
            "yaml_names": yaml_names,
            "checkpoint_nc": len(model_names),
            "checkpoint_names": model_names,
            "exact_match": names_match,
            "yaml_has_train": "train" in yaml_raw,
            "yaml_has_val": "val" in yaml_raw,
            "yaml_has_test": "test" in yaml_raw,
            "yaml_raw": {k: yaml_raw.get(k) for k in ("path", "train", "val", "test", "nc")},
        }
        if not names_match:
            print(f"  [WARN] YAML/checkpoint class mismatch! yaml={yaml_names} ckpt={model_names}")

        # Containers across splits for this dataset
        all_images_meta: list[dict[str, Any]] = []
        split_obj_counts: dict[str, Counter] = {sp: Counter() for sp in ("train", "val", "test")}
        split_img_counts: dict[str, Counter] = {sp: Counter() for sp in ("train", "val", "test")}
        ds_widths: list[int] = []
        ds_heights: list[int] = []
        ds_aspects: list[float] = []
        ds_objs_per_img: list[int] = []
        ds_area_640: list[float] = []
        ds_w_640: list[float] = []
        ds_h_640: list[float] = []
        ds_rel_area: list[float] = []
        ds_size_cls_ids: list[int] = []
        per_class_area_640: dict[int, list[float]] = defaultdict(list)
        per_class_w_640: dict[int, list[float]] = defaultdict(list)
        per_class_h_640: dict[int, list[float]] = defaultdict(list)
        per_class_rel_area: dict[int, list[float]] = defaultdict(list)
        per_class_size_cats: dict[int, Counter] = defaultdict(Counter)
        overall_size_cats: Counter = Counter()
        stem_to_splits: dict[str, set[str]] = defaultdict(set)
        family_to_splits: dict[str, set[str]] = defaultdict(set)
        family_counts: dict[str, Counter] = defaultdict(Counter)

        split_dirs_info: dict[str, dict[str, str]] = {}

        for sp_norm, sp_folder in ds["splits"].items():
            if ds["layout"] == "roboflow":
                img_dir = ds["root"] / sp_folder / "images"
                lbl_dir = ds["root"] / sp_folder / "labels"
            else:
                img_dir = ds["root"] / "images" / sp_folder
                lbl_dir = ds["root"] / "labels" / sp_folder

            split_dirs_info[sp_norm] = {"img_dir": str(img_dir), "lbl_dir": str(lbl_dir)}
            if not img_dir.exists():
                print(f"  [{sp_norm}] MISSING image dir: {img_dir}")
                dataset_summary_rows.append({
                    "dataset": ds_name,
                    "split": sp_norm,
                    "folder_name": sp_folder,
                    "images_count": 0,
                    "reported_images_count": REPORTED_SPLITS[ds_name].get(sp_norm, ""),
                    "count_diff_actual_minus_reported": "",
                    "label_files_count": 0,
                    "annotated_objects": 0,
                    "unique_classes_present": 0,
                    "expected_nc": nc,
                    "images_with_annotations": 0,
                    "images_without_annotations": 0,
                    "empty_label_files": 0,
                    "missing_label_files": 0,
                    "orphan_label_files": 0,
                    "corrupted_images": 0,
                    "missing_classes": ",".join(yaml_names),
                    "avg_objects_per_image": 0.0,
                    "annotation_issues_count": 0,
                    "notes": f"Missing image dir {img_dir}",
                })
                continue

            img_files = sorted(
                p for p in img_dir.iterdir()
                if p.is_file() and p.suffix.lower() in IMAGE_EXTS
            )
            lbl_files = sorted(
                p for p in lbl_dir.iterdir()
                if p.is_file() and p.suffix.lower() == ".txt"
            ) if lbl_dir.exists() else []

            img_by_stem: dict[str, Path] = {}
            dup_img_stems = 0
            for p in img_files:
                if p.stem in img_by_stem:
                    dup_img_stems += 1
                    annotation_issues.append({
                        "dataset": ds_name,
                        "split": sp_norm,
                        "file": str(p),
                        "line_no": "",
                        "issue_type": "duplicate_image_stem",
                        "detail": f"Multiple images share stem '{p.stem}' ({img_by_stem[p.stem].name}, {p.name})",
                    })
                img_by_stem[p.stem] = p

            lbl_by_stem: dict[str, Path] = {p.stem: p for p in lbl_files}
            orphan_labels = sorted(set(lbl_by_stem.keys()) - set(img_by_stem.keys()))
            missing_labels = sorted(set(img_by_stem.keys()) - set(lbl_by_stem.keys()))

            for ostem in orphan_labels:
                annotation_issues.append({
                    "dataset": ds_name,
                    "split": sp_norm,
                    "file": str(lbl_by_stem[ostem]),
                    "line_no": "",
                    "issue_type": "orphan_label_file",
                    "detail": f"Label file has no matching image stem '{ostem}'",
                })
            for mstem in missing_labels:
                annotation_issues.append({
                    "dataset": ds_name,
                    "split": sp_norm,
                    "file": str(img_by_stem[mstem]),
                    "line_no": "",
                    "issue_type": "missing_label_file",
                    "detail": f"Image has no matching .txt label file (not an empty negative file)",
                })

            # Read/hash/decode images in parallel threads (PIL releases GIL on decode!)
            with ThreadPoolExecutor(max_workers=8) as ex:
                img_records = list(ex.map(inspect_single_image, img_files))

            corrupt_count = 0
            empty_lbl_count = 0
            imgs_with_ann = 0
            imgs_without_ann = 0
            split_total_objs = 0
            split_issues = len(orphan_labels) + len(missing_labels) + dup_img_stems

            img_size_map: dict[str, tuple[int, int]] = {}
            for rec in img_records:
                rec["split"] = sp_norm
                all_images_meta.append(rec)
                norm_s = normalize_roboflow_stem(rec["stem"])
                stem_to_splits[norm_s].add(sp_norm)
                fam = extract_board_family_id(ds_name, rec["stem"])
                if fam is not None:
                    family_to_splits[fam].add(sp_norm)
                    family_counts[fam][sp_norm] += 1

                if rec["corrupt"]:
                    corrupt_count += 1
                    split_issues += 1
                    annotation_issues.append({
                        "dataset": ds_name,
                        "split": sp_norm,
                        "file": rec["path"],
                        "line_no": "",
                        "issue_type": "corrupted_image",
                        "detail": str(rec["error"]),
                    })
                else:
                    w, h = rec["width"], rec["height"]
                    img_size_map[rec["stem"]] = (w, h)
                    ds_widths.append(w)
                    ds_heights.append(h)
                    ds_aspects.append(round(w / h, 4) if h > 0 else 0.0)

            # Validate label files
            for p_img in img_files:
                stem = p_img.stem
                lbl_path = lbl_by_stem.get(stem)
                if lbl_path is None:
                    imgs_without_ann += 1
                    ds_objs_per_img.append(0)
                    continue

                try:
                    raw_text = lbl_path.read_text(encoding="utf-8", errors="replace")
                except Exception as exc:
                    split_issues += 1
                    annotation_issues.append({
                        "dataset": ds_name,
                        "split": sp_norm,
                        "file": str(lbl_path),
                        "line_no": "",
                        "issue_type": "label_read_error",
                        "detail": str(exc),
                    })
                    imgs_without_ann += 1
                    ds_objs_per_img.append(0)
                    continue

                non_empty_lines = [
                    (idx, ln.strip())
                    for idx, ln in enumerate(raw_text.splitlines(), start=1)
                    if ln.strip()
                ]
                if not non_empty_lines:
                    empty_lbl_count += 1
                    imgs_without_ann += 1
                    ds_objs_per_img.append(0)
                    continue

                img_wh = img_size_map.get(stem)
                seen_exact_boxes: set[tuple[int, float, float, float, float]] = set()
                seen_valid_boxes: list[tuple[int, float, float, float, float]] = []
                classes_in_img: set[int] = set()
                valid_objs_in_img = 0

                for line_no, line in non_empty_lines:
                    parts = line.split()
                    if len(parts) != 5:
                        split_issues += 1
                        itype = "polygon_or_extra_values" if (len(parts) > 5 and len(parts) % 2 == 1) else "wrong_token_count"
                        annotation_issues.append({
                            "dataset": ds_name,
                            "split": sp_norm,
                            "file": str(lbl_path),
                            "line_no": line_no,
                            "issue_type": itype,
                            "detail": f"Expected 5 values, got {len(parts)}: '{line[:80]}'",
                        })
                        continue

                    try:
                        cls_f = float(parts[0])
                        cx, cy, bw, bh = map(float, parts[1:5])
                    except ValueError:
                        split_issues += 1
                        annotation_issues.append({
                            "dataset": ds_name,
                            "split": sp_norm,
                            "file": str(lbl_path),
                            "line_no": line_no,
                            "issue_type": "non_numeric_value",
                            "detail": line[:80],
                        })
                        continue

                    vals = (cls_f, cx, cy, bw, bh)
                    if not all(math.isfinite(v) for v in vals):
                        split_issues += 1
                        annotation_issues.append({
                            "dataset": ds_name,
                            "split": sp_norm,
                            "file": str(lbl_path),
                            "line_no": line_no,
                            "issue_type": "non_finite_value",
                            "detail": line[:80],
                        })
                        continue

                    if not cls_f.is_integer():
                        split_issues += 1
                        annotation_issues.append({
                            "dataset": ds_name,
                            "split": sp_norm,
                            "file": str(lbl_path),
                            "line_no": line_no,
                            "issue_type": "non_integer_class_id",
                            "detail": f"class_id={parts[0]}",
                        })
                        continue

                    cls_id = int(cls_f)
                    if cls_id < 0 or cls_id >= nc:
                        split_issues += 1
                        annotation_issues.append({
                            "dataset": ds_name,
                            "split": sp_norm,
                            "file": str(lbl_path),
                            "line_no": line_no,
                            "issue_type": "invalid_class_id",
                            "detail": f"class_id={cls_id} out of [0, {nc - 1}]",
                        })
                        continue

                    if bw <= 0.0 or bh <= 0.0:
                        split_issues += 1
                        annotation_issues.append({
                            "dataset": ds_name,
                            "split": sp_norm,
                            "file": str(lbl_path),
                            "line_no": line_no,
                            "issue_type": "non_positive_wh",
                            "detail": f"w={bw}, h={bh}",
                        })
                        continue

                    if not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0 and 0.0 < bw <= 1.0 + BOX_BOUND_TOL and 0.0 < bh <= 1.0 + BOX_BOUND_TOL):
                        split_issues += 1
                        annotation_issues.append({
                            "dataset": ds_name,
                            "split": sp_norm,
                            "file": str(lbl_path),
                            "line_no": line_no,
                            "issue_type": "out_of_range_normalized_coord",
                            "detail": f"cx={cx}, cy={cy}, w={bw}, h={bh}",
                        })

                    x1, y1 = cx - bw / 2.0, cy - bh / 2.0
                    x2, y2 = cx + bw / 2.0, cy + bh / 2.0
                    if x1 < -BOX_BOUND_TOL or y1 < -BOX_BOUND_TOL or x2 > 1.0 + BOX_BOUND_TOL or y2 > 1.0 + BOX_BOUND_TOL:
                        split_issues += 1
                        annotation_issues.append({
                            "dataset": ds_name,
                            "split": sp_norm,
                            "file": str(lbl_path),
                            "line_no": line_no,
                            "issue_type": "box_exceeds_image_bounds",
                            "detail": f"x1={x1:.5f}, y1={y1:.5f}, x2={x2:.5f}, y2={y2:.5f}",
                        })

                    key = (cls_id, round(cx, 6), round(cy, 6), round(bw, 6), round(bh, 6))
                    if key in seen_exact_boxes:
                        split_issues += 1
                        annotation_issues.append({
                            "dataset": ds_name,
                            "split": sp_norm,
                            "file": str(lbl_path),
                            "line_no": line_no,
                            "issue_type": "exact_duplicate_annotation",
                            "detail": f"cls={cls_id} cx={cx} cy={cy} w={bw} h={bh}",
                        })
                    else:
                        # Check near-identical same-class duplicate (IoU >= 0.99)
                        for prev_c, pcx, pcy, pbw, pbh in seen_valid_boxes:
                            if prev_c == cls_id:
                                iou = bbox_iou_xywh((cx, cy, bw, bh), (pcx, pcy, pbw, pbh))
                                if iou >= 0.99:
                                    split_issues += 1
                                    annotation_issues.append({
                                        "dataset": ds_name,
                                        "split": sp_norm,
                                        "file": str(lbl_path),
                                        "line_no": line_no,
                                        "issue_type": "near_duplicate_annotation_iou99",
                                        "detail": f"cls={cls_id} iou={iou:.4f} box=({cx},{cy},{bw},{bh})",
                                    })
                                    break
                    seen_exact_boxes.add(key)
                    seen_valid_boxes.append((cls_id, cx, cy, bw, bh))

                    valid_objs_in_img += 1
                    split_total_objs += 1
                    split_obj_counts[sp_norm][cls_id] += 1
                    classes_in_img.add(cls_id)

                    if img_wh is not None:
                        iw, ih = img_wh
                        w_px = bw * iw
                        h_px = bh * ih
                        r = min(MODEL_INPUT_SIZE / iw, MODEL_INPUT_SIZE / ih)
                        w640 = w_px * r
                        h640 = h_px * r
                        a640 = w640 * h640
                        ra = bw * bh
                        cat = size_category_640(a640)
                        ds_area_640.append(a640)
                        ds_w_640.append(w640)
                        ds_h_640.append(h640)
                        ds_rel_area.append(ra)
                        ds_size_cls_ids.append(cls_id)
                        per_class_area_640[cls_id].append(a640)
                        per_class_w_640[cls_id].append(w640)
                        per_class_h_640[cls_id].append(h640)
                        per_class_rel_area[cls_id].append(ra)
                        per_class_size_cats[cls_id][cat] += 1
                        overall_size_cats[cat] += 1

                for cid in classes_in_img:
                    split_img_counts[sp_norm][cid] += 1
                if valid_objs_in_img > 0:
                    imgs_with_ann += 1
                else:
                    imgs_without_ann += 1
                ds_objs_per_img.append(valid_objs_in_img)

            missing_cls_names = [
                yaml_names[i] for i in range(nc) if split_obj_counts[sp_norm][i] == 0
            ]
            reported_n = REPORTED_SPLITS[ds_name].get(sp_norm)
            n_imgs = len(img_files)
            ext_breakdown = dict(Counter(p.suffix.lower() for p in img_files))
            dataset_summary_rows.append({
                "dataset": ds_name,
                "split": sp_norm,
                "folder_name": sp_folder,
                "images_count": n_imgs,
                "reported_images_count": reported_n if reported_n is not None else "",
                "count_diff_actual_minus_reported": (n_imgs - reported_n) if reported_n is not None else "",
                "image_extensions": json.dumps(ext_breakdown),
                "label_files_count": len(lbl_files),
                "annotated_objects": split_total_objs,
                "unique_classes_present": sum(1 for i in range(nc) if split_obj_counts[sp_norm][i] > 0),
                "expected_nc": nc,
                "images_with_annotations": imgs_with_ann,
                "images_without_annotations": imgs_without_ann,
                "empty_label_files": empty_lbl_count,
                "missing_label_files": len(missing_labels),
                "orphan_label_files": len(orphan_labels),
                "corrupted_images": corrupt_count,
                "missing_classes": ",".join(missing_cls_names),
                "avg_objects_per_image": round(split_total_objs / n_imgs, 3) if n_imgs else 0.0,
                "annotation_issues_count": split_issues,
                "notes": (
                    "YAML omits test key" if (sp_norm == "test" and "test" not in yaml_raw)
                    else ""
                ),
            })
            print(
                f"  [{sp_norm:5s}] imgs={n_imgs} (rep={reported_n}) lbls={len(lbl_files)} "
                f"objs={split_total_objs} empty={empty_lbl_count} miss_lbl={len(missing_labels)} "
                f"orphan={len(orphan_labels)} corrupt={corrupt_count} issues={split_issues}",
                flush=True,
            )

        # Class distribution rows
        tot_train = sum(split_obj_counts["train"].values())
        tot_val = sum(split_obj_counts["val"].values())
        tot_test = sum(split_obj_counts["test"].values())
        tot_all = tot_train + tot_val + tot_test
        for cid in range(nc):
            c_tr = split_obj_counts["train"][cid]
            c_va = split_obj_counts["val"][cid]
            c_te = split_obj_counts["test"][cid]
            c_tot = c_tr + c_va + c_te
            i_tr = split_img_counts["train"][cid]
            i_va = split_img_counts["val"][cid]
            i_te = split_img_counts["test"][cid]
            i_tot = i_tr + i_va + i_te
            miss_sp = [sp for sp, c in (("train", c_tr), ("val", c_va), ("test", c_te)) if c == 0]
            class_dist_rows.append({
                "dataset": ds_name,
                "class_id": cid,
                "class_name": yaml_names[cid],
                "train_objects": c_tr,
                "val_objects": c_va,
                "test_objects": c_te,
                "total_objects": c_tot,
                "train_images": i_tr,
                "val_images": i_va,
                "test_images": i_te,
                "total_images": i_tot,
                "train_freq_pct": round(100.0 * c_tr / tot_train, 3) if tot_train else 0.0,
                "val_freq_pct": round(100.0 * c_va / tot_val, 3) if tot_val else 0.0,
                "test_freq_pct": round(100.0 * c_te / tot_test, 3) if tot_test else 0.0,
                "total_freq_pct": round(100.0 * c_tot / tot_all, 3) if tot_all else 0.0,
                "avg_obj_per_pos_img": round(c_tot / i_tot, 3) if i_tot else 0.0,
                "missing_in_splits": ",".join(miss_sp),
            })

        # Object size summary rows (ALL + per class)
        def _size_row(label: str, cid_val: Any, a_vals: list[float], w_vals: list[float], h_vals: list[float], r_vals: list[float], cats: Counter) -> dict[str, Any]:
            n_b = len(a_vals)
            qa = quantiles_dict(a_vals)
            qw = quantiles_dict(w_vals)
            qh = quantiles_dict(h_vals)
            qr = quantiles_dict(r_vals)
            tiny_n = cats["tiny"]
            small_n = cats["small"]
            med_n = cats["medium"]
            large_n = cats["large"]
            return {
                "dataset": ds_name,
                "class_id": cid_val,
                "class_name": label,
                "box_count": n_b,
                "tiny_lt_16sq_count": tiny_n,
                "small_16_32sq_count": small_n,
                "coco_small_lt_32sq_count": tiny_n + small_n,
                "coco_small_lt_32sq_pct": round(100.0 * (tiny_n + small_n) / n_b, 2) if n_b else 0.0,
                "medium_32_96sq_count": med_n,
                "medium_32_96sq_pct": round(100.0 * med_n / n_b, 2) if n_b else 0.0,
                "large_ge_96sq_count": large_n,
                "large_ge_96sq_pct": round(100.0 * large_n / n_b, 2) if n_b else 0.0,
                "area640_min": qa["min"],
                "area640_p10": qa["p10"],
                "area640_p25": qa["p25"],
                "area640_median": qa["median"],
                "area640_mean": qa["mean"],
                "area640_p75": qa["p75"],
                "area640_p90": qa["p90"],
                "area640_max": qa["max"],
                "w640_median": qw["median"],
                "w640_mean": qw["mean"],
                "h640_median": qh["median"],
                "h640_mean": qh["mean"],
                "rel_area_median": qr["median"],
                "rel_area_mean": qr["mean"],
            }

        object_size_rows.append(
            _size_row("__ALL__", "ALL", ds_area_640, ds_w_640, ds_h_640, ds_rel_area, overall_size_cats)
        )
        for cid in range(nc):
            object_size_rows.append(
                _size_row(
                    yaml_names[cid], cid,
                    per_class_area_640[cid], per_class_w_640[cid], per_class_h_640[cid],
                    per_class_rel_area[cid], per_class_size_cats[cid],
                )
            )

        # Save compact raw arrays for exact chart rendering
        npz_payload[f"{ds_name}__widths"] = np.asarray(ds_widths, dtype=np.int32)
        npz_payload[f"{ds_name}__heights"] = np.asarray(ds_heights, dtype=np.int32)
        npz_payload[f"{ds_name}__aspects"] = np.asarray(ds_aspects, dtype=np.float32)
        npz_payload[f"{ds_name}__objs_per_img"] = np.asarray(ds_objs_per_img, dtype=np.int32)
        npz_payload[f"{ds_name}__area640"] = np.asarray(ds_area_640, dtype=np.float32)
        npz_payload[f"{ds_name}__w640"] = np.asarray(ds_w_640, dtype=np.float32)
        npz_payload[f"{ds_name}__h640"] = np.asarray(ds_h_640, dtype=np.float32)
        npz_payload[f"{ds_name}__cls_ids"] = np.asarray(ds_size_cls_ids, dtype=np.int16)

        res_pairs = Counter(zip(ds_widths, ds_heights))
        top_res = [{"width": w, "height": h, "count": c} for (w, h), c in res_pairs.most_common(10)]
        nz_counts = [sum(split_obj_counts[sp][i] for sp in ("train", "val", "test")) for i in range(nc)]
        nz_pos = [c for c in nz_counts if c > 0]
        image_stats_summary[ds_name] = {
            "width": quantiles_dict(ds_widths),
            "height": quantiles_dict(ds_heights),
            "aspect_ratio": quantiles_dict(ds_aspects),
            "objects_per_image": quantiles_dict(ds_objs_per_img),
            "unique_resolutions": len(res_pairs),
            "top_resolutions": top_res,
            "imbalance_ratio_all": round(max(nz_pos) / min(nz_pos), 2) if len(nz_pos) >= 2 else 1.0,
            "imbalance_ratio_train": (
                round(max(c for c in split_obj_counts["train"].values() if c > 0) /
                      min(c for c in split_obj_counts["train"].values() if c > 0), 2)
                if len([c for c in split_obj_counts["train"].values() if c > 0]) >= 2 else 1.0
            ),
            "imbalance_ratio_test": (
                round(max(c for c in split_obj_counts["test"].values() if c > 0) /
                      min(c for c in split_obj_counts["test"].values() if c > 0), 2)
                if len([c for c in split_obj_counts["test"].values() if c > 0]) >= 2 else 1.0
            ),
            "modes": dict(Counter(r["mode"] for r in all_images_meta if not r["corrupt"])),
        }

        # --- LEAKAGE AUDIT ---
        by_file_sha: dict[str, list[dict[str, Any]]] = defaultdict(list)
        by_pixel_sha: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in all_images_meta:
            if r["file_sha256"]:
                by_file_sha[r["file_sha256"]].append(r)
            if r["pixel_sha256"]:
                by_pixel_sha[r["pixel_sha256"]].append(r)

        exact_cross_groups = 0
        exact_within_groups = 0
        exact_cross_extra_imgs = 0
        pixel_only_cross_groups = 0
        pixel_only_within_groups = 0
        recorded_pixel_cross_shas: set[str] = set()

        for sha, grp in by_file_sha.items():
            if len(grp) < 2:
                continue
            splits_in_grp = sorted({g["split"] for g in grp})
            is_cross = len(splits_in_grp) > 1
            if is_cross:
                exact_cross_groups += 1
                exact_cross_extra_imgs += len(grp) - 1
                recorded_pixel_cross_shas.add(grp[0]["pixel_sha256"])
            else:
                exact_within_groups += 1
            exact_duplicates_rows.append({
                "dataset": ds_name,
                "match_type": "exact_file_sha256",
                "cross_split": is_cross,
                "splits": ",".join(splits_in_grp),
                "group_size": len(grp),
                "hash": sha,
                "files": " | ".join(f"[{g['split']}] {g['name']}" for g in grp),
                "full_paths": " | ".join(g["path"] for g in grp),
                "verification_status": "VERIFIED_CROSS_SPLIT_DUPLICATE" if is_cross else "VERIFIED_WITHIN_SPLIT_DUPLICATE",
            })

        for psha, grp in by_pixel_sha.items():
            if len(grp) < 2:
                continue
            file_shas = {g["file_sha256"] for g in grp}
            if len(file_shas) < 2:
                continue  # already captured by exact_file_sha256
            splits_in_grp = sorted({g["split"] for g in grp})
            is_cross = len(splits_in_grp) > 1
            if is_cross:
                pixel_only_cross_groups += 1
            else:
                pixel_only_within_groups += 1
            exact_duplicates_rows.append({
                "dataset": ds_name,
                "match_type": "decoded_pixel_sha256_diff_bytes",
                "cross_split": is_cross,
                "splits": ",".join(splits_in_grp),
                "group_size": len(grp),
                "hash": psha,
                "files": " | ".join(f"[{g['split']}] {g['name']}" for g in grp),
                "full_paths": " | ".join(g["path"] for g in grp),
                "verification_status": "VERIFIED_PIXEL_IDENTICAL_CROSS_SPLIT" if is_cross else "VERIFIED_PIXEL_IDENTICAL_WITHIN_SPLIT",
            })

        # Vectorized exact cross-split dHash comparison (Hamming distance <= 4; also count <= 6)
        valid_hash_recs = [r for r in all_images_meta if r["dhash"] is not None]
        split_buckets: dict[str, list[dict[str, Any]]] = {
            sp: [r for r in valid_hash_recs if r["split"] == sp]
            for sp in ("train", "val", "test")
        }
        near_dup_hd0_nonexact = 0
        near_dup_hd1_4 = 0
        near_dup_hd5_6 = 0
        near_dup_capped = False
        MAX_NEAR_ROWS_PER_DS = 2000
        ds_near_rows = 0

        for sp_a, sp_b in (("train", "val"), ("train", "test"), ("val", "test")):
            list_a = split_buckets[sp_a]
            list_b = split_buckets[sp_b]
            if not list_a or not list_b:
                continue
            arr_a = np.asarray([r["dhash"] for r in list_a], dtype=np.uint64)
            arr_b = np.asarray([r["dhash"] for r in list_b], dtype=np.uint64)
            chunk = 256
            for i0 in range(0, len(arr_a), chunk):
                sub_a = arr_a[i0:i0 + chunk, None]
                xor_mat = sub_a ^ arr_b[None, :]
                dist_mat = popcount_uint64_matrix(xor_mat)
                # Count hd 5..6
                near_dup_hd5_6 += int(np.count_nonzero((dist_mat >= 5) & (dist_mat <= 6)))
                # Inspect hd <= 4
                hit_i, hit_j = np.nonzero(dist_mat <= 4)
                for ii, jj in zip(hit_i.tolist(), hit_j.tolist()):
                    ra = list_a[i0 + ii]
                    rb = list_b[jj]
                    # Skip exact pixel/file matches already reported in exact_duplicates.csv
                    if ra["file_sha256"] == rb["file_sha256"] or ra["pixel_sha256"] == rb["pixel_sha256"]:
                        continue
                    hd_d = int(dist_mat[ii, jj])
                    hd_a = int(bin(int(ra["ahash"]) ^ int(rb["ahash"])).count("1"))
                    if hd_d == 0:
                        near_dup_hd0_nonexact += 1
                    else:
                        near_dup_hd1_4 += 1
                    if ds_near_rows < MAX_NEAR_ROWS_PER_DS:
                        near_duplicates_rows.append({
                            "dataset": ds_name,
                            "split_a": sp_a,
                            "file_a": ra["name"],
                            "path_a": ra["path"],
                            "size_a": f"{ra['width']}x{ra['height']}",
                            "split_b": sp_b,
                            "file_b": rb["name"],
                            "path_b": rb["path"],
                            "size_b": f"{rb['width']}x{rb['height']}",
                            "dhash_hamming": hd_d,
                            "ahash_hamming": hd_a,
                            "verification_status": "SUSPECTED",
                            "note": "Perceptual similarity candidate only; manual visual review required before confirming leakage",
                        })
                        ds_near_rows += 1
                    else:
                        near_dup_capped = True

        # Shared normalized stems & board-family IDs across splits
        shared_stems = {s: sorted(sp) for s, sp in stem_to_splits.items() if len(sp) > 1}
        shared_families = {f: sorted(sp) for f, sp in family_to_splits.items() if len(sp) > 1}
        shared_family_samples = [
            {"family_id": f, "splits": dict(family_counts[f])}
            for f in sorted(shared_families.keys())[:20]
        ]

        leakage_summary[ds_name] = {
            "exact_file_cross_split_groups": exact_cross_groups,
            "exact_file_cross_split_redundant_images": exact_cross_extra_imgs,
            "exact_file_within_split_groups": exact_within_groups,
            "pixel_only_cross_split_groups": pixel_only_cross_groups,
            "pixel_only_within_split_groups": pixel_only_within_groups,
            "suspected_dhash_hd0_nonexact_cross_split_pairs": near_dup_hd0_nonexact,
            "suspected_dhash_hd1_4_cross_split_pairs": near_dup_hd1_4,
            "suspected_dhash_hd5_6_cross_split_pairs": near_dup_hd5_6,
            "near_dup_csv_capped": near_dup_capped,
            "near_dup_csv_rows_written": ds_near_rows,
            "shared_normalized_stems_cross_split_count": len(shared_stems),
            "shared_normalized_stems_samples": list(shared_stems.items())[:15],
            "shared_board_family_ids_cross_split_count": len(shared_families),
            "shared_board_family_ids_samples": shared_family_samples,
            "split_dirs": split_dirs_info,
        }
        print(
            f"  [LEAK] exact_cross_grp={exact_cross_groups} pixel_only_cross={pixel_only_cross_groups} "
            f"dhash_hd0={near_dup_hd0_nonexact} dhash_hd1_4={near_dup_hd1_4} dhash_hd5_6={near_dup_hd5_6} "
            f"shared_stems={len(shared_stems)} shared_families={len(shared_families)} "
            f"({time.perf_counter()-ds_t0:.1f}s)",
            flush=True,
        )

    # Write CSVs
    def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in rows:
                writer.writerow(r)

    write_csv(
        OUT_DIR / "dataset_summary.csv",
        dataset_summary_rows,
        [
            "dataset", "split", "folder_name", "images_count", "reported_images_count",
            "count_diff_actual_minus_reported", "image_extensions", "label_files_count",
            "annotated_objects", "unique_classes_present", "expected_nc",
            "images_with_annotations", "images_without_annotations", "empty_label_files",
            "missing_label_files", "orphan_label_files", "corrupted_images",
            "missing_classes", "avg_objects_per_image", "annotation_issues_count", "notes",
        ],
    )
    write_csv(
        OUT_DIR / "class_distribution.csv",
        class_dist_rows,
        [
            "dataset", "class_id", "class_name", "train_objects", "val_objects",
            "test_objects", "total_objects", "train_images", "val_images",
            "test_images", "total_images", "train_freq_pct", "val_freq_pct",
            "test_freq_pct", "total_freq_pct", "avg_obj_per_pos_img", "missing_in_splits",
        ],
    )
    write_csv(
        OUT_DIR / "annotation_issues.csv",
        annotation_issues,
        ["dataset", "split", "file", "line_no", "issue_type", "detail"],
    )
    write_csv(
        OUT_DIR / "exact_duplicates.csv",
        exact_duplicates_rows,
        [
            "dataset", "match_type", "cross_split", "splits", "group_size",
            "hash", "files", "full_paths", "verification_status",
        ],
    )
    write_csv(
        OUT_DIR / "suspected_near_duplicates.csv",
        near_duplicates_rows,
        [
            "dataset", "split_a", "file_a", "path_a", "size_a", "split_b",
            "file_b", "path_b", "size_b", "dhash_hamming", "ahash_hamming",
            "verification_status", "note",
        ],
    )
    write_csv(
        OUT_DIR / "object_size_summary.csv",
        object_size_rows,
        [
            "dataset", "class_id", "class_name", "box_count", "tiny_lt_16sq_count",
            "small_16_32sq_count", "coco_small_lt_32sq_count", "coco_small_lt_32sq_pct",
            "medium_32_96sq_count", "medium_32_96sq_pct", "large_ge_96sq_count",
            "large_ge_96sq_pct", "area640_min", "area640_p10", "area640_p25",
            "area640_median", "area640_mean", "area640_p75", "area640_p90",
            "area640_max", "w640_median", "w640_mean", "h640_median", "h640_mean",
            "rel_area_median", "rel_area_mean",
        ],
    )

    np.savez_compressed(OUT_DIR / "stats_cache.npz", **npz_payload)

    audit_meta = {
        "runtime_seconds": round(time.perf_counter() - t_start, 2),
        "model_input_size_assumed": MODEL_INPUT_SIZE,
        "box_bound_tolerance": BOX_BOUND_TOL,
        "size_category_definitions_at_640_letterbox": {
            "tiny": "area_640 < 256 px^2 (< 16x16)",
            "small": "256 <= area_640 < 1024 px^2 (16x16 to < 32x32)",
            "coco_small_combined": "area_640 < 1024 px^2 (< 32x32)",
            "medium": "1024 <= area_640 < 9216 px^2 (32x32 to < 96x96)",
            "large": "area_640 >= 9216 px^2 (>= 96x96)",
        },
        "class_consistency": class_consistency_report,
        "leakage_summary": leakage_summary,
        "image_stats_summary": image_stats_summary,
        "total_annotation_issues": len(annotation_issues),
        "annotation_issue_breakdown": {
            ds_name: dict(Counter(x["issue_type"] for x in annotation_issues if x["dataset"] == ds_name))
            for ds_name in (d["name"] for d in DATASETS)
        },
    }
    (OUT_DIR / "audit_summary.json").write_text(json.dumps(audit_meta, indent=2), encoding="utf-8")

    print(f"\n[DONE] Completed full 5-dataset audit in {audit_meta['runtime_seconds']}s")
    print(f"Total annotation issues logged: {len(annotation_issues)}")
    print(f"Total exact duplicate groups: {len(exact_duplicates_rows)}")
    print(f"Total suspected near-dup rows written: {len(near_duplicates_rows)}")


if __name__ == "__main__":
    main()
