import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\PCB\PCB_AOI")

# Isolated temporary database & image directories (zero edits to production code/data!)
AUDIT_ROOT = Path(r"C:\Users\Legion\.gemini\antigravity\brain\7f96e86c-954c-4807-acc7-1fe580465706\scratch\audit_db_env")
AUDIT_ROOT.mkdir(parents=True, exist_ok=True)
AUDIT_DB = AUDIT_ROOT / "audit_pcb_aoi.db"
AUDIT_REFS = AUDIT_ROOT / "reference_images"
AUDIT_INSPS = AUDIT_ROOT / "inspection_images"
AUDIT_REFS.mkdir(parents=True, exist_ok=True)
AUDIT_INSPS.mkdir(parents=True, exist_ok=True)

import src.database.database_manager as dm
import src.database.profile_repository as pr
import src.database.inspection_repository as ir

dm.DEFAULT_DB_PATH = AUDIT_DB
dm.REFERENCE_IMAGES_DIR = AUDIT_REFS
dm.INSPECTION_IMAGES_DIR = AUDIT_INSPS
pr.REFERENCE_IMAGES_DIR = AUDIT_REFS
ir.INSPECTION_IMAGES_DIR = AUDIT_INSPS

from src.app import main as app_main

if __name__ == "__main__":
    app_main.main()
