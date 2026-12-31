from typing import Any, Dict, List, Optional


def is_required(row):
    qty = row.get("expected_qty")
    return row.get("is_included", True) is True and type(qty) is int and qty > 0


class InventoryChecker:
    """Class-wise minimum requirements. Keep all observed quantities uncapped."""

    def compare(
        self,
        expected_components: List[Dict[str, Any]],
        detected_counts: Dict[str, int],
        available_classes: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Compare expected class quantities against YOLO detected_counts.

        Args:
            expected_components: List of dicts with keys:
                class_name (str), expected_qty (Optional[int]),
                is_included (bool, default True), notes (str, optional)
            detected_counts: Mapping of exact YOLO class_name -> integer count
                from a SUCCESSFUL inference run.
            available_classes: Optional ordered list of all model class names.

        Returns:
            Structured comparison payload with per-class rows and totals.
        """
        ref_map: Dict[str, Dict[str, Any]] = {}
        for entry in expected_components or []:
            cls = str(entry.get("class_name", "")).strip()
            if not cls or cls in ref_map or type(entry.get("is_included", True)) is not bool:
                raise ValueError("Invalid or duplicate inventory class")
            raw_qty = entry.get("expected_qty", None)
            if raw_qty is not None:
                if type(raw_qty) is not int:
                    raise ValueError("Expected quantities must be integers")
                qty = raw_qty
                if qty < 0:
                    raise ValueError(f"Expected quantity for '{cls}' cannot be negative ({qty}).")
            else:
                qty = None
            ref_map[cls] = {
                "class_name": cls,
                "expected_qty": qty,
                "is_included": bool(entry.get("is_included", True)),
                "notes": str(entry.get("notes", "") or "").strip(),
            }

        det_map: Dict[str, int] = {}
        for cls_name, cnt in (detected_counts or {}).items():
            key = str(cls_name).strip()
            if not key:
                raise ValueError("Missing detection class")
            if type(cnt) is not int or cnt < 0:
                raise ValueError("Detection counts must be non-negative integers")
            det_map[key] = det_map.get(key, 0) + cnt

        items = []
        for name in sorted(ref_map.keys() | det_map.keys()):
            ref = ref_map.get(name, {})
            expected = ref.get("expected_qty")
            included = ref.get("is_included", True)
            detected = det_map.get(name, 0)
            minimum = expected if is_required(ref) else 0
            missing = max(minimum - detected, 0)
            if not included:
                status = "EXCLUDED"
            elif expected is None:
                status = "UNCONFIGURED"
            elif expected == 0:
                status = "NO MINIMUM"
            elif missing:
                status = "MISSING"
            else:
                status = "REQUIREMENT MET"
            items.append({
                "class_name": name, "expected_qty": expected, "detected_qty": detected,
                "matched_qty": min(minimum, detected), "missing_qty": missing,
                "is_included": included, "is_configured": expected is not None,
                "item_status": status, "notes": ref.get("notes", ""),
            })

        required = [row for row in items if is_required(row)]
        missing_rows = [row for row in required if row["missing_qty"]]
        total = sum(det_map.values())
        return {
            "items": items,
            "expected_total": sum(row["expected_qty"] for row in required),
            "detected_total": total,
            "detected_total_included": sum(row["detected_qty"] for row in required),
            "matched_total": sum(row["matched_qty"] for row in required),
            "missing_total": sum(row["missing_qty"] for row in required),
            "missing_classes": missing_rows,
            "excluded_classes": [row for row in items if not row["is_included"]],
            "has_discrepancy": bool(missing_rows),
            "zero_detections_flag": total == 0,
        }

    def build_detection_only_summary(self, detected_counts):
        result = self.compare([], detected_counts)
        result.update(expected_total=None, matched_total=None, missing_total=None)
        return result
