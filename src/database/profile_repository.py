from src.inspection.inventory_checker import is_required
import shutil
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.database.database_manager import DatabaseManager, REFERENCE_IMAGES_DIR, utc_now_iso
from src.utils.logger import logger


def _normalize_component_entries(components: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Validate and normalize profile component entries.
    Differentiates:
      - expected_qty is None -> not configured
      - expected_qty == 0    -> explicitly expected zero
      - expected_qty > 0     -> expected positive integer
      - is_included == False -> excluded from inspection
    """
    seen = set()
    normalized: List[Dict[str, Any]] = []
    for entry in components:
        class_name = str(entry.get("class_name", "")).strip()
        if not class_name:
            raise ValueError("Component class_name cannot be empty.")
        if class_name in seen:
            raise ValueError(f"Duplicate component class '{class_name}' in profile.")
        seen.add(class_name)

        raw_qty = entry.get("expected_qty", None)
        if raw_qty is None or (isinstance(raw_qty, str) and raw_qty.strip() == ""):
            expected_qty: Optional[int] = None
        else:
            if isinstance(raw_qty, bool):
                raise ValueError(f"Invalid quantity for '{class_name}': boolean is not allowed.")
            try:
                float_val = float(raw_qty)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Quantity for '{class_name}' must be a non-negative integer.") from exc
            if not float_val.is_integer():
                raise ValueError(f"Quantity for '{class_name}' must be an integer, got {raw_qty}.")
            expected_qty = int(float_val)
            if expected_qty < 0:
                raise ValueError(f"Quantity for '{class_name}' cannot be negative ({expected_qty}).")

        is_included = bool(entry.get("is_included", True))
        notes = str(entry.get("notes", "") or "").strip()

        normalized.append(
            {
                "class_name": class_name,
                "expected_qty": expected_qty,
                "is_included": is_included,
                "notes": notes,
            }
        )
    return normalized


class ProfileRepository:
    """Repository for persistent CRUD operations on PCB inventory profiles."""

    def __init__(self, db_manager: DatabaseManager, reference_images_dir: Optional[Path] = None):
        self.db = db_manager
        self.reference_images_dir = Path(reference_images_dir) if reference_images_dir else REFERENCE_IMAGES_DIR
        self.reference_images_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _generate_profile_id() -> str:
        return f"PRF-{uuid.uuid4().hex[:8].upper()}"

    def save_reference_image(self, profile_id: str, image_bytes: bytes, original_filename: str) -> str:
        """Persist an uploaded golden reference image under data/reference_images/."""
        suffix = Path(original_filename).suffix.lower() or ".png"
        if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
            suffix = ".png"
        target_path = self.reference_images_dir / f"{profile_id}{suffix}"
        target_path.write_bytes(image_bytes)
        return str(target_path)

    def create_profile(
        self,
        name: str,
        revision: str,
        reference_method: str,
        components: List[Dict[str, Any]],
        model: str = "",
        description: str = "",
        defect_model_name: Optional[str] = None,
        golden_image_path: Optional[str] = None,
        golden_image_bytes: Optional[bytes] = None,
        golden_image_filename: Optional[str] = None,
        approved: bool = False,
        approved_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        name_clean = str(name or "").strip()
        rev_clean = str(revision or "").strip()
        if not name_clean:
            raise ValueError("PCB profile name is required.")
        if not rev_clean:
            raise ValueError("PCB profile revision is required.")
        if reference_method not in ("golden_image", "manual"):
            raise ValueError("reference_method must be 'golden_image' or 'manual'.")

        norm_components = _normalize_component_entries(components)
        configured_included = [
            c for c in norm_components if is_required(c)
        ]
        if approved and len(configured_included) == 0:
            raise ValueError("Cannot approve a profile without at least one included class with a positive minimum.")

        profile_id = self._generate_profile_id()
        now = utc_now_iso()
        approval_status = "approved" if approved else "draft"
        approved_at = now if approved else None

        saved_img_path = golden_image_path
        if golden_image_bytes and golden_image_filename:
            saved_img_path = self.save_reference_image(profile_id, golden_image_bytes, golden_image_filename)

        try:
            with self.db.connection() as conn:
                conn.execute(
                    """
                    INSERT INTO pcb_profiles (
                        profile_id, name, model, revision, description, reference_method,
                        defect_model_name, golden_image_path, approval_status,
                        approved_at, approved_by, is_archived, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        profile_id,
                        name_clean,
                        str(model or "").strip(),
                        rev_clean,
                        str(description or "").strip(),
                        reference_method,
                        defect_model_name or None,
                        saved_img_path,
                        approval_status,
                        approved_at,
                        approved_by if approved else None,
                        now,
                        now,
                    ),
                )
                conn.executemany(
                    """
                    INSERT INTO profile_components (profile_id, class_name, expected_qty, is_included, notes)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            profile_id,
                            c["class_name"],
                            c["expected_qty"],
                            1 if c["is_included"] else 0,
                            c["notes"],
                        )
                        for c in norm_components
                    ],
                )
        except sqlite3.IntegrityError as exc:
            # Remove orphaned image if insert failed
            if golden_image_bytes and saved_img_path and Path(saved_img_path).exists():
                Path(saved_img_path).unlink(missing_ok=True)
            raise ValueError(
                f"A PCB profile named '{name_clean}' with revision '{rev_clean}' already exists."
            ) from exc

        logger.info(
            f"Created PCB profile {profile_id}: '{name_clean}' ({rev_clean}) "
            f"[{reference_method}, {approval_status}]"
        )
        return self.get_profile(profile_id)  # type: ignore[return-value]

    def get_profile(self, profile_id: str) -> Optional[Dict[str, Any]]:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM pcb_profiles WHERE profile_id = ?", (profile_id,)
            ).fetchone()
            if not row:
                return None
            comp_rows = conn.execute(
                """
                SELECT class_name, expected_qty, is_included, notes
                FROM profile_components
                WHERE profile_id = ?
                ORDER BY class_name ASC
                """,
                (profile_id,),
            ).fetchall()

        profile = dict(row)
        profile["is_archived"] = bool(profile["is_archived"])
        components = [
            {
                "class_name": r["class_name"],
                "expected_qty": r["expected_qty"],
                "is_included": bool(r["is_included"]),
                "notes": r["notes"],
            }
            for r in comp_rows
        ]
        profile["components"] = components
        profile["expected_total"] = sum(
            c["expected_qty"] for c in components if is_required(c)
        )
        profile["configured_class_count"] = sum(
            1 for c in components if is_required(c)
        )
        profile["excluded_class_count"] = sum(1 for c in components if not c["is_included"])
        profile["unconfigured_class_count"] = sum(
            1 for c in components if c["is_included"] and c["expected_qty"] is None
        )
        return profile

    def list_profiles(
        self,
        search: str = "",
        approval_status: Optional[str] = None,
        reference_method: Optional[str] = None,
        include_archived: bool = False,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []

        if not include_archived:
            clauses.append("is_archived = 0")
        if approval_status and approval_status != "all":
            clauses.append("approval_status = ?")
            params.append(approval_status)
        if reference_method and reference_method != "all":
            clauses.append("reference_method = ?")
            params.append(reference_method)
        if search and search.strip():
            like_q = f"%{search.strip()}%"
            clauses.append("(name LIKE ? OR model LIKE ? OR revision LIKE ? OR description LIKE ?)")
            params.extend([like_q, like_q, like_q, like_q])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT profile_id FROM pcb_profiles {where_sql} ORDER BY updated_at DESC, name ASC",
                params,
            ).fetchall()

        profiles: List[Dict[str, Any]] = []
        for r in rows:
            p = self.get_profile(r["profile_id"])
            if p:
                profiles.append(p)
        return profiles

    def update_profile(
        self,
        profile_id: str,
        name: Optional[str] = None,
        model: Optional[str] = None,
        revision: Optional[str] = None,
        description: Optional[str] = None,
        defect_model_name: Optional[str] = None,
        update_defect_model: bool = False,
        components: Optional[List[Dict[str, Any]]] = None,
        approved: Optional[bool] = None,
        approved_by: Optional[str] = None,
        golden_image_bytes: Optional[bytes] = None,
        golden_image_filename: Optional[str] = None,
    ) -> Dict[str, Any]:
        existing = self.get_profile(profile_id)
        if not existing:
            raise KeyError(f"Profile '{profile_id}' not found.")

        new_name = str(name).strip() if name is not None else existing["name"]
        new_model = str(model).strip() if model is not None else existing["model"]
        new_rev = str(revision).strip() if revision is not None else existing["revision"]
        new_desc = str(description).strip() if description is not None else existing["description"]
        new_defect_model = (defect_model_name or None) if update_defect_model else existing["defect_model_name"]

        if not new_name:
            raise ValueError("PCB profile name cannot be empty.")
        if not new_rev:
            raise ValueError("PCB profile revision cannot be empty.")

        norm_components = (
            _normalize_component_entries(components) if components is not None else existing["components"]
        )

        if approved is None and (components is not None or golden_image_bytes is not None
                                 or (new_name, new_model, new_rev) != (existing["name"], existing["model"], existing["revision"])):
            approved = False
        if approved is True:
            configured_included = [
                c for c in norm_components if is_required(c)
            ]
            if not configured_included:
                raise ValueError("Cannot approve a profile without at least one included class with a positive minimum.")
            new_status = "approved"
            new_approved_at = utc_now_iso()
            new_approved_by = approved_by or existing.get("approved_by")
        elif approved is False:
            new_status = "draft"
            new_approved_at = None
            new_approved_by = None
        else:
            new_status = existing["approval_status"]
            new_approved_at = existing["approved_at"]
            new_approved_by = existing["approved_by"]

        new_img_path = existing["golden_image_path"]
        if golden_image_bytes and golden_image_filename:
            new_img_path = self.save_reference_image(profile_id, golden_image_bytes, golden_image_filename)

        now = utc_now_iso()
        try:
            with self.db.connection() as conn:
                conn.execute(
                    """
                    UPDATE pcb_profiles
                    SET name = ?, model = ?, revision = ?, description = ?,
                        defect_model_name = ?, golden_image_path = ?,
                        approval_status = ?, approved_at = ?, approved_by = ?,
                        updated_at = ?
                    WHERE profile_id = ?
                    """,
                    (
                        new_name,
                        new_model,
                        new_rev,
                        new_desc,
                        new_defect_model,
                        new_img_path,
                        new_status,
                        new_approved_at,
                        new_approved_by,
                        now,
                        profile_id,
                    ),
                )
                if components is not None:
                    conn.execute("DELETE FROM profile_components WHERE profile_id = ?", (profile_id,))
                    conn.executemany(
                        """
                        INSERT INTO profile_components (profile_id, class_name, expected_qty, is_included, notes)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                profile_id,
                                c["class_name"],
                                c["expected_qty"],
                                1 if c["is_included"] else 0,
                                c["notes"],
                            )
                            for c in norm_components
                        ],
                    )
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                f"Another PCB profile named '{new_name}' with revision '{new_rev}' already exists."
            ) from exc

        logger.info(f"Updated PCB profile {profile_id}: '{new_name}' ({new_rev}) [{new_status}]")
        return self.get_profile(profile_id)  # type: ignore[return-value]

    def duplicate_profile(self, source_profile_id: str, new_revision: str, new_name: Optional[str] = None) -> Dict[str, Any]:
        src = self.get_profile(source_profile_id)
        if not src:
            raise KeyError(f"Profile '{source_profile_id}' not found.")

        copied_img_path = None
        if src.get("golden_image_path") and Path(src["golden_image_path"]).exists():
            src_img = Path(src["golden_image_path"])
            tmp_bytes = src_img.read_bytes()
            return self.create_profile(
                name=new_name or src["name"],
                model=src["model"],
                revision=new_revision,
                description=src["description"],
                reference_method=src["reference_method"],
                defect_model_name=src["defect_model_name"],
                components=src["components"],
                golden_image_bytes=tmp_bytes,
                golden_image_filename=src_img.name,
                approved=False,
                approved_by=None,
            )

        return self.create_profile(
            name=new_name or src["name"],
            model=src["model"],
            revision=new_revision,
            description=src["description"],
            reference_method=src["reference_method"],
            defect_model_name=src["defect_model_name"],
            components=src["components"],
            golden_image_path=copied_img_path,
            approved=False,
            approved_by=None,
        )

    def archive_profile(self, profile_id: str, archived: bool = True) -> None:
        now = utc_now_iso()
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT approval_status FROM pcb_profiles WHERE profile_id = ?", (profile_id,)
            ).fetchone()
            if not row:
                raise KeyError(f"Profile '{profile_id}' not found.")
            new_status = "archived" if archived else ("draft" if row["approval_status"] == "archived" else row["approval_status"])
            conn.execute(
                """
                UPDATE pcb_profiles
                SET is_archived = ?, approval_status = ?, updated_at = ?
                WHERE profile_id = ?
                """,
                (1 if archived else 0, new_status, now, profile_id),
            )
        logger.info(f"{'Archived' if archived else 'Restored'} PCB profile {profile_id}")

    def delete_profile(self, profile_id: str) -> None:
        """
        Permanently delete a profile. Historical inspections are preserved
        because inspections.profile_id is ON DELETE SET NULL and stores snapshots.
        """
        existing = self.get_profile(profile_id)
        if not existing:
            raise KeyError(f"Profile '{profile_id}' not found.")

        with self.db.connection() as conn:
            conn.execute("DELETE FROM pcb_profiles WHERE profile_id = ?", (profile_id,))

        img_path = existing.get("golden_image_path")
        if img_path and Path(img_path).exists():
            try:
                Path(img_path).unlink(missing_ok=True)
            except Exception as exc:
                logger.warning(f"Could not delete reference image {img_path}: {exc}")

        logger.info(f"Deleted PCB profile {profile_id} (historical inspection snapshots preserved).")
