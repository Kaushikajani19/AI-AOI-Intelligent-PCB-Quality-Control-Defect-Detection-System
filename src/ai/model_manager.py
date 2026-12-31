import os
import sys
from pathlib import Path
from typing import Any, Dict
from ultralytics import YOLO
from src.utils.logger import logger
from src.utils.config_loader import ConfigLoader

# Fallback module-level cache for non-streamlit environments
_global_model_cache: Dict[str, tuple[tuple, YOLO]] = {}

class ModelManager:
    """
    Centralized Model Manager to handle lazy loading and caching of YOLO models.
    Supports Streamlit session state and standalone scripts.
    """
    def __init__(self, request="Auto"):
        self.request = request
        self.config = ConfigLoader()

    def _get_cache(self) -> Dict[str, tuple[tuple, YOLO]]:
        """
        Retrieves the appropriate cache depending on runtime environment.
        """
        if "streamlit" in sys.modules:
            import streamlit as st
            if "_model_cache_v31" not in st.session_state:
                st.session_state["_model_cache_v31"] = {}
            return st.session_state["_model_cache_v31"]
        return _global_model_cache

    def get_component_model(self) -> YOLO:
        """
        Loads and caches the common component detection model.
        """
        comp_config = self.config.get("models.component_model")
        if not isinstance(comp_config, dict):
            # Fallback to old flat config structure if any
            path_rel = self.config.get("models.trained.Component", "models/trained/component_detector_best.pt")
            name = "Component"
        else:
            name = comp_config.get("name", "Component")
            path_rel = comp_config.get("path", "models/trained/component_detector_best.pt")

        return self._load_and_cache(name, path_rel, "Common Component Model")

    def get_defect_model(self, profile: str) -> YOLO:
        """
        Loads and caches the profile-specific defect inspection model.
        """
        defect_mapping = self.config.get("models.defect_mapping")
        if not defect_mapping or not isinstance(defect_mapping, dict):
            raise KeyError("models.defect_mapping configuration is missing or invalid.")

        profile_config = defect_mapping.get(profile)
        if not profile_config:
            raise KeyError(f"No defect model mapping found for profile: '{profile}'")

        if isinstance(profile_config, dict):
            name = profile_config.get("name", "UnknownDefectModel")
            path_rel = profile_config.get("path")
        else:
            # Fallback for flat string config
            name = profile_config
            path_rel = self.config.get(f"models.trained.{name}")

        if not name or not path_rel:
            raise ValueError(f"Incomplete defect model configuration for profile '{profile}'")

        return self._load_and_cache(name, path_rel, f"Profile '{profile}' defect detection")

    def get_available_defect_models(self) -> Dict[str, Dict[str, Any]]:
        """
        Return configured defect models from configs/model.yaml keyed by model name.
        """
        defect_mapping = self.config.get("models.defect_mapping") or {}
        available: Dict[str, Dict[str, Any]] = {}
        for profile_key, entry in defect_mapping.items():
            if isinstance(entry, dict):
                name = entry.get("name")
                path_rel = entry.get("path")
            else:
                name = str(entry)
                path_rel = None
            if not name or not path_rel:
                continue
            resolved = self.config.project_root / path_rel
            available[name] = {
                "name": name,
                "path_rel": path_rel,
                "resolved_path": str(resolved),
                "exists": resolved.exists(),
                "default_profile": profile_key,
            }
        return available

    def get_defect_model_by_name(self, model_name: str) -> YOLO:
        """
        Load and cache a configured defect model directly by its registry name
        (e.g., 'DeepPCB', 'DsPCBSD+', 'HRIPCB', 'TDD-PCB').
        """
        if not model_name:
            raise ValueError("Defect model name is required.")
        available = self.get_available_defect_models()
        entry = available.get(model_name)
        if not entry:
            raise KeyError(f"Defect model '{model_name}' is not configured in configs/model.yaml.")
        return self._load_and_cache(entry["name"], entry["path_rel"], f"Defect model '{model_name}'")

    def get_component_model_info(self) -> Dict[str, Any]:
        """Return metadata for the active component detector without forcing disk reload if cached."""
        comp_config = self.config.get("models.component_model") or {}
        name = comp_config.get("name", "Component") if isinstance(comp_config, dict) else "Component"
        path_rel = (
            comp_config.get("path", "models/trained/Component/Component_best.pt")
            if isinstance(comp_config, dict)
            else "models/trained/Component/Component_best.pt"
        )
        resolved = self.config.project_root / path_rel
        cache = self._get_cache()
        loaded = False
        if resolved.is_file():
            stat = resolved.stat()
            identity = (resolved.resolve(), stat.st_size, stat.st_mtime_ns, self.request)
            loaded = name in cache and cache[name][0] == identity
        classes = []
        actual_device = None
        if loaded and hasattr(cache[name][1], "names"):
            names_obj = cache[name][1].names
            if isinstance(names_obj, dict):
                classes = [names_obj[k] for k in sorted(names_obj.keys())]
            elif isinstance(names_obj, list):
                classes = list(names_obj)
        if loaded:
            actual_device = (getattr(cache[name][1], "_aoi_run", None) or {}).get("device")
        file_size = None
        file_mtime = None
        if resolved.exists():
            try:
                stat = resolved.stat()
                file_size = int(stat.st_size)
                file_mtime = stat.st_mtime_ns
            except OSError:
                pass
        return {
            "name": name,
            "path_rel": path_rel,
            "resolved_path": str(resolved),
            "exists": resolved.exists(),
            "loaded": loaded,
            "class_count": len(classes),
            "classes": classes,
            "actual_device": actual_device,
            "file_size": file_size,
            "file_mtime": file_mtime,
        }

    def get_component_class_names(self) -> list:
        """Dynamically fetch ordered canonical class names from the active Component_best.pt model."""
        model = self.get_component_model()
        names_obj = getattr(model, "names", {})
        if isinstance(names_obj, dict):
            return [str(names_obj[k]) for k in sorted(names_obj.keys())]
        return [str(n) for n in names_obj]

    def get_system_device_info(self) -> Dict[str, Any]:
        """Return actual verified PyTorch/CUDA runtime information."""
        info: Dict[str, Any] = {
            "torch_version": "unknown",
            "cuda_available": False,
            "cuda_device_name": "N/A",
            "preferred_device": "cpu",
            "actual_device": None,
        }
        try:
            import torch
            info["torch_version"] = str(torch.__version__)
            cuda_ok = bool(torch.cuda.is_available())
            info["cuda_available"] = cuda_ok
            if cuda_ok:
                info["cuda_device_name"] = str(torch.cuda.get_device_name(0))
                info["preferred_device"] = "cuda:0"
        except Exception as exc:
            info["error"] = str(exc)

        info["cuda_runtime"] = torch.version.cuda or "CPU build"
        info["requested"] = self.request
        info["runs"] = {
            name: model._aoi_run for name, (_, model) in self._get_cache().items()
            if getattr(model, "_aoi_request", None) == self.request and getattr(model, "_aoi_run", None)
        }
        info["actual_device"] = ", ".join(sorted({r["device"] for r in info["runs"].values()})) or None
        return info

    def _load_and_cache(self, name: str, path_rel: str, context: str) -> YOLO:
        """
        Internal helper to load a YOLO model or return its cached instance.
        """
        cache = self._get_cache()
        resolved_path = (self.config.project_root / path_rel).resolve()
        if not resolved_path.is_file():
            cache.pop(name, None)
            raise FileNotFoundError(f"Model '{name}' for {context} missing at {resolved_path}")
        stat = resolved_path.stat()
        identity = (resolved_path, stat.st_size, stat.st_mtime_ns, self.request)
        if name in cache and cache[name][0] == identity:
            return cache[name][1]
        cache.pop(name, None)
        try:
            import time
            import torch
            logger.info(f"MODEL LOAD START: Loading YOLO model '{name}' from disk: {resolved_path}")
            start_time = time.time()
            model = YOLO(str(resolved_path))
            end_time = time.time()
            load_duration = end_time - start_time
            
            # Check device and CUDA availability
            cuda_available = torch.cuda.is_available()
            device_name = torch.cuda.get_device_name(0) if cuda_available else "N/A"
            model_device = getattr(model, "device", "Unknown")
            
            logger.info(f"MODEL LOAD END: Successfully loaded '{name}' in {load_duration:.4f} seconds.")
            logger.info(f"  - Checkpoint device before inference: {model_device}")
            logger.info(f"  - CUDA Available: {cuda_available} (Device Name: {device_name})")
            model_classes_count = len(model.names) if hasattr(model, "names") else 0
            logger.info(f"  - Model Classes Count: {model_classes_count}")
            
            if hasattr(model, "predict"):
                model._aoi_request = self.request
                model._aoi_run = None
            cache[name] = (identity, model)
            return model
        except Exception as e:
            error_msg = f"Failed to initialize YOLO model '{name}' from {resolved_path}: {e}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
