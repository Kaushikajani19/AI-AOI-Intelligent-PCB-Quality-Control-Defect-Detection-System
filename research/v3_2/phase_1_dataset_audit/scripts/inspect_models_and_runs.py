"""
Phase 1 Research Audit — Step 1: Read-only checkpoint metadata & training artifact inspection.
Outputs: D:\\PCB\\PCB_AOI\\research\\v3_2\\phase_1_dataset_audit\\model_metadata.json
Does NOT modify any weights, configs, or datasets.
"""
import csv
import hashlib
import json
from pathlib import Path
import torch

APP_ROOT = Path(r"D:\PCB\PCB_AOI")
OUT_DIR = APP_ROOT / "research" / "v3_2" / "phase_1_dataset_audit"

ACTIVE_MODELS = {
    "Component": APP_ROOT / "models" / "trained" / "Component" / "Component_best.pt",
    "DeepPCB": APP_ROOT / "models" / "trained" / "DeepPCB" / "DeepPCB.pt",
    "DsPCBSD+": APP_ROOT / "models" / "trained" / "DsPCBSD+" / "DsPCBSD+.pt",
    "HRIPCB": APP_ROOT / "models" / "trained" / "HRIPCB" / "HRIPCB.pt",
    "TDD-PCB": APP_ROOT / "models" / "trained" / "TDD-PCB" / "PDD-PCB-best.pt",
}

BACKUP_MODEL = APP_ROOT / "models" / "trained" / "Component" / "All_cercit_finetuned_best.pt"

RUN_DIRS = {
    "DeepPCB": [
        Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\DeepPCB_Output\pcb_components-3"),
        Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\DeepPCB_Output\PCB_FineTuned_Model_V2"),
    ],
    "DsPCBSD+": [
        Path(r"D:\PCB\Dataset\archive (1)\DsPCBSD+\pcb_components-2"),
        Path(r"D:\PCB\Dataset\archive (1)\DsPCBSD+\FineTune\PCB_FineTuned_Model"),
    ],
    "HRIPCB": [
        Path(r"D:\PCB\Dataset\archive (1)\HRIPCB\pcb_components-2"),
    ],
    "Component": [
        Path(r"D:\PCB\results"),
        Path(r"D:\PCB\runs"),
    ],
    "TDD-PCB": [
        Path(r"D:\PCB\Dataset\archive (1)\TDD-PCB"),
    ],
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_jsonable(obj):
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    if isinstance(obj, dict):
        return {str(k): safe_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [safe_jsonable(v) for v in obj]
    return str(obj)


def inspect_checkpoint(name: str, path: Path) -> dict:
    info = {
        "model_name": name,
        "path": str(path),
        "exists": path.exists(),
    }
    if not path.exists():
        return info
    info["size_bytes"] = path.stat().st_size
    info["size_mb"] = round(path.stat().st_size / (1024 * 1024), 2)
    info["sha256"] = sha256_file(path)

    ckpt = torch.load(str(path), map_location="cpu", weights_only=False)
    info["ckpt_keys"] = sorted(str(k) for k in ckpt.keys()) if isinstance(ckpt, dict) else []
    if isinstance(ckpt, dict):
        info["epoch_stored"] = ckpt.get("epoch")
        info["best_fitness"] = safe_jsonable(ckpt.get("best_fitness"))
        info["date"] = safe_jsonable(ckpt.get("date"))
        info["ultralytics_version"] = safe_jsonable(ckpt.get("version"))
        info["train_args"] = safe_jsonable(ckpt.get("train_args"))
        info["train_metrics"] = safe_jsonable(ckpt.get("train_metrics"))
        train_results = ckpt.get("train_results")
        if isinstance(train_results, dict):
            info["train_results_keys"] = list(train_results.keys())
            epochs_len = max((len(v) for v in train_results.values() if isinstance(v, list)), default=0)
            info["train_results_epochs"] = epochs_len
            if epochs_len > 0:
                last_idx = epochs_len - 1
                info["train_results_last_epoch"] = {
                    k: safe_jsonable(v[last_idx]) for k, v in train_results.items() if isinstance(v, list) and len(v) == epochs_len
                }
                # Best mAP50-95 epoch (Ultralytics default fitness)
                map_key = next((k for k in train_results if "mAP50-95" in k), None)
                if map_key and isinstance(train_results[map_key], list):
                    best_i = max(range(len(train_results[map_key])), key=lambda i: float(train_results[map_key][i] or 0.0))
                    info["train_results_best_map50_95_epoch_1based"] = best_i + 1
                    info["train_results_best_map50_95_metrics"] = {
                        k: safe_jsonable(v[best_i]) for k, v in train_results.items() if isinstance(v, list) and len(v) == epochs_len
                    }
        model_obj = ckpt.get("model")
        if model_obj is not None:
            names = getattr(model_obj, "names", None)
            if isinstance(names, dict):
                info["num_classes"] = len(names)
                info["names"] = {str(k): str(v) for k, v in sorted(names.items())}
            elif isinstance(names, list):
                info["num_classes"] = len(names)
                info["names"] = {str(i): str(v) for i, v in enumerate(names)}
            try:
                n_params = sum(p.numel() for p in model_obj.parameters())
                info["parameter_count"] = int(n_params)
            except Exception:
                pass
            yaml_cfg = getattr(model_obj, "yaml", None)
            if isinstance(yaml_cfg, dict):
                info["model_yaml_file"] = safe_jsonable(yaml_cfg.get("yaml_file"))
                info["model_scale"] = safe_jsonable(yaml_cfg.get("scale"))
                info["model_nc"] = safe_jsonable(yaml_cfg.get("nc"))
    return info


def inspect_run_dir(d: Path) -> dict:
    if not d.exists():
        return {"path": str(d), "exists": False}
    entry = {
        "path": str(d),
        "exists": True,
        "has_args_yaml": (d / "args.yaml").exists(),
        "has_results_csv": (d / "results.csv").exists(),
        "weight_hashes": {},
        "plot_files": sorted(f.name for f in d.glob("*.png")) + sorted(f.name for f in d.glob("*.jpg")),
    }
    wdir = d / "weights"
    if wdir.exists():
        for wf in sorted(wdir.glob("*.pt")):
            if wf.name in ("best.pt", "last.pt") or wf.stat().st_size > 1_000_000 and not wf.name.startswith("epoch"):
                entry["weight_hashes"][wf.name] = sha256_file(wf)
    if (d / "results.csv").exists():
        with (d / "results.csv").open("r", encoding="utf-8", errors="ignore") as f:
            rows = list(csv.DictReader(f))
        if rows:
            clean = [{k.strip(): v.strip() for k, v in r.items() if k is not None} for r in rows]
            entry["results_csv_rows"] = len(clean)
            entry["results_csv_last"] = clean[-1]
            m_key = next((k for k in clean[0] if "mAP50-95" in k), None)
            if m_key:
                best_r = max(clean, key=lambda r: float(r.get(m_key, 0) or 0))
                entry["results_csv_best_by_map50_95"] = best_r
    return entry


def main():
    out = {
        "active_models": {},
        "backup_models_excluded_from_benchmark": {},
        "candidate_training_runs": {},
    }
    for name, path in ACTIVE_MODELS.items():
        print(f"Inspecting active model: {name} -> {path.name}")
        out["active_models"][name] = inspect_checkpoint(name, path)

    print(f"Inspecting backup model (excluded): {BACKUP_MODEL.name}")
    out["backup_models_excluded_from_benchmark"]["All_cercit_finetuned_best"] = inspect_checkpoint("Backup58Class", BACKUP_MODEL)

    for name, dirs in RUN_DIRS.items():
        out["candidate_training_runs"][name] = [inspect_run_dir(d) for d in dirs]

    # Check matching hashes between active checkpoints and training run weights
    matches = {}
    for name, m_info in out["active_models"].items():
        m_hash = m_info.get("sha256")
        found = []
        for r in out["candidate_training_runs"].get(name, []):
            for wf, wh in r.get("weight_hashes", {}).items():
                if wh == m_hash:
                    found.append(f"{r['path']}\\weights\\{wf}")
        matches[name] = found
    out["checkpoint_to_run_hash_matches"] = matches

    # Compare checkpoints vs trained copies
    ckpt_copies = {}
    for name, path in ACTIVE_MODELS.items():
        cpath = APP_ROOT / "models" / "checkpoints" / path.parent.name / path.name
        if cpath.exists():
            ckpt_copies[name] = {
                "path": str(cpath),
                "sha256_matches_trained": sha256_file(cpath) == out["active_models"][name].get("sha256"),
            }
    out["models_checkpoints_comparison"] = ckpt_copies

    out_path = OUT_DIR / "model_metadata.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nSaved: {out_path}")
    for name, m in out["active_models"].items():
        tm = m.get("train_metrics") or {}
        print(
            f"  {name:10s} | nc={m.get('num_classes')} | scale={m.get('model_scale')} | "
            f"params={m.get('parameter_count')} | epochs_arg={((m.get('train_args') or {}).get('epochs'))} | "
            f"results_epochs={m.get('train_results_epochs')} | P={tm.get('metrics/precision(B)')} | "
            f"R={tm.get('metrics/recall(B)')} | mAP50={tm.get('metrics/mAP50(B)')} | "
            f"mAP50-95={tm.get('metrics/mAP50-95(B)')} | matched_runs={matches[name]}"
        )


if __name__ == "__main__":
    main()
