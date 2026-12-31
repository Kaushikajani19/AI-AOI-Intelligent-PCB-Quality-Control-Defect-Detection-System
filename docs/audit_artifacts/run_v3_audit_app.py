import os
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP_ROOT))

# Isolated project-local temporary database & image directories (never touches prod DB or C:\)
AUDIT_ROOT = Path(os.environ["AOI_AUDIT"])
AUDIT_ROOT.mkdir(parents=True, exist_ok=True)
AUDIT_DB = AUDIT_ROOT / "v3_audit_pcb_aoi.db"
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
