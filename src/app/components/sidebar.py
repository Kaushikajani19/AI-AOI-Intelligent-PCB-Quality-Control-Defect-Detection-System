import html
from typing import Any, Dict, List, Tuple

import streamlit as st

from src.utils.constants import APP_VERSION

NAV_GROUPS: List[Tuple[str, List[Tuple[str, str]]]] = [
    ("OVERVIEW", [("Dashboard", ":material/dashboard:")]),
    (
        "WORKSPACE",
        [
            ("PCB Profiles", ":material/memory:"),
            ("New Inspection", ":material/center_focus_strong:"),
            ("Inspection History", ":material/history:"),
        ],
    ),
    (
        "INSIGHTS",
        [
            ("Analytics", ":material/analytics:"),
            ("Reports", ":material/description:"),
        ],
    ),
    ("SYSTEM", [("Settings", ":material/settings:")]),
]

NAV_PAGES: List[str] = [label for _, items in NAV_GROUPS for label, _ in items]


def render_sidebar(
    model_info: Dict[str, Any],
    db_stats: Dict[str, Any],
    current_operator: str = "Operator",
) -> str:
    """Render grouped V3 navigation sidebar with Material icons and no radio circles."""
    with st.sidebar:
        st.markdown(
            """
            <div class="aoi-brand">
                <p class="aoi-brand-title">PCB AOI SUITE</p>
                <p class="aoi-brand-sub">AI Quality Inspection System</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if "nav_page" not in st.session_state or st.session_state["nav_page"] not in NAV_PAGES:
            st.session_state["nav_page"] = "New Inspection"

        # Support programmatic page jumps (quick-action buttons)
        if "pending_nav_page" in st.session_state:
            target = st.session_state.pop("pending_nav_page")
            if target in NAV_PAGES:
                st.session_state["nav_page"] = target

        active_page = st.session_state["nav_page"]

        for group_name, items in NAV_GROUPS:
            st.markdown(f"<div class='aoi-nav-group'>{html.escape(group_name)}</div>", unsafe_allow_html=True)
            for label, icon_name in items:
                is_active = active_page == label
                btn_key = f"nav_btn_{label.lower().replace(' ', '_')}"
                if st.button(
                    label,
                    key=btn_key,
                    icon=icon_name,
                    type="primary" if is_active else "secondary",
                    use_container_width=True,
                ):
                    if not is_active:
                        st.session_state["nav_page"] = label
                        st.rerun()

        comp_exists = bool(model_info.get("exists", False))
        dot_color = "#16A34A" if comp_exists else "#DC2626"
        comp_state = "Ready" if comp_exists else "Weights Missing"
        if model_info.get("loaded"):
            comp_state += f" ({model_info.get('class_count', 0)} classes)"

        st.markdown(
            f"""
            <div class="aoi-sidebar-footer">
                <div><span class="aoi-sidebar-dot" style="background:{dot_color};"></span><strong style="color:#FFFFFF;">Component Model:</strong> {html.escape(comp_state)}</div>
                <div style="margin-top:4px;"><strong style="color:#FFFFFF;">Operator:</strong> {html.escape(str(current_operator))}</div>
                <div style="margin-top:4px;display:flex;justify-content:space-between;color:#94A3B8;">
                    <span>Profiles: {int(db_stats.get('profiles', 0))}</span>
                    <span>Runs: {int(db_stats.get('inspections', 0))}</span>
                </div>
                <div style="margin-top:6px;padding-top:6px;border-top:1px solid #24324B;font-size:0.71rem;color:#64748B;">
                    Version {html.escape(APP_VERSION)}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return st.session_state["nav_page"]
