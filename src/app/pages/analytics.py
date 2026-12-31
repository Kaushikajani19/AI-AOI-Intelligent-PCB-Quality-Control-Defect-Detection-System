from datetime import date, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from src.app.components.metric_cards import render_empty_state, render_kpi_card, render_page_header
from src.database.inspection_repository import InspectionRepository
from src.utils.constants import (
    ALL_INSPECTION_STATUSES,
    INSPECTION_MODE_LABELS,
    MODE_CIRCUIT_ONLY,
    MODE_COMBINED,
    MODE_COMPONENT_ONLY,
)

STATUS_DOMAIN = ["PASS", "FAIL", "REVIEW REQUIRED", "INCOMPLETE", "ERROR", "DETECTION ONLY"]
STATUS_RANGE = ["#16A34A", "#DC2626", "#D97706", "#64748B", "#BE185D", "#2563EB"]


def _int_axis(title: str) -> alt.Axis:
    return alt.Axis(title=title, tickMinStep=1, format="d", grid=True, labelAngle=0)


def render_analytics_page(inspection_repo: InspectionRepository) -> None:
    render_page_header(
        "Analytics",
        "Operational trends and discrepancy distributions across recorded PCB inspections.",
    )

    st.info(
        "Charts reflect operational inspection statistics (counts, shortages, and detected defects) — "
        "not AI model validation metrics such as mAP, precision, or recall."
    )

    all_rows = inspection_repo.list_inspections(limit=1000)
    if not all_rows:
        render_empty_state(
            "No Analytics Data Available",
            "Run inspections in New Inspection to populate operational analytics charts.",
        )
        return

    profile_names = sorted({r["profile_name"] if r["profile_name"] else "Detection Only" for r in all_rows})
    mode_options = ["ALL", MODE_COMBINED, MODE_COMPONENT_ONLY, MODE_CIRCUIT_ONLY]

    # Interactive filters reflected in EVERY chart below
    with st.container(border=True):
        f1, f2, f3, f4, f5 = st.columns([1.0, 1.0, 1.3, 1.3, 1.1])
        with f1:
            d_from = st.date_input("From Date", value=date.today() - timedelta(days=365), key="an_from")
        with f2:
            d_to = st.date_input("To Date", value=date.today() + timedelta(days=1), key="an_to")
        with f3:
            p_flt = st.selectbox("PCB Profile", ["ALL"] + profile_names, key="an_profile")
        with f4:
            m_flt = st.selectbox(
                "Inspection Mode",
                options=mode_options,
                format_func=lambda k: "All Modes" if k == "ALL" else INSPECTION_MODE_LABELS[k],
                key="an_mode",
            )
        with f5:
            s_flt = st.selectbox("Status", ["ALL"] + ALL_INSPECTION_STATUSES, key="an_status")

    summary = inspection_repo.get_dashboard_summary(
        date_from=d_from.isoformat() if d_from else None,
        date_to=d_to.isoformat() if d_to else None,
        profile_filter=p_flt,
        mode_filter=m_flt,
        status_filter=s_flt,
    )

    if summary["total"] == 0:
        st.info("No inspections matched the selected analytics filters.")
        return

    # Quick summary row
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Filtered Runs", summary["total"], "Matching records", "#2563EB")
    with k2:
        render_kpi_card("Passed", summary["passed"], "Board/channel pass", "#16A34A")
    with k3:
        render_kpi_card("Failed", summary["failed"], "Defects detected", "#DC2626")
    with k4:
        render_kpi_card("Review / Incomplete", summary["review_required"] + summary["incomplete"], "Requires follow-up", "#D97706")

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

    if summary["legacy_count"]:
        st.caption(f"Includes {summary['legacy_count']} legacy inspections with unrecorded policy. Original decisions retained.")

    # Row 1: Volume over time & Status distribution
    c1, c2 = st.columns([1.35, 1])
    with c1:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Inspection Volume Over Time</div>", unsafe_allow_html=True)
            if summary["trends"]:
                df_t = pd.DataFrame(summary["trends"])
                df_vol = df_t.groupby("date", as_index=False)["count"].sum()
                if len(df_vol) == 1:
                    chart_vol = (
                        alt.Chart(df_vol)
                        .mark_bar(color="#2563EB", size=48, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                        .encode(
                            x=alt.X("date:N", title="Date", axis=alt.Axis(labelAngle=0)),
                            y=alt.Y("count:Q", axis=_int_axis("Inspections"), scale=alt.Scale(domainMin=0)),
                            tooltip=[
                                alt.Tooltip("date:N", title="Date"),
                                alt.Tooltip("count:Q", title="Inspections", format="d"),
                            ],
                        )
                        .properties(height=270)
                        .configure_view(strokeWidth=0)
                    )
                else:
                    chart_vol = (
                        alt.Chart(df_vol)
                        .mark_line(point=True, color="#2563EB", strokeWidth=2.5)
                        .encode(
                            x=alt.X("date:N", title="Date", axis=alt.Axis(labelAngle=0, labelOverlap=True)),
                            y=alt.Y("count:Q", axis=_int_axis("Inspections"), scale=alt.Scale(domainMin=0)),
                            tooltip=[
                                alt.Tooltip("date:N", title="Date"),
                                alt.Tooltip("count:Q", title="Inspections", format="d"),
                            ],
                        )
                        .properties(height=270)
                        .configure_view(strokeWidth=0)
                    )
                st.altair_chart(chart_vol, width="stretch")

    with c2:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Status Distribution</div>", unsafe_allow_html=True)
            df_st = pd.DataFrame([{"Status": k, "Count": int(v)} for k, v in summary["status_counts"].items() if int(v) > 0])
            if not df_st.empty:
                chart_st = (
                    alt.Chart(df_st)
                    .mark_bar(cornerRadiusEnd=4, size=24)
                    .encode(
                        x=alt.X("Count:Q", axis=_int_axis("Inspections"), scale=alt.Scale(domainMin=0)),
                        y=alt.Y("Status:N", sort="-x", title=None, axis=alt.Axis(labelAngle=0)),
                        color=alt.Color(
                            "Status:N",
                            legend=None,
                            scale=alt.Scale(domain=STATUS_DOMAIN, range=STATUS_RANGE),
                        ),
                        tooltip=[
                            alt.Tooltip("Status:N", title="Status"),
                            alt.Tooltip("Count:Q", title="Inspections", format="d"),
                        ],
                    )
                    .properties(height=270)
                    .configure_view(strokeWidth=0)
                )
                st.altair_chart(chart_st, width="stretch")

    # Row 2: Shortages and circuit findings
    c3, c4 = st.columns(2)
    with c3:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Suspected Missing Component Frequency</div>", unsafe_allow_html=True)
            if summary["top_missing"]:
                df_miss = pd.DataFrame(summary["top_missing"])
                st.altair_chart(
                    alt.Chart(df_miss)
                    .mark_bar(color="#D97706", cornerRadiusEnd=4, size=20)
                    .encode(
                        x=alt.X("total_missing:Q", axis=_int_axis("Total Missing Qty"), scale=alt.Scale(domainMin=0)),
                        y=alt.Y("class_name:N", sort="-x", title=None, axis=alt.Axis(labelAngle=0)),
                        tooltip=[
                            alt.Tooltip("class_name:N", title="Component"),
                            alt.Tooltip("total_missing:Q", title="Missing Qty", format="d"),
                            alt.Tooltip("occurrences:Q", title="Inspections", format="d"),
                        ],
                    )
                    .properties(height=240)
                    .configure_view(strokeWidth=0),
                    width="stretch",
                )
            else:
                st.info("No suspected missing components in the filtered range.")

    with c4:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Circuit Defect Distribution</div>", unsafe_allow_html=True)
            if summary["top_defects"]:
                df_def = pd.DataFrame(summary["top_defects"])
                st.altair_chart(
                    alt.Chart(df_def)
                    .mark_bar(color="#991B1B", cornerRadiusEnd=4, size=22)
                    .encode(
                        x=alt.X("count:Q", axis=_int_axis("Detected Defects"), scale=alt.Scale(domainMin=0)),
                        y=alt.Y("class_name:N", sort="-x", title=None, axis=alt.Axis(labelAngle=0)),
                        tooltip=[
                            alt.Tooltip("class_name:N", title="Defect Class"),
                            alt.Tooltip("count:Q", title="Detections", format="d"),
                        ],
                    )
                    .properties(height=240)
                    .configure_view(strokeWidth=0),
                    width="stretch",
                )
            else:
                st.info("No circuit defects in the filtered range.")

    with st.container(border=True):
        st.markdown("<div class='aoi-section-title'>PCB-Wise Statistics</div>", unsafe_allow_html=True)
        if summary["by_pcb"]:
            df_pcb = pd.DataFrame(summary["by_pcb"]).rename(
                columns={
                    "pcb": "PCB Profile",
                    "total": "Total",
                    "passed": "Pass",
                    "failed": "Fail",
                    "review_required": "Review",
                    "incomplete": "Incomplete",
                    "errors": "Errors",
                    "detection_only": "Detect Only",
                }
            )
            st.dataframe(df_pcb, width="stretch", hide_index=True)
        else:
            st.info("No PCB-wise statistics available.")
