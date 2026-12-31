"""Create isolated evaluation YAMLs and complete test-sample provenance manifest.

Also produces exposure-filtered YAML subsets (where meaningful) and excluded_samples.csv.
Does NOT modify any original dataset files, YAMLs, or labels.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

P1_DIR = Path(r"D:\PCB\PCB_AOI\research\v3_2\phase_1_dataset_audit")
OUT_DIR = Path(r"D:\PCB\PCB_AOI\research\v3_2\phase_2_model_evaluation")
CFG_DIR = OUT_DIR / "evaluation_configurations"
SUBSET_DIR = CFG_DIR / "filtered_lists"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}

DATASET_LAYOUTS = {
    "Component": {
        "root": Path(r"D:\PCB\components_data_uncropped"),
        "train": Path(r"D:\PCB\components_data_uncropped\train\images"),
        "val": Path(r"D:\PCB\components_data_uncropped\valid\images"),
        "test": Path(r"D:\PCB\components_data_uncropped\test\images"),
    },
    "DeepPCB": {
        "root": Path(r"D:\PCB\Dataset\archive (1)\DeepPCB"),
        "train": Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\images\train"),
        "val": Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\images\val"),
        "test": Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\images\test"),
    },
    "DsPCBSD+": {
        "root": Path(r"D:\PCB\Dataset\archive (1)\DsPCBSD+"),
        "train": Path(r"D:\PCB\Dataset\archive (1)\DsPCBSD+\images\train"),
        "val": Path(r"D:\PCB\Dataset\archive (1)\DsPCBSD+\images\val"),
        "test": Path(r"D:\PCB\Dataset\archive (1)\DsPCBSD+\images\test"),
    },
    "HRIPCB": {
        "root": Path(r"D:\PCB\Dataset\archive (1)\HRIPCB"),
        "train": Path(r"D:\PCB\Dataset\archive (1)\HRIPCB\images\train"),
        "val": Path(r"D:\PCB\Dataset\archive (1)\HRIPCB\images\val"),
        "test": Path(r"D:\PCB\Dataset\archive (1)\HRIPCB\images\test"),
    },
    "TDD-PCB": {
        "root": Path(r"D:\PCB\Dataset\archive (1)\TDD-PCB"),
        "train": Path(r"D:\PCB\Dataset\archive (1)\TDD-PCB\images\train"),
        "val": Path(r"D:\PCB\Dataset\archive (1)\TDD-PCB\images\val"),
        "test": Path(r"D:\PCB\Dataset\archive (1)\TDD-PCB\images\test"),
    },
}

TILE_PAT = re.compile(r"^(\d{5})__(\d+)__(\d+)___(\d+)$")


def list_images(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def label_path_for(ds_name: str, img_path: Path) -> Path:
    if ds_name == "Component":
        return img_path.parent.parent / "labels" / f"{img_path.stem}.txt"
    return img_path.parent.parent.parent / "labels" / img_path.parent.name / f"{img_path.stem}.txt"


def extract_family(ds_name: str, stem: str) -> tuple[str | None, str]:
    """Return (family_id, family_kind)."""
    if ds_name == "Component":
        m = TILE_PAT.match(stem)
        if m:
            return m.group(1), "tiled_parent_board"
        m2 = re.match(r"^([A-Za-z0-9]+)[_-]", stem)
        if m2 and m2.group(1).lower() not in ("pcba", "pcb"):
            return m2.group(1).lower(), "named_board_prefix"
        return None, ""
    if ds_name == "DeepPCB":
        m = re.match(r"^(\d{5})\d+", stem)
        return (m.group(1), "deeppcb_template_prefix") if m else (None, "")
    if ds_name in ("HRIPCB", "TDD-PCB"):
        m = re.match(r"^(?:rot(?:ation_\d+)?_)?(?:l_)?(?:light_)?(\d{2})_", stem, flags=re.IGNORECASE)
        return (m.group(1), "base_pcb_template_id") if m else (None, "")
    return None, ""


def main() -> None:
    CFG_DIR.mkdir(parents=True, exist_ok=True)
    SUBSET_DIR.mkdir(parents=True, exist_ok=True)

    model_meta = json.loads((P1_DIR / "model_metadata.json").read_text(encoding="utf-8"))

    # 1. Create isolated evaluation YAML files for all 5 datasets
    for ds_name, paths in DATASET_LAYOUTS.items():
        m_names = model_meta["active_models"][ds_name]["names"]
        names_dict = {int(k): v for k, v in sorted(m_names.items(), key=lambda kv: int(kv[0]))}
        eval_cfg = {
            "path": str(paths["root"]),
            "train": str(paths["train"]),
            "val": str(paths["val"]),
            "test": str(paths["test"]),
            "nc": len(names_dict),
            "names": names_dict,
        }
        out_yaml = CFG_DIR / f"{ds_name}_eval.yaml"
        out_yaml.write_text(yaml.safe_dump(eval_cfg, sort_keys=False), encoding="utf-8")
        print(f"Wrote {out_yaml}")

    # 2. Load Phase 1 exact duplicates and suspected near-duplicates
    exact_cross_files: dict[str, set[str]] = defaultdict(set)
    with (P1_DIR / "exact_duplicates.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["cross_split"] == "True":
                for p in r["full_paths"].split("|"):
                    exact_cross_files[r["dataset"]].add(str(Path(p.strip())))

    # Compute pixel MAE for DsPCBSD+ dHash=0 pairs (all 178) & Component dHash<=4
    suspected_test_files: dict[str, dict[str, str]] = defaultdict(dict)
    dspcbsd_mae_near_test: set[str] = set()
    dspcbsd_dhash_review_stats = {"total_hd0": 0, "mae_lt_5": 0, "mae_5_10": 0, "mae_ge_10": 0, "test_involved_hd0": 0, "test_involved_mae_lt_5": 0, "test_involved_mae_5_10": 0}
    with (P1_DIR / "suspected_near_duplicates.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ds = r["dataset"]
            sp_a, sp_b = r["split_a"], r["split_b"]
            if ds == "DsPCBSD+" and int(r["dhash_hamming"]) == 0:
                dspcbsd_dhash_review_stats["total_hd0"] += 1
                ia = np.asarray(Image.open(r["path_a"]).convert("RGB").resize((226, 226)), dtype=np.float32)
                ib = np.asarray(Image.open(r["path_b"]).convert("RGB").resize((226, 226)), dtype=np.float32)
                mae = float(np.mean(np.abs(ia - ib)))
                if mae < 5.0:
                    dspcbsd_dhash_review_stats["mae_lt_5"] += 1
                elif mae < 10.0:
                    dspcbsd_dhash_review_stats["mae_5_10"] += 1
                else:
                    dspcbsd_dhash_review_stats["mae_ge_10"] += 1
                if sp_a == "test" or sp_b == "test":
                    tpath = r["path_a"] if sp_a == "test" else r["path_b"]
                    other = f"{sp_b}:{r['file_b']}" if sp_a == "test" else f"{sp_a}:{r['file_a']}"
                    dspcbsd_dhash_review_stats["test_involved_hd0"] += 1
                    if mae < 5.0:
                        dspcbsd_dhash_review_stats["test_involved_mae_lt_5"] += 1
                        dspcbsd_mae_near_test.add(tpath)
                        suspected_test_files[ds][tpath] = f"dHash=0 & pixel MAE={mae:.2f} vs {other} (strong near-dup candidate)"
                    elif mae < 10.0:
                        dspcbsd_dhash_review_stats["test_involved_mae_5_10"] += 1
                        suspected_test_files[ds].setdefault(tpath, f"dHash=0 & pixel MAE={mae:.2f} vs {other} (review)")
                    else:
                        suspected_test_files[ds].setdefault(tpath, f"dHash=0 but MAE={mae:.2f} vs {other} (likely hash collision)")
            elif ds == "Component" and (sp_a == "test" or sp_b == "test"):
                tpath = r["path_a"] if sp_a == "test" else r["path_b"]
                other = f"{sp_b}:{r['file_b']}" if sp_a == "test" else f"{sp_a}:{r['file_a']}"
                suspected_test_files[ds].setdefault(tpath, f"dHash={r['dhash_hamming']} vs {other}")

    # Load Component annotation-issue image stems
    comp_oob_files: set[str] = set()
    with (P1_DIR / "annotation_issues.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["dataset"] == "Component" and r["split"] == "test" and r["issue_type"] == "box_exceeds_image_bounds":
                comp_oob_files.add(Path(r["file"]).stem)

    # 3. Build test_sample_provenance.csv across ALL 5 datasets
    prov_rows: list[dict] = []
    excluded_rows: list[dict] = []
    prov_summary: dict[str, dict] = {}

    for ds_name, paths in DATASET_LAYOUTS.items():
        tr_imgs = list_images(paths["train"])
        va_imgs = list_images(paths["val"])
        te_imgs = list_images(paths["test"])

        tr_va_families: dict[str, tuple[set[str], str]] = {}
        for sp_lbl, imgs in (("train", tr_imgs), ("val", va_imgs)):
            for p in imgs:
                fid, fkind = extract_family(ds_name, p.stem)
                if fid is not None:
                    if fid not in tr_va_families:
                        tr_va_families[fid] = (set(), fkind)
                    tr_va_families[fid][0].add(sp_lbl)

        cat_counts = Counter()
        filtered_keep: list[Path] = []
        filtered_strict_keep: list[Path] = []

        for p in te_imgs:
            lp = label_path_for(ds_name, p)
            gt_objs = 0
            if lp.exists():
                gt_objs = sum(1 for ln in lp.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip())

            fid, fkind = extract_family(ds_name, p.stem)
            in_exact = str(p) in exact_cross_files[ds_name]
            in_fam = (fid is not None) and (fid in tr_va_families)
            susp_note = suspected_test_files[ds_name].get(str(p), "")

            # Priority classification (strictest overlap first)
            if in_exact:
                cat = "EXACT_OVERLAP_TRAIN_OR_VAL"
                reason = "Exact SHA-256 duplicate image file present in train or val split"
                excl_subset = "deduplicated"
            elif in_fam and fkind == "tiled_parent_board":
                cat = "CONFIRMED_COMMON_PARENT_BOARD"
                reason = f"1024x1024 tile from parent board '{fid}' present in {sorted(tr_va_families[fid][0])}"
                excl_subset = "no_parent_board_overlap"
            elif in_fam and fkind in ("base_pcb_template_id", "deeppcb_template_prefix"):
                cat = "CONFIRMED_SHARED_BASE_TEMPLATE"
                reason = f"{fkind} '{fid}' present in {sorted(tr_va_families[fid][0])}"
                excl_subset = "no_shared_template"
            elif in_fam and fkind == "named_board_prefix":
                cat = "SUSPECTED_NEAR_DUPLICATE_REVIEW"
                reason = f"Named board prefix '{fid}' also in {sorted(tr_va_families[fid][0])}" + (f"; {susp_note}" if susp_note else "")
                excl_subset = "review_named_board"
            elif susp_note and ("MAE=" in susp_note and "likely hash collision" not in susp_note):
                cat = "SUSPECTED_NEAR_DUPLICATE_REVIEW"
                reason = susp_note
                excl_subset = "strict_no_near_dup"
            elif susp_note and "dHash=" in susp_note and ds_name == "Component":
                cat = "SUSPECTED_NEAR_DUPLICATE_REVIEW"
                reason = susp_note
                excl_subset = "review_near_dup"
            else:
                # For Component PCBA_*/pcb_*, true physical-board provenance is unknown
                if ds_name == "Component" and re.match(r"^(PCBA|pcb)[_-]", p.stem, flags=re.IGNORECASE):
                    cat = "NO_DETECTED_OVERLAP_PROVENANCE_LIMITED"
                    reason = "No exact hash/tile/family overlap detected; source board provenance unknown" + (f" ({susp_note})" if susp_note else "")
                elif ds_name == "DeepPCB" and fid is not None and not in_fam:
                    cat = "NO_DETECTED_OVERLAP"
                    reason = f"DeepPCB board prefix '{fid}' does not appear in train or val splits"
                elif ds_name == "DsPCBSD+":
                    cat = "NO_DETECTED_OVERLAP"
                    reason = "No exact hash overlap detected" + (f" ({susp_note})" if susp_note else "")
                else:
                    cat = "UNKNOWN_PROVENANCE"
                    reason = "Filename does not encode verifiable board/source ID"
                excl_subset = ""

            if ds_name == "Component" and p.stem in comp_oob_files:
                reason = f"{reason}; has_oob_bbox_clipped_in_mem"

            cat_counts[cat] += 1
            prov_rows.append({
                "dataset": ds_name,
                "image_name": p.name,
                "image_path": str(p),
                "gt_object_count": gt_objs,
                "family_id": fid or "",
                "family_kind": fkind,
                "provenance_class": cat,
                "detail": reason,
            })

            if in_exact or (in_fam and fkind in ("tiled_parent_board", "base_pcb_template_id", "deeppcb_template_prefix")):
                excluded_rows.append({
                    "dataset": ds_name,
                    "subset_rule": excl_subset,
                    "image_name": p.name,
                    "image_path": str(p),
                    "gt_object_count": gt_objs,
                    "exclusion_reason": reason,
                })
            else:
                filtered_keep.append(p)
                if cat not in ("SUSPECTED_NEAR_DUPLICATE_REVIEW",):
                    filtered_strict_keep.append(p)

        # Save filtered list files for datasets where subset is meaningful (>= 1 image excluded AND >= 10 kept)
        excluded_n = len(te_imgs) - len(filtered_keep)
        subset_info = {"total_test": len(te_imgs), "counts_by_class": dict(cat_counts), "exposure_filtered_kept": len(filtered_keep), "exposure_filtered_excluded": excluded_n, "strict_kept": len(filtered_strict_keep)}
        if 0 < excluded_n and len(filtered_keep) >= 10:
            list_p = SUBSET_DIR / f"{ds_name}_test_filtered.txt"
            list_p.write_text("\n".join(str(p) for p in filtered_keep), encoding="utf-8")
            m_names = model_meta["active_models"][ds_name]["names"]
            sub_yaml = {
                "path": str(paths["root"]),
                "train": str(paths["train"]),
                "val": str(paths["val"]),
                "test": str(list_p),
                "nc": len(m_names),
                "names": {int(k): v for k, v in sorted(m_names.items(), key=lambda kv: int(kv[0]))},
            }
            sub_yp = CFG_DIR / f"{ds_name}_test_filtered.yaml"
            sub_yp.write_text(yaml.safe_dump(sub_yaml, sort_keys=False), encoding="utf-8")
            subset_info["filtered_yaml"] = str(sub_yp)
        # Also write exact-dedup subset for TDD-PCB (removes ONLY exact SHA-256 cross-split dupes; templates still shared!)
        if ds_name == "TDD-PCB" and exact_cross_files[ds_name]:
            dedup_keep = [p for p in te_imgs if str(p) not in exact_cross_files[ds_name]]
            list_p = SUBSET_DIR / "TDD-PCB_test_dedup_exact.txt"
            list_p.write_text("\n".join(str(p) for p in dedup_keep), encoding="utf-8")
            m_names = model_meta["active_models"][ds_name]["names"]
            sub_yaml = {
                "path": str(paths["root"]),
                "train": str(paths["train"]),
                "val": str(paths["val"]),
                "test": str(list_p),
                "nc": len(m_names),
                "names": {int(k): v for k, v in sorted(m_names.items(), key=lambda kv: int(kv[0]))},
            }
            sub_yp = CFG_DIR / "TDD-PCB_test_dedup_exact.yaml"
            sub_yp.write_text(yaml.safe_dump(sub_yaml, sort_keys=False), encoding="utf-8")
            subset_info["dedup_exact_yaml"] = str(sub_yp)
            subset_info["dedup_exact_kept"] = len(dedup_keep)
            subset_info["dedup_exact_excluded"] = len(te_imgs) - len(dedup_keep)

        # Also write strict subset for DsPCBSD+ (excluding MAE<5.0 near-identical visual re-captures)
        if ds_name == "DsPCBSD+" and dspcbsd_mae_near_test:
            strict_keep = [p for p in te_imgs if str(p) not in dspcbsd_mae_near_test]
            list_p = SUBSET_DIR / "DsPCBSD+_test_no_mae5_neardup.txt"
            list_p.write_text("\n".join(str(p) for p in strict_keep), encoding="utf-8")
            m_names = model_meta["active_models"][ds_name]["names"]
            sub_yaml = {
                "path": str(paths["root"]),
                "train": str(paths["train"]),
                "val": str(paths["val"]),
                "test": str(list_p),
                "nc": len(m_names),
                "names": {int(k): v for k, v in sorted(m_names.items(), key=lambda kv: int(kv[0]))},
            }
            sub_yp = CFG_DIR / "DsPCBSD+_test_no_mae5_neardup.yaml"
            sub_yp.write_text(yaml.safe_dump(sub_yaml, sort_keys=False), encoding="utf-8")
            subset_info["filtered_yaml"] = str(sub_yp)
            subset_info["mae5_excluded_count"] = len(dspcbsd_mae_near_test)
            for ep in sorted(dspcbsd_mae_near_test):
                p_obj = Path(ep)
                lp = label_path_for(ds_name, p_obj)
                gt_n = sum(1 for ln in lp.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()) if lp.exists() else 0
                excluded_rows.append({
                    "dataset": ds_name,
                    "subset_rule": "no_mae5_neardup",
                    "image_name": p_obj.name,
                    "image_path": ep,
                    "gt_object_count": gt_n,
                    "exclusion_reason": suspected_test_files[ds_name].get(ep, "dHash=0 & pixel MAE<5.0"),
                })

        prov_summary[ds_name] = subset_info
        print(f"[PROV] {ds_name:10s}: total={len(te_imgs)} | {dict(cat_counts)} | kept={len(filtered_keep)} excl={excluded_n}")

    # Write CSVs & summary JSON
    with (OUT_DIR / "test_sample_provenance.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["dataset", "image_name", "image_path", "gt_object_count", "family_id", "family_kind", "provenance_class", "detail"])
        w.writeheader()
        w.writerows(prov_rows)

    with (OUT_DIR / "excluded_samples.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["dataset", "subset_rule", "image_name", "image_path", "gt_object_count", "exclusion_reason"])
        w.writeheader()
        w.writerows(excluded_rows)

    (OUT_DIR / "provenance_summary.json").write_text(
        json.dumps({"provenance_by_dataset": prov_summary, "dspcbsd_dhash0_mae_review": dspcbsd_dhash_review_stats}, indent=2),
        encoding="utf-8",
    )
    print("\nDsPCBSD+ dHash=0 MAE review:", dspcbsd_dhash_review_stats)


if __name__ == "__main__":
    main()
