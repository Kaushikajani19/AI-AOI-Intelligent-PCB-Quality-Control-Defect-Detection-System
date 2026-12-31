from typing import Any, Dict, List

import pandas as pd
import streamlit as st


def render_inventory_comparison_table(
    items: List[Dict[str, Any]],
    key_prefix: str = "inv",
    show_filter: bool = True,
) -> None:
    """Render class-wise inventory comparison table with clean filter controls and semantic colours."""
    if not items:
        st.info("No component inventory entries to display.")
        return

    filter_choice = "All"
    if show_filter:
        filter_choice = st.selectbox(
            "Filter inventory results",
            ["All", "Requirement Met", "Missing", "No Minimum", "Excluded", "Unconfigured"],
            key=f"{key_prefix}_filter",
        )
    filtered = [it for it in items if filter_choice == "All" or
                it.get("item_status", "").upper() == filter_choice.upper()]
    if not filtered:
        st.info(f"No classes match filter '{filter_choice}'.")
        return

    rows = []
    for it in filtered:
        exp = it.get("expected_qty")
        rows.append(
            {
                "Component": it.get("class_name", ""),
                "Expected": "—" if exp is None else str(exp),
                "Detected": int(it.get("detected_qty", 0)),
                "Suspected Missing": int(it.get("missing_qty", 0)),
                "Status": str(it.get("item_status", "")).replace("_", " ").title(),
            }
        )

    df = pd.DataFrame(rows)

    def _style_status(val: str) -> str:
        v = str(val).upper()
        if v == "REQUIREMENT MET":
            return "background-color: #ECFDF5; color: #15803D; font-weight: 600;"
        if v == "MISSING":
            return "background-color: #FFFBEB; color: #B45309; font-weight: 600;"
        if v == "NO MINIMUM":
            return "background-color: #F1F5F9; color: #475569; font-weight: 600;"
        if v in ("UNCONFIGURED", "DETECTION ONLY"):
            return "background-color: #EFF6FF; color: #1D4ED8; font-weight: 600;"
        if v == "EXCLUDED":
            return "background-color: #F1F5F9; color: #64748B;"
        return ""

    styled = df.style.map(_style_status, subset=["Status"])
    height = min(460, max(180, (len(df) + 1) * 36 + 10))
    st.dataframe(styled, width="stretch", hide_index=True, height=height)


def render_circuit_defects_table(defects: List[Dict[str, Any]]) -> None:
    """Render genuine circuit defect detections with real class IDs and bounding boxes."""
    if not defects:
        st.info("No circuit defects detected.")
        return

    rows = []
    for idx, d in enumerate(defects, start=1):
        bbox = (
            f"({float(d.get('x1', 0.0)):.1f}, {float(d.get('y1', 0.0)):.1f}, "
            f"{float(d.get('x2', 0.0)):.1f}, {float(d.get('y2', 0.0)):.1f})"
        )
        rows.append(
            {
                "Defect ID": d.get("id", f"DEF_{idx:02d}"),
                "Class ID": int(d.get("class_id", -1)),
                "Defect Class": d.get("class_name", "unknown"),
                "Confidence": f"{float(d.get('confidence', 0.0)) * 100.0:.1f}%",
                "Bounding Box (x1, y1, x2, y2)": bbox,
            }
        )

    df = pd.DataFrame(rows)
    height = min(380, max(160, (len(df) + 1) * 36 + 10))
    st.dataframe(df, width="stretch", hide_index=True, height=height)
