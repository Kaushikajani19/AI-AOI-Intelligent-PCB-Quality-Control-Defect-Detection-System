from src.inspection.inventory_checker import is_required
from typing import Any, Dict, Optional

from src.utils.constants import (
    MODE_CIRCUIT_ONLY,
    MODE_COMBINED,
    MODE_COMPONENT_ONLY,
    STATUS_DETECTION_ONLY,
    STATUS_ERROR,
    STATUS_FAIL,
    STATUS_INCOMPLETE,
    STATUS_NOT_RUN,
    STATUS_PASS,
    STATUS_READY,
    STATUS_REVIEW_REQUIRED,
)


class DecisionEngine:
    """
    Deterministic verdict evaluator for PCB AOI inspections (V3.1).

    Only included positive integer minima participate.

    Priority rules (highest to lowest):
      1. READY           — No required channel ran.
      2. ERROR           — Single-channel error, both channels errored, or one errored + other missing.
      3. INCOMPLETE      — Combined mode where operator did NOT confirm CH-01 & CH-02
                           correspond to the same physical PCB (individual findings preserved;
                           no combined board-level PASS or FAIL verdict is issued).
      4. FAIL            — Valid successful CH-02 run detected >= 1 circuit defect
                           (preserved even if CH-01 errored/incomplete/missing).
      5. INCOMPLETE      — Combined mode where one channel errored, was not provided, or
                           returned INCOMPLETE (e.g., 0 eligible classes) while the other
                           channel succeeded without FAIL. Prevents false PASS!
      6. REVIEW REQUIRED — Approved profile has
                           a shortfall in a required class.
      7. DETECTION ONLY  — CH-01 succeeded without an approved inventory profile.
      8. PASS            — ALL required channels explicitly returned PASS with 0 errors,
                           0 defects, >= 1 eligible class verified, and minimum requirements met.
    """

    @staticmethod
    def count_eligible_classes(inventory_result: Optional[Dict[str, Any]]) -> int:
        return sum(is_required(row) for row in (inventory_result or {}).get("items", []))

    def evaluate_component_channel(
        self,
        comp_result: Optional[Dict[str, Any]],
        inventory_result: Optional[Dict[str, Any]],
        has_approved_profile: bool,
    ) -> Dict[str, str]:
        if comp_result is None:
            return {"status": STATUS_NOT_RUN, "reason": "Component inspection was not executed."}

        if not isinstance(comp_result, dict):
            return {"status": STATUS_ERROR, "reason": "Invalid component payload."}
        if comp_result.get("success") is not True:
            err = comp_result.get("error") or "Component model inference failed."
            return {"status": STATUS_ERROR, "reason": str(err)}

        stats = comp_result.get("component_statistics")
        total_detected = stats.get("total_detected") if isinstance(stats, dict) else None
        if type(total_detected) is not int or total_detected < 0:
            return {"status": STATUS_ERROR, "reason": "Missing or invalid detection count."}
        if type(has_approved_profile) is not bool:
            return {"status": STATUS_ERROR, "reason": "Invalid profile approval flag."}
        if not has_approved_profile:
            return {"status": STATUS_DETECTION_ONLY,
                    "reason": f"Detected {total_detected} components without an approved inventory profile."}
        if inventory_result is None:
            return {"status": STATUS_INCOMPLETE, "reason": "Approved inventory unavailable."}

        rows = inventory_result.get("items") if isinstance(inventory_result, dict) else None
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            return {"status": STATUS_ERROR, "reason": "Invalid inventory rows."}
        names = [r.get("class_name") for r in rows]
        if (any(not isinstance(name, str) or not name.strip() for name in names)
                or len(names) != len(set(names))
                or any(type(r.get("is_included")) is not bool for r in rows)):
            return {"status": STATUS_ERROR, "reason": "Invalid inventory classes."}
        eligible_count = self.count_eligible_classes(inventory_result)
        if eligible_count == 0:
            return {
                "status": STATUS_INCOMPLETE,
                "reason": "No component classes are configured for verification. Include at least one positive minimum.",
            }

        totals = ("detected_total", "expected_total", "matched_total", "missing_total")
        if any(type(inventory_result.get(k)) is not int or inventory_result[k] < 0 for k in totals):
            return {"status": STATUS_ERROR, "reason": "Invalid inventory totals."}
        for row in rows:
            expected, detected = row.get("expected_qty"), row.get("detected_qty")
            if (type(detected) is not int or detected < 0 or
                    (expected is not None and (type(expected) is not int or expected < 0))):
                return {"status": STATUS_ERROR, "reason": "Invalid inventory quantities."}
            minimum = expected if is_required(row) else 0
            if row.get("missing_qty") != max(minimum - detected, 0) or row.get("matched_qty") != min(minimum, detected):
                return {"status": STATUS_ERROR, "reason": "Invalid comparison row."}

        expected_total = sum(r["expected_qty"] for r in rows if is_required(r))
        missing = sum(r["missing_qty"] for r in rows)
        if (sum(r["detected_qty"] for r in rows) != total_detected or
                tuple(inventory_result[k] for k in totals) !=
                (total_detected, expected_total, expected_total - missing, missing)):
            return {"status": STATUS_ERROR, "reason": "Inventory evidence contradicts summary."}
        if missing:
            return {"status": STATUS_REVIEW_REQUIRED, "reason": f"{missing} suspected missing components."}
        return {"status": STATUS_PASS, "reason": "All configured minimum component quantities are satisfied."}

    def evaluate_circuit_channel(
        self,
        circ_result: Optional[Dict[str, Any]],
    ) -> Dict[str, str]:
        if circ_result is None:
            return {"status": STATUS_NOT_RUN, "reason": "Circuit defect inspection was not executed."}

        if not isinstance(circ_result, dict):
            return {"status": STATUS_ERROR, "reason": "Invalid circuit payload."}
        if circ_result.get("success") is not True:
            err = circ_result.get("error") or "Circuit defect model inference failed."
            return {"status": STATUS_ERROR, "reason": str(err)}

        defects = circ_result.get("defects")
        if not isinstance(defects, list):
            return {"status": STATUS_ERROR, "reason": "Missing or invalid defect list."}
        if len(defects) > 0:
            return {
                "status": STATUS_FAIL,
                "reason": f"Detected {len(defects)} circuit defect(s) on CH-02.",
            }

        return {
            "status": STATUS_PASS,
            "reason": "Circuit defect scan completed with 0 detected defects.",
        }

    def evaluate_overall(
        self,
        inspection_mode: str,
        comp_result: Optional[Dict[str, Any]],
        circ_result: Optional[Dict[str, Any]],
        inventory_result: Optional[Dict[str, Any]],
        has_approved_profile: bool,
        images_correspondence_confirmed: Optional[bool] = None,
    ) -> Dict[str, str]:
        comp_eval = self.evaluate_component_channel(comp_result, inventory_result, has_approved_profile)
        circ_eval = self.evaluate_circuit_channel(circ_result)

        comp_status = comp_eval["status"]
        circ_status = circ_eval["status"]

        if inspection_mode == MODE_COMPONENT_ONLY:
            if comp_status == STATUS_NOT_RUN:
                return {
                    "overall_status": STATUS_READY,
                    "component_status": comp_status,
                    "circuit_status": STATUS_NOT_RUN,
                    "reason": "Upload a CH-01 component image and run inspection.",
                }
            return {
                "overall_status": comp_status,
                "component_status": comp_status,
                "circuit_status": STATUS_NOT_RUN,
                "reason": comp_eval["reason"],
            }

        if inspection_mode == MODE_CIRCUIT_ONLY:
            if circ_status == STATUS_NOT_RUN:
                return {
                    "overall_status": STATUS_READY,
                    "component_status": STATUS_NOT_RUN,
                    "circuit_status": circ_status,
                    "reason": "Upload a CH-02 circuit image and run inspection.",
                }
            return {
                "overall_status": circ_status,
                "component_status": STATUS_NOT_RUN,
                "circuit_status": circ_status,
                "reason": circ_eval["reason"],
            }

        if inspection_mode == MODE_COMBINED:
            # 1. Neither channel run
            if comp_status == STATUS_NOT_RUN and circ_status == STATUS_NOT_RUN:
                return {
                    "overall_status": STATUS_READY,
                    "component_status": comp_status,
                    "circuit_status": circ_status,
                    "reason": "Upload CH-01 and CH-02 images and run inspection.",
                }

            # 2. Both channels errored
            if comp_status == STATUS_ERROR and circ_status == STATUS_ERROR:
                return {
                    "overall_status": STATUS_ERROR,
                    "component_status": comp_status,
                    "circuit_status": circ_status,
                    "reason": f"Both channels failed. CH-01: {comp_eval['reason']} | CH-02: {circ_eval['reason']}",
                }

            # 3. Single required channel missing + other errored
            if (comp_status == STATUS_ERROR and circ_status == STATUS_NOT_RUN) or (
                circ_status == STATUS_ERROR and comp_status == STATUS_NOT_RUN
            ):
                err_msg = comp_eval["reason"] if comp_status == STATUS_ERROR else circ_eval["reason"]
                missing_ch = "CH-02" if circ_status == STATUS_NOT_RUN else "CH-01"
                return {
                    "overall_status": STATUS_ERROR,
                    "component_status": comp_status,
                    "circuit_status": circ_status,
                    "reason": f"Channel error ({err_msg}) and {missing_ch} was not provided.",
                }

            # 4. V3 Dual-Channel Validity: unconfirmed physical correspondence
            # Never issue a combined board-level PASS or FAIL when images may be different boards!
            if images_correspondence_confirmed is not True:
                return {
                    "overall_status": STATUS_INCOMPLETE,
                    "component_status": comp_status,
                    "circuit_status": circ_status,
                    "reason": (
                        "Combined board-level verdict withheld because CH-01 and CH-02 were not confirmed "
                        "to belong to the same physical PCB. Review individual channel results independently. "
                        f"CH-01 ({comp_status}): {comp_eval['reason']} | "
                        f"CH-02 ({circ_status}): {circ_eval['reason']}"
                    ),
                }

            # 5. Confirmed same PCB + valid circuit defect -> FAIL (preserve rejection even if CH-01 failed/incomplete)
            if circ_status == STATUS_FAIL:
                if comp_status in (STATUS_ERROR, STATUS_NOT_RUN, STATUS_INCOMPLETE):
                    suffix = f" (Note: CH-01 {comp_status}: {comp_eval['reason']})"
                elif comp_status == STATUS_REVIEW_REQUIRED:
                    suffix = f" Also CH-01 review required: {comp_eval['reason']}"
                else:
                    suffix = ""
                return {
                    "overall_status": STATUS_FAIL,
                    "component_status": comp_status,
                    "circuit_status": circ_status,
                    "reason": circ_eval["reason"] + suffix,
                }

            # 6. Any channel ERROR, NOT_RUN, or INCOMPLETE prevents overall PASS
            if (
                comp_status in (STATUS_ERROR, STATUS_NOT_RUN, STATUS_INCOMPLETE)
                or circ_status in (STATUS_ERROR, STATUS_NOT_RUN, STATUS_INCOMPLETE)
            ):
                if comp_status in (STATUS_ERROR, STATUS_NOT_RUN, STATUS_INCOMPLETE):
                    return {
                        "overall_status": STATUS_INCOMPLETE,
                        "component_status": comp_status,
                        "circuit_status": circ_status,
                        "reason": (
                            f"CH-01 {comp_status}: {comp_eval['reason']} | "
                            f"CH-02 ({circ_status}): {circ_eval['reason']}"
                        ),
                    }
                return {
                    "overall_status": STATUS_INCOMPLETE,
                    "component_status": comp_status,
                    "circuit_status": circ_status,
                    "reason": (
                        f"CH-02 {circ_status}: {circ_eval['reason']} | "
                        f"CH-01 ({comp_status}): {comp_eval['reason']}"
                    ),
                }

            # 7. Both channels completed without error/incomplete; check CH-01 review / detection-only
            if comp_status == STATUS_REVIEW_REQUIRED:
                return {
                    "overall_status": STATUS_REVIEW_REQUIRED,
                    "component_status": comp_status,
                    "circuit_status": circ_status,
                    "reason": f"{comp_eval['reason']} | CH-02: {circ_eval['reason']}",
                }

            if comp_status == STATUS_DETECTION_ONLY:
                return {
                    "overall_status": STATUS_DETECTION_ONLY,
                    "component_status": comp_status,
                    "circuit_status": circ_status,
                    "reason": f"{comp_eval['reason']} | CH-02: {circ_eval['reason']}",
                }

            # 8. Strict Combined PASS: ONLY when BOTH channels explicitly returned PASS
            if comp_status == STATUS_PASS and circ_status == STATUS_PASS:
                return {
                    "overall_status": STATUS_PASS,
                    "component_status": comp_status,
                    "circuit_status": circ_status,
                    "reason": f"{comp_eval['reason']} | {circ_eval['reason']}",
                }

            # Defensive fallback: never silently pass
            return {
                "overall_status": STATUS_INCOMPLETE,
                "component_status": comp_status,
                "circuit_status": circ_status,
                "reason": f"Inspection incomplete. CH-01={comp_status}, CH-02={circ_status}.",
            }

        raise ValueError(f"Unsupported inspection_mode: '{inspection_mode}'")
