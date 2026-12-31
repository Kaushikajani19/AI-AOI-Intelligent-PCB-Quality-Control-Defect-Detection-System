import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterator, Optional

from src.utils.logger import logger

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "pcb_aoi.db"
REFERENCE_IMAGES_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "reference_images"
INSPECTION_IMAGES_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "inspection_images"


def utc_now_iso() -> str:
    """Return local ISO-8601 timestamp string rounded to seconds."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class DatabaseManager:
    """
    Manages SQLite connections, schema initialization, transactions,
    and persistent application settings for the PCB AOI system.
    """

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize_schema()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a SQLite connection with foreign keys enabled and transaction handling."""
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize_schema(self) -> None:
        """Create all required tables and indexes if they do not already exist."""
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS pcb_profiles (
                    profile_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL COLLATE NOCASE,
                    model TEXT NOT NULL DEFAULT '',
                    revision TEXT NOT NULL COLLATE NOCASE,
                    description TEXT NOT NULL DEFAULT '',
                    reference_method TEXT NOT NULL CHECK(reference_method IN ('golden_image', 'manual')),
                    defect_model_name TEXT,
                    golden_image_path TEXT,
                    approval_status TEXT NOT NULL DEFAULT 'draft' CHECK(approval_status IN ('draft', 'approved', 'archived')),
                    approved_at TEXT,
                    approved_by TEXT,
                    is_archived INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(name, revision)
                );

                CREATE TABLE IF NOT EXISTS profile_components (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile_id TEXT NOT NULL,
                    class_name TEXT NOT NULL,
                    expected_qty INTEGER CHECK(expected_qty IS NULL OR expected_qty >= 0),
                    is_included INTEGER NOT NULL DEFAULT 1,
                    notes TEXT NOT NULL DEFAULT '',
                    UNIQUE(profile_id, class_name),
                    FOREIGN KEY (profile_id) REFERENCES pcb_profiles(profile_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS inspections (
                    inspection_id TEXT PRIMARY KEY,
                    run_fingerprint TEXT UNIQUE,
                    profile_id TEXT,
                    profile_name_snapshot TEXT NOT NULL DEFAULT '',
                    profile_model_snapshot TEXT NOT NULL DEFAULT '',
                    profile_revision_snapshot TEXT NOT NULL DEFAULT '',
                    reference_method_snapshot TEXT NOT NULL DEFAULT 'none',
                    operator_name TEXT NOT NULL DEFAULT '',
                    inspection_mode TEXT NOT NULL CHECK(inspection_mode IN ('component_only', 'circuit_only', 'combined')),
                    component_model_name TEXT,
                    component_model_path TEXT,
                    defect_model_name TEXT,
                    defect_model_path TEXT,
                    inference_device TEXT NOT NULL DEFAULT 'unknown',
                    confidence_threshold REAL NOT NULL,
                    iou_threshold REAL NOT NULL,
                    expected_total INTEGER,
                    detected_total INTEGER,
                    matched_total INTEGER,
                    missing_total INTEGER,
                    defect_count INTEGER,
                    avg_confidence REAL,
                    processing_time_sec REAL NOT NULL DEFAULT 0.0,
                    component_status TEXT NOT NULL,
                    circuit_status TEXT NOT NULL,
                    overall_status TEXT NOT NULL,
                    verdict_reason TEXT NOT NULL DEFAULT '',
                    comp_image_name TEXT,
                    circ_image_name TEXT,
                    comp_annotated_path TEXT,
                    circ_annotated_path TEXT,
                    reference_snapshot_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (profile_id) REFERENCES pcb_profiles(profile_id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS inspection_component_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inspection_id TEXT NOT NULL,
                    class_name TEXT NOT NULL,
                    expected_qty INTEGER,
                    detected_qty INTEGER NOT NULL DEFAULT 0,
                    matched_qty INTEGER NOT NULL DEFAULT 0,
                    missing_qty INTEGER NOT NULL DEFAULT 0,
                    is_included INTEGER NOT NULL DEFAULT 1,
                    is_configured INTEGER NOT NULL DEFAULT 1,
                    item_status TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (inspection_id) REFERENCES inspections(inspection_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS inspection_defects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inspection_id TEXT NOT NULL,
                    defect_id TEXT NOT NULL,
                    class_id INTEGER,
                    class_name TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    x1 REAL NOT NULL,
                    y1 REAL NOT NULL,
                    x2 REAL NOT NULL,
                    y2 REAL NOT NULL,
                    center_x_pct REAL NOT NULL,
                    center_y_pct REAL NOT NULL,
                    FOREIGN KEY (inspection_id) REFERENCES inspections(inspection_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS inspection_raw_detections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inspection_id TEXT NOT NULL,
                    detection_id TEXT NOT NULL,
                    class_id INTEGER,
                    class_name TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    x1 REAL NOT NULL,
                    y1 REAL NOT NULL,
                    x2 REAL NOT NULL,
                    y2 REAL NOT NULL,
                    center_x_pct REAL NOT NULL,
                    center_y_pct REAL NOT NULL,
                    FOREIGN KEY (inspection_id) REFERENCES inspections(inspection_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_profiles_name ON pcb_profiles(name);
                CREATE INDEX IF NOT EXISTS idx_profile_components_pid ON profile_components(profile_id);
                CREATE INDEX IF NOT EXISTS idx_inspections_created ON inspections(created_at);
                CREATE INDEX IF NOT EXISTS idx_inspections_profile ON inspections(profile_id);
                CREATE INDEX IF NOT EXISTS idx_inspections_status ON inspections(overall_status);
                CREATE INDEX IF NOT EXISTS idx_comp_results_iid ON inspection_component_results(inspection_id);
                CREATE INDEX IF NOT EXISTS idx_defects_iid ON inspection_defects(inspection_id);
                CREATE INDEX IF NOT EXISTS idx_raw_dets_iid ON inspection_raw_detections(inspection_id);
                """
            )
            # Backward-compatible V3 migrations (preserve all existing records!)
            existing_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(inspections)").fetchall()
            }
            # NULL preserves the unknown policy of every pre-migration record.
            if "runtime_json" not in existing_cols:
                conn.execute("ALTER TABLE inspections ADD COLUMN runtime_json TEXT")
            if "verification_policy" not in existing_cols:
                conn.execute("ALTER TABLE inspections ADD COLUMN verification_policy TEXT")
            if "images_correspondence_confirmed" not in existing_cols:
                conn.execute(
                    "ALTER TABLE inspections ADD COLUMN images_correspondence_confirmed INTEGER"
                )
        logger.info(f"SQLite database initialized at: {self.db_path}")

    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with self.connection() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        now = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, str(value), now),
            )

    def get_all_settings(self) -> Dict[str, str]:
        with self.connection() as conn:
            rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
            return {row["key"]: row["value"] for row in rows}
