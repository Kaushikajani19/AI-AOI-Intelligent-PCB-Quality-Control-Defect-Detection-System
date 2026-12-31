import sys
from pathlib import Path

import streamlit as st

# Ensure project root is on sys.path for module resolution
PROJECT_ROOT = str(Path(__file__).resolve().parent.parent.parent)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.ai.model_manager import ModelManager
from src.app.components.sidebar import render_sidebar
from src.app.components.styles import inject_global_styles
from src.app.pages.analytics import render_analytics_page
from src.app.pages.dashboard import render_dashboard_page
from src.app.pages.history import render_history_page
from src.app.pages.new_inspection import render_new_inspection_page
from src.app.pages.pcb_profiles import render_pcb_profiles_page
from src.app.pages.reports import render_reports_page
from src.app.pages.settings import render_settings_page
from src.database.database_manager import DatabaseManager
from src.database.inspection_repository import InspectionRepository
from src.database.profile_repository import ProfileRepository
from src.utils.config_loader import ConfigLoader


@st.cache_resource
def _get_database_manager() -> DatabaseManager:
    return DatabaseManager()


def main() -> None:
    st.set_page_config(
        page_title="PCB AOI Suite — AI Quality Inspection",
        page_icon=":material/precision_manufacturing:",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_global_styles()

    config = ConfigLoader()
    db = _get_database_manager()
    profile_repo = ProfileRepository(db)
    inspection_repo = InspectionRepository(db)
    model_manager = ModelManager(db.get_setting("device", "Auto"))

    # Persistent operator defaults (SQLite overrides YAML defaults)
    default_conf = float(db.get_setting("default_confidence", str(config.get("inspection.confidence", 0.25))))
    default_iou = float(db.get_setting("default_iou", str(config.get("inspection.iou", 0.45))))
    default_operator = db.get_setting(
        "default_operator", str(config.get("dashboard.default_operator", "Operator_AOI_04"))
    )

    model_info = model_manager.get_component_model_info()
    db_stats = {
        "profiles": len(profile_repo.list_profiles(include_archived=False)),
        "inspections": inspection_repo.get_dashboard_summary()["total"],
    }

    page = render_sidebar(
        model_info=model_info,
        db_stats=db_stats,
        current_operator=default_operator,
    )

    previous_page = st.session_state.get("last_aoi_page")
    if previous_page == "PCB Profiles" and page != previous_page:
        for key in list(st.session_state):
            if key.startswith(("cr_", "ed_")):
                del st.session_state[key]
    if previous_page == "New Inspection" and page != previous_page:
        st.session_state["ni_confirm_epoch"] = st.session_state.get("ni_confirm_epoch", 0) + 1
    st.session_state["last_aoi_page"] = page

    if page == "Dashboard":
        render_dashboard_page(profile_repo=profile_repo, inspection_repo=inspection_repo)
    elif page == "PCB Profiles":
        render_pcb_profiles_page(
            profile_repo=profile_repo,
            model_manager=model_manager,
            default_operator=default_operator,
            default_conf=default_conf,
            default_iou=default_iou,
        )
    elif page == "New Inspection":
        render_new_inspection_page(
            profile_repo=profile_repo,
            inspection_repo=inspection_repo,
            model_manager=model_manager,
            default_operator=default_operator,
            default_conf=default_conf,
            default_iou=default_iou,
        )
    elif page == "Inspection History":
        render_history_page(inspection_repo=inspection_repo)
    elif page == "Analytics":
        render_analytics_page(inspection_repo=inspection_repo)
    elif page == "Reports":
        render_reports_page(inspection_repo=inspection_repo)
    elif page == "Settings":
        render_settings_page(db=db, config=config, model_manager=model_manager)


if __name__ == "__main__":
    main()
