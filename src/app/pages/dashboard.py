import html

import altair as alt
import pandas as pd
import streamlit as st

from src.app.components.metric_cards import (
    render_empty_state,
    render_kpi_card,
    render_page_header,
    status_badge_html,
)
from src.database.inspection_repository import InspectionRepository
from src.database.profile_repository import ProfileRepository

STATUS_DOMAIN = ["PASS", "FAIL", "REVIEW REQUIRED", "INCOMPLETE", "ERROR", "DETECTION ONLY"]
STATUS_RANGE = ["#16A34A", "#DC2626", "#D97706", "#64748B", "#BE185D", "#2563EB"]


def _int_axis(title: str) -> alt.Axis:
    return alt.Axis(title=title, tickMinStep=1, format="d", grid=True, labelAngle=0)


def render_dashboard_page(
    profile_repo: ProfileRepository,
    inspection_repo: InspectionRepository,
) -> None:
    render_page_header(
        "Dashboard",
        "Operational summary of recorded PCB inspections, status distribution, and top findings.",
    )

    summary = inspection_repo.get_dashboard_summary()
    profiles = profile_repo.list_profiles(include_archived=False)

    if summary["legacy_count"]:
        st.caption(f"Includes {summary['legacy_count']} legacy inspections with unrecorded policy. Original decisions retained.")

    # Row 1: Primary reconciled KPIs (Total + all persisted statuses reconcile exactly)
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Total Inspections", summary["total"], f"{len(profiles)} active profile(s)", "#2563EB")
    with k2:
        render_kpi_card("Passed", summary["passed"], "Met acceptance criteria", "#16A34A")
    with k3:
        render_kpi_card("Failed", summary["failed"], "Circuit defects detected", "#DC2626")
    with k4:
        render_kpi_card("Review Required", summary["review_required"], "Inventory discrepancy or zero found", "#D97706")

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

    # Row 2: Secondary status KPIs so Total == Passed + Failed + Review + Incomplete + Errors + Detection Only
    s1, s2, s3, s4 = st.columns(4)
    with s1:
        render_kpi_card("Incomplete", summary["incomplete"], "Missing channel or unconfirmed", "#64748B")
    with s2:
        render_kpi_card("Errors", summary["errors"], "Validation or model errors", "#BE185D")
    with s3:
        render_kpi_card("Detection Only", summary["detection_only"], "No approved reference profile", "#2563EB")
    with s4:
        reconciled = (
            summary["passed"]
            + summary["failed"]
            + summary["review_required"]
            + summary["incomplete"]
            + summary["errors"]
            + summary["detection_only"]
        )
        ok_match = reconciled == summary["total"]
        render_kpi_card(
            "Status Sum Check",
            f"{reconciled} / {summary['total']}",
            "Reconciled across all statuses" if ok_match else "Check persisted status values",
            "#16A34A" if ok_match else "#DC2626",
        )

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

    # Quick Actions
    qa1, qa2, qa3, _ = st.columns([1.3, 1.3, 1.3, 2.1])
    with qa1:
        if st.button(
            "Start New Inspection",
            type="primary",
            icon=":material/center_focus_strong:",
            use_container_width=True,
            key="dash_go_inspect",
        ):
            st.session_state["pending_nav_page"] = "New Inspection"
            st.rerun()
    with qa2:
        if st.button(
            "Register PCB Profile",
            icon=":material/memory:",
            use_container_width=True,
            key="dash_go_profiles",
        ):
            st.session_state["pending_nav_page"] = "PCB Profiles"
            st.rerun()
    with qa3:
        if st.button(
            "View History",
            icon=":material/history:",
            use_container_width=True,
            key="dash_go_history",
        ):
            st.session_state["pending_nav_page"] = "Inspection History"
            st.rerun()

    st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)

    if summary["total"] == 0:
        render_empty_state(
            "No Inspection Records Yet",
            "Create or approve a PCB profile in PCB Profiles, then run an inspection in New Inspection. "
            "Charts and metrics will populate automatically from completed inspections.",
        )
        return

    # Charts Row 1: Trend over time & Status distribution
    col_l, col_r = st.columns([1.35, 1])
    with col_l:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Inspection Trend</div>", unsafe_allow_html=True)
            if summary["trends"]:
                df_trend = pd.DataFrame(summary["trends"])
                unique_dates = df_trend["date"].nunique()
                bar_size = 44 if unique_dates <= 2 else (28 if unique_dates <= 6 else None)
                mark_kwargs = {"cornerRadiusTopLeft": 4, "cornerRadiusTopRight": 4}
                if bar_size is not None:
                    mark_kwargs["size"] = bar_size
                chart = (
                    alt.Chart(df_trend)
                    .mark_bar(**mark_kwargs)
                    .encode(
                        x=alt.X(
                            "date:N",
                            title="Date",
                            axis=alt.Axis(labelAngle=0, labelOverlap=True),
                        ),
                        y=alt.Y("count:Q", axis=_int_axis("Inspections"), scale=alt.Scale(domainMin=0)),
                        color=alt.Color(
                            "overall_status:N",
                            title="Status",
                            scale=alt.Scale(domain=STATUS_DOMAIN, range=STATUS_RANGE),
                            legend=alt.Legend(orient="bottom", columns=3, title=None, labelLimit=140),
                        ),
                        tooltip=[
                            alt.Tooltip("date:N", title="Date"),
                            alt.Tooltip("overall_status:N", title="Status"),
                            alt.Tooltip("count:Q", title="Inspections", format="d"),
                        ],
                    )
                    .properties(height=270)
                    .configure_view(strokeWidth=0)
                )
                st.altair_chart(chart, width="stretch")
            else:
                st.info("No trend data available yet.")

    with col_r:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Status Distribution</div>", unsafe_allow_html=True)
            df_status = pd.DataFrame(
                [{"Status": k, "Count": int(v)} for k, v in summary["status_counts"].items() if int(v) > 0]
            )
            if not df_status.empty:
                bar_status = (
                    alt.Chart(df_status)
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
                st.altair_chart(bar_status, width="stretch")
            else:
                st.info("No status records yet.")

    # Charts Row 2: Top missing classes & Top circuit defects
    col_m, col_d = st.columns(2)
    with col_m:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Most Frequently Missing Components</div>", unsafe_allow_html=True)
            if summary["top_missing"]:
                df_miss = pd.DataFrame(summary["top_missing"])
                bar_m = (
                    alt.Chart(df_miss)
                    .mark_bar(color="#D97706", cornerRadiusEnd=4, size=20)
                    .encode(
                        x=alt.X("total_missing:Q", axis=_int_axis("Suspected Missing Qty"), scale=alt.Scale(domainMin=0)),
                        y=alt.Y("class_name:N", sort="-x", title=None, axis=alt.Axis(labelAngle=0)),
                        tooltip=[
                            alt.Tooltip("class_name:N", title="Component"),
                            alt.Tooltip("total_missing:Q", title="Missing Qty", format="d"),
                            alt.Tooltip("occurrences:Q", title="Inspections", format="d"),
                        ],
                    )
                    .properties(height=230)
                    .configure_view(strokeWidth=0)
                )
                st.altair_chart(bar_m, width="stretch")
            else:
                st.info("No suspected missing components recorded.")

    with col_d:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Most Frequently Detected Circuit Defects</div>", unsafe_allow_html=True)
            if summary["top_defects"]:
                df_def = pd.DataFrame(summary["top_defects"])
                bar_d = (
                    alt.Chart(df_def)
                    .mark_bar(color="#DC2626", cornerRadiusEnd=4, size=20)
                    .encode(
                        x=alt.X("count:Q", axis=_int_axis("Detected Defects"), scale=alt.Scale(domainMin=0)),
                        y=alt.Y("class_name:N", sort="-x", title=None, axis=alt.Axis(labelAngle=0)),
                        tooltip=[
                            alt.Tooltip("class_name:N", title="Defect Class"),
                            alt.Tooltip("count:Q", title="Detections", format="d"),
                        ],
                    )
                    .properties(height=230)
                    .configure_view(strokeWidth=0)
                )
                st.altair_chart(bar_d, width="stretch")
            else:
                st.info("No circuit defects recorded.")

    # Recent inspections (DEF-04: responsive HTML table so every verdict badge stays untruncated)
    with st.container(border=True):
        st.markdown("<div class='aoi-section-title'>Recent Inspections</div>", unsafe_allow_html=True)
        recent = inspection_repo.list_inspections(limit=10)
        if recent:
            mode_short = {
                "component_only": "Component",
                "circuit_only": "Circuit",
                "combined": "Combined",
            }
            rows_html = []
            for r in recent:
                pcb_label = (
                    f"{r['profile_name']} ({r['profile_revision']})"
                    if r["profile_name"]
                    else "Detection Only"
                )
                miss_str = "—" if r["missing_total"] is None else str(r["missing_total"])
                def_str = "—" if r["defect_count"] is None else str(r["defect_count"])
                rows_html.append(
                    "<tr>"
                    f"<td class='aoi-col-id'>{html.escape(str(r['inspection_id']))}</td>"
                    f"<td class='aoi-col-time'>{html.escape(str(r['created_at'])[5:16])}</td>"
                    f"<td class='aoi-col-pcb'>{html.escape(pcb_label)}</td>"
                    f"<td>{html.escape(mode_short.get(r['inspection_mode'], r['inspection_mode']))}</td>"
                    f"<td class='aoi-col-num'>{html.escape(miss_str)}</td>"
                    f"<td class='aoi-col-num'>{html.escape(def_str)}</td>"
                    f"<td class='aoi-col-status'>{status_badge_html(r['overall_status'])}</td>"
                    "</tr>"
                )
            table_html = (
                "<div class='aoi-table-wrap'><table class='aoi-table'>"
                "<thead><tr>"
                "<th>Inspection ID</th><th>Time</th><th>PCB Profile</th><th>Mode</th>"
                "<th class='aoi-col-num'>Miss</th><th class='aoi-col-num'>Def</th><th>Status</th>"
                "</tr></thead>"
                f"<tbody>{''.join(rows_html)}</tbody>"
                "</table></div>"
            )
            st.markdown(table_html, unsafe_allow_html=True)

    st.caption("Operational statistics reflect completed inspection records, not AI model validation accuracy.")
