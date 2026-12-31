from src.utils.constants import VERIFICATION_POLICY, LEGACY_POLICY
import json
from contextlib import ExitStack
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image

from src.database.database_manager import DatabaseManager, INSPECTION_IMAGES_DIR, utc_now_iso
from src.utils.logger import logger


class InspectionRepository:
    """Repository for persisting and analyzing PCB inspection history in SQLite."""

    def __init__(self, db_manager: DatabaseManager, images_dir: Optional[Path] = None):
        self.db = db_manager
        self.images_dir = Path(images_dir) if images_dir else INSPECTION_IMAGES_DIR
        self.images_dir.mkdir(parents=True, exist_ok=True)

    def _save_annotated_image(self, inspection_id: str, channel: str, pil_img: Optional[Image.Image], rollback: ExitStack) -> Optional[str]:
        if pil_img is None or not isinstance(pil_img, Image.Image):
            return None
        target = self.images_dir / f"{inspection_id}_{channel}.png"
        if target.parent != self.images_dir or target.name != f"{inspection_id}_{channel}.png":
            raise ValueError("Invalid inspection ID")
        with target.open("xb") as output:
            rollback.callback(target.unlink, missing_ok=True)
            pil_img.save(output, format="PNG")
        return str(target)

    def save_inspection(self, record: Dict[str, Any]) -> str:
        """
        Idempotently store an inspection record with component results,
        circuit defects, and raw detections. Uses run_fingerprint to avoid
        duplicate entries across Streamlit reruns.
        """
        inspection_id = record["inspection_id"]
        fingerprint = record.get("run_fingerprint")

        now = record.get("created_at") or utc_now_iso()
        ref_snapshot = json.dumps(record.get("reference_snapshot", {}), ensure_ascii=False)
        with ExitStack() as rollback:
            with self.db.connection() as conn:
                # Serialize the idempotency check and image creation with the insert.
                conn.execute("BEGIN IMMEDIATE")
                existing = conn.execute(
                    "SELECT inspection_id, run_fingerprint FROM inspections WHERE inspection_id=? OR run_fingerprint=?",
                    (inspection_id, fingerprint),
                ).fetchone()
                if existing:
                    if existing["run_fingerprint"] != fingerprint:
                        raise ValueError("Inspection ID already belongs to a different run")
                    return existing["inspection_id"]
                comp_img_path = self._save_annotated_image(inspection_id, "ch01", record.get("comp_annotated_image"), rollback)
                circ_img_path = self._save_annotated_image(inspection_id, "ch02", record.get("circ_annotated_image"), rollback)
                conn.execute(
                    """
                    INSERT INTO inspections (
                        inspection_id, run_fingerprint, profile_id,
                        profile_name_snapshot, profile_model_snapshot, profile_revision_snapshot,
                        reference_method_snapshot, operator_name, inspection_mode,
                        component_model_name, component_model_path,
                        defect_model_name, defect_model_path, inference_device,
                        confidence_threshold, iou_threshold,
                        expected_total, detected_total, matched_total,
                        missing_total, verification_policy, defect_count, avg_confidence,
                        processing_time_sec, component_status, circuit_status,
                        overall_status, verdict_reason,
                        comp_image_name, circ_image_name,
                        comp_annotated_path, circ_annotated_path,
                        reference_snapshot_json, runtime_json, images_correspondence_confirmed, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        inspection_id,
                        fingerprint,
                        record.get("profile_id"),
                        record.get("profile_name", ""),
                        record.get("profile_model", ""),
                        record.get("profile_revision", ""),
                        record.get("reference_method", "none"),
                        record.get("operator_name", ""),
                        record.get("inspection_mode", "combined"),
                        record.get("component_model_name"),
                        record.get("component_model_path"),
                        record.get("defect_model_name"),
                        record.get("defect_model_path"),
                        record.get("inference_device", "unknown"),
                        float(record.get("confidence_threshold", 0.25)),
                        float(record.get("iou_threshold", 0.45)),
                        record.get("expected_total"),
                        record.get("detected_total"),
                        record.get("matched_total"),
                        record.get("missing_total"),
                        VERIFICATION_POLICY,
                        record.get("defect_count"),
                        record.get("avg_confidence"),
                        float(record.get("processing_time_sec", 0.0)),
                        record.get("component_status", "NOT_RUN"),
                        record.get("circuit_status", "NOT_RUN"),
                        record.get("overall_status", "READY"),
                        record.get("verdict_reason", ""),
                        record.get("comp_image_name"),
                        record.get("circ_image_name"),
                        comp_img_path,
                        circ_img_path,
                        ref_snapshot,
                        json.dumps(record.get("runtime", {})),
                        (
                            None
                            if record.get("images_correspondence_confirmed") is None
                            else (1 if record.get("images_correspondence_confirmed") else 0)
                        ),
                        now,
                    ),
                )

                comp_results = record.get("inventory_items", [])
                if comp_results:
                    conn.executemany(
                        """
                        INSERT INTO inspection_component_results (
                            inspection_id, class_name, expected_qty, detected_qty,
                            matched_qty, missing_qty,
                            is_included, is_configured, item_status, notes
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                inspection_id,
                                item["class_name"],
                                item.get("expected_qty"),
                                int(item.get("detected_qty", 0)),
                                int(item.get("matched_qty", 0)),
                                int(item.get("missing_qty", 0)),
                                1 if item.get("is_included", True) else 0,
                                1 if item.get("is_configured", True) else 0,
                                item.get("item_status", "UNCONFIGURED"),
                                item.get("notes", ""),
                            )
                            for item in comp_results
                        ],
                    )

                defects = record.get("defects", [])
                if defects:
                    conn.executemany(
                        """
                        INSERT INTO inspection_defects (
                            inspection_id, defect_id, class_id, class_name, confidence,
                            x1, y1, x2, y2, center_x_pct, center_y_pct
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                inspection_id,
                                str(d.get("id", "")),
                                int(d.get("class_id", -1)),
                                str(d.get("class_name", "unknown")),
                                float(d.get("confidence", 0.0)),
                                float(d.get("x1", 0.0)),
                                float(d.get("y1", 0.0)),
                                float(d.get("x2", 0.0)),
                                float(d.get("y2", 0.0)),
                                float(d.get("center_x_pct", 0.0)),
                                float(d.get("center_y_pct", 0.0)),
                            )
                            for d in defects
                        ],
                    )

                raw_dets = record.get("detected_components", [])
                if raw_dets:
                    conn.executemany(
                        """
                        INSERT INTO inspection_raw_detections (
                            inspection_id, detection_id, class_id, class_name, confidence,
                            x1, y1, x2, y2, center_x_pct, center_y_pct
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                inspection_id,
                                str(d.get("detection_id", d.get("id", ""))),
                                int(d.get("class_id", -1)),
                                str(d.get("class_name", "unknown")),
                                float(d.get("confidence", 0.0)),
                                float(d.get("x1", 0.0)),
                                float(d.get("y1", 0.0)),
                                float(d.get("x2", 0.0)),
                                float(d.get("y2", 0.0)),
                                float(d.get("center_x_pct", 0.0)),
                                float(d.get("center_y_pct", 0.0)),
                            )
                            for d in raw_dets
                        ],
                    )
            rollback.pop_all()

        logger.info(f"Saved inspection {inspection_id} (status={record.get('overall_status')})")
        return inspection_id

    def get_inspection(self, inspection_id: str) -> Optional[Dict[str, Any]]:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM inspections WHERE inspection_id = ?", (inspection_id,)
            ).fetchone()
            if not row:
                return None

            comp_rows = conn.execute(
                """
                SELECT class_name, expected_qty, detected_qty, matched_qty, missing_qty,
                       is_included, is_configured, item_status, notes
                FROM inspection_component_results
                WHERE inspection_id = ?
                ORDER BY class_name ASC
                """,
                (inspection_id,),
            ).fetchall()

            defect_rows = conn.execute(
                """
                SELECT defect_id, class_id, class_name, confidence,
                       x1, y1, x2, y2, center_x_pct, center_y_pct
                FROM inspection_defects
                WHERE inspection_id = ?
                ORDER BY confidence DESC
                """,
                (inspection_id,),
            ).fetchall()

            raw_rows = conn.execute(
                """
                SELECT detection_id, class_id, class_name, confidence,
                       x1, y1, x2, y2, center_x_pct, center_y_pct
                FROM inspection_raw_detections
                WHERE inspection_id = ?
                ORDER BY confidence DESC
                """,
                (inspection_id,),
            ).fetchall()

        data = dict(row)
        # Old databases retain retired columns in place, never in the active interface.
        data.pop("extra_total", None)
        data["verification_policy"] = data.get("verification_policy") or LEGACY_POLICY
        try:
            data["reference_snapshot"] = json.loads(data.get("reference_snapshot_json") or "{}")
        except json.JSONDecodeError:
            data["reference_snapshot"] = {}

        try:
            data["runtime"] = json.loads(data.pop("runtime_json", None) or "{}")
        except json.JSONDecodeError:
            data["runtime"] = {}
        data["profile_name"] = data["profile_name_snapshot"]
        data["profile_model"] = data["profile_model_snapshot"]
        data["profile_revision"] = data["profile_revision_snapshot"]
        data["reference_method"] = data["reference_method_snapshot"]

        data["inventory_items"] = [
            {
                **dict(r),
                "is_included": bool(r["is_included"]),
                "is_configured": bool(r["is_configured"]),
            }
            for r in comp_rows
        ]
        data["defects"] = [
            {
                "id": r["defect_id"],
                "class_id": r["class_id"],
                "class_name": r["class_name"],
                "confidence": r["confidence"],
                "x1": r["x1"],
                "y1": r["y1"],
                "x2": r["x2"],
                "y2": r["y2"],
                "center_x_pct": r["center_x_pct"],
                "center_y_pct": r["center_y_pct"],
            }
            for r in defect_rows
        ]
        data["detected_components"] = [
            {
                "detection_id": r["detection_id"],
                "id": r["detection_id"],
                "class_id": r["class_id"],
                "class_name": r["class_name"],
                "confidence": r["confidence"],
                "x1": r["x1"],
                "y1": r["y1"],
                "x2": r["x2"],
                "y2": r["y2"],
                "center_x_pct": r["center_x_pct"],
                "center_y_pct": r["center_y_pct"],
            }
            for r in raw_rows
        ]
        return data

    def list_inspections(
        self,
        search: str = "",
        status_filter: Optional[str] = None,
        profile_filter: Optional[str] = None,
        mode_filter: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 500,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []

        if search and search.strip():
            q = f"%{search.strip()}%"
            clauses.append(
                "(inspection_id LIKE ? OR profile_name_snapshot LIKE ? OR operator_name LIKE ? OR profile_revision_snapshot LIKE ?)"
            )
            params.extend([q, q, q, q])
        if status_filter and status_filter != "ALL":
            clauses.append("overall_status = ?")
            params.append(status_filter)
        if profile_filter and profile_filter != "ALL":
            clauses.append("profile_name_snapshot = ?")
            params.append(profile_filter)
        if mode_filter and mode_filter != "ALL":
            clauses.append("inspection_mode = ?")
            params.append(mode_filter)
        if date_from:
            clauses.append("substr(created_at, 1, 10) >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("substr(created_at, 1, 10) <= ?")
            params.append(date_to)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(int(limit))

        with self.db.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT inspection_id, created_at, profile_id,
                       profile_name_snapshot AS profile_name,
                       profile_revision_snapshot AS profile_revision,
                       operator_name, inspection_mode,
                       expected_total, detected_total, matched_total,
                       missing_total, verification_policy, defect_count,
                       avg_confidence, processing_time_sec,
                       component_status, circuit_status, overall_status,
                       images_correspondence_confirmed, verdict_reason
                FROM inspections
                {where_sql}
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def get_dashboard_summary(
        self,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        profile_filter: Optional[str] = None,
        mode_filter: Optional[str] = None,
        status_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        clauses = []
        params: List[Any] = []
        if date_from:
            clauses.append("substr(i.created_at, 1, 10) >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("substr(i.created_at, 1, 10) <= ?")
            params.append(date_to)
        if profile_filter and profile_filter != "ALL":
            if profile_filter == "Detection Only":
                clauses.append("i.profile_name_snapshot = ''")
            else:
                clauses.append("i.profile_name_snapshot = ?")
                params.append(profile_filter)
        if mode_filter and mode_filter != "ALL":
            clauses.append("i.inspection_mode = ?")
            params.append(mode_filter)
        if status_filter and status_filter != "ALL":
            clauses.append("i.overall_status = ?")
            params.append(status_filter)

        where_i = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        and_i = f"AND {' AND '.join(clauses)}" if clauses else ""

        with self.db.connection() as conn:
            total = conn.execute(f"SELECT COUNT(*) AS c FROM inspections i {where_i}", params).fetchone()["c"]
            status_rows = conn.execute(
                f"SELECT i.overall_status, COUNT(*) AS c FROM inspections i {where_i} GROUP BY i.overall_status",
                params,
            ).fetchall()
            counts = {r["overall_status"]: r["c"] for r in status_rows}

            legacy_count = conn.execute(
                f"SELECT COUNT(*) FROM inspections i {where_i} " +
                ("AND " if where_i else "WHERE ") + "i.verification_policy IS NULL", params
            ).fetchone()[0]
            trend_rows = conn.execute(
                f"""
                SELECT substr(i.created_at, 1, 10) AS date, i.overall_status, COUNT(*) AS count
                FROM inspections i
                {where_i}
                GROUP BY date, i.overall_status
                ORDER BY date ASC
                """,
                params,
            ).fetchall()

            missing_rows = conn.execute(
                f"""
                SELECT r.class_name, SUM(r.missing_qty) AS total_missing, COUNT(*) AS occurrences
                FROM inspection_component_results r
                JOIN inspections i ON i.inspection_id = r.inspection_id
                WHERE r.missing_qty > 0 {and_i}
                GROUP BY r.class_name
                ORDER BY total_missing DESC
                LIMIT 10
                """,
                params,
            ).fetchall()

            defect_rows = conn.execute(
                f"""
                SELECT d.class_name, COUNT(*) AS count
                FROM inspection_defects d
                JOIN inspections i ON i.inspection_id = d.inspection_id
                WHERE 1=1 {and_i}
                GROUP BY d.class_name
                ORDER BY count DESC
                LIMIT 10
                """,
                params,
            ).fetchall()

            pcb_rows = conn.execute(
                f"""
                SELECT
                    CASE WHEN i.profile_name_snapshot = '' THEN 'Detection Only'
                         ELSE i.profile_name_snapshot || ' (' || i.profile_revision_snapshot || ')' END AS pcb,
                    COUNT(*) AS total,
                    SUM(CASE WHEN i.overall_status = 'PASS' THEN 1 ELSE 0 END) AS passed,
                    SUM(CASE WHEN i.overall_status = 'FAIL' THEN 1 ELSE 0 END) AS failed,
                    SUM(CASE WHEN i.overall_status = 'REVIEW REQUIRED' THEN 1 ELSE 0 END) AS review_required,
                    SUM(CASE WHEN i.overall_status = 'INCOMPLETE' THEN 1 ELSE 0 END) AS incomplete,
                    SUM(CASE WHEN i.overall_status = 'ERROR' THEN 1 ELSE 0 END) AS errors,
                    SUM(CASE WHEN i.overall_status = 'DETECTION ONLY' THEN 1 ELSE 0 END) AS detection_only
                FROM inspections i
                {where_i}
                GROUP BY pcb
                ORDER BY total DESC
                """,
                params,
            ).fetchall()

        return {
            "total": total,
            "passed": counts.get("PASS", 0),
            "failed": counts.get("FAIL", 0),
            "review_required": counts.get("REVIEW REQUIRED", 0),
            "errors": counts.get("ERROR", 0),
            "incomplete": counts.get("INCOMPLETE", 0),
            "detection_only": counts.get("DETECTION ONLY", 0),
            "legacy_count": legacy_count,
            "status_counts": counts,
            "trends": [dict(r) for r in trend_rows],
            "top_missing": [dict(r) for r in missing_rows],
            "top_defects": [dict(r) for r in defect_rows],
            "by_pcb": [dict(r) for r in pcb_rows],
        }
