from datetime import date, timedelta
import html

import pandas as pd
import streamlit as st

from src.app.components.image_viewer import load_image_from_path, render_image_panel
from src.app.components.inventory_table import (
    render_circuit_defects_table,
    render_inventory_comparison_table,
)
from src.app.components.metric_cards import (
    render_empty_state,
    render_page_header,
    render_verdict_banner,
)
from src.database.inspection_repository import InspectionRepository
from src.utils.constants import (
    ALL_INSPECTION_STATUSES,
    INSPECTION_MODE_LABELS,
    MODE_CIRCUIT_ONLY,
    MODE_COMBINED,
    MODE_COMPONENT_ONLY,
)
from src.utils.report_exporter import ReportExporterFactory


def _format_correspondence(val) -> str:
    if val is None:
        return "N/A"
    return "Confirmed (Same PCB)" if bool(val) else "Unconfirmed (Independent)"


def render_history_page(inspection_repo: InspectionRepository) -> None:
    render_page_header(
        "Inspection History",
        "Browse saved inspection records, filter results, inspect snapshots, and export reports.",
    )

    all_rows = inspection_repo.list_inspections(limit=1000)
    if not all_rows:
        render_empty_state(
            "No Inspection History Available",
            "Completed inspections from New Inspection are saved automatically and will appear here.",
        )
        return

    unique_profiles = sorted({r["profile_name"] for r in all_rows if r["profile_name"]})
    mode_options = ["ALL", MODE_COMBINED, MODE_COMPONENT_ONLY, MODE_CIRCUIT_ONLY]

    with st.container(border=True):
        fc1, fc2, fc3 = st.columns([2.0, 1.1, 1.2])
        with fc1:
            search_q = st.text_input("Search", placeholder="ID, PCB profile, revision, or operator...", key="hist_search")
        with fc2:
            status_flt = st.selectbox("Status", ["ALL"] + ALL_INSPECTION_STATUSES, key="hist_status")
        with fc3:
            profile_flt = st.selectbox("PCB Profile", ["ALL"] + unique_profiles, key="hist_profile")

        fc4, fc5, fc6 = st.columns([1.4, 1.0, 1.0])
        with fc4:
            mode_flt = st.selectbox(
                "Inspection Mode",
                options=mode_options,
                format_func=lambda k: "All Modes" if k == "ALL" else INSPECTION_MODE_LABELS[k],
                key="hist_mode",
            )
        with fc5:
            use_date_from = st.date_input("From Date", value=date.today() - timedelta(days=365), key="hist_from")
        with fc6:
            use_date_to = st.date_input("To Date", value=date.today() + timedelta(days=1), key="hist_to")

    rows = inspection_repo.list_inspections(
        search=search_q,
        status_filter=status_flt,
        profile_filter=profile_flt,
        mode_filter=mode_flt,
        date_from=use_date_from.isoformat() if use_date_from else None,
        date_to=use_date_to.isoformat() if use_date_to else None,
        limit=1000,
    )

    if not rows:
        st.info("No inspections matched the selected filters.")
        return

    mode_short = {
        MODE_COMPONENT_ONLY: "Component",
        MODE_CIRCUIT_ONLY: "Circuit",
        MODE_COMBINED: "Combined",
    }
    df = pd.DataFrame(
        [
            {
                "Inspection ID": r["inspection_id"],
                "Time": str(r["created_at"])[5:16],
                "PCB Profile": r["profile_name"] or "Detection Only",
                "Rev": r["profile_revision"] or "—",
                "Policy": r.get("verification_policy") or "Legacy",
                "Mode": mode_short.get(r["inspection_mode"], r["inspection_mode"]),
                "Exp": "—" if r["expected_total"] is None else str(r["expected_total"]),
                "Det": "—" if r["detected_total"] is None else str(r["detected_total"]),
                "Miss": "—" if r["missing_total"] is None else str(r["missing_total"]),
                "Def": "—" if r["defect_count"] is None else str(r["defect_count"]),
                "Status": r["overall_status"],
            }
            for r in rows
        ]
    )
    st.dataframe(df, width="stretch", hide_index=True)

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
    options = {
        f"{r['inspection_id']} — {r['profile_name'] or 'Detection Only'} ({r['profile_revision'] or 'N/A'}) [{r['overall_status']}]": r["inspection_id"]
        for r in rows
    }
    chosen_label = st.selectbox("Select inspection to view details", list(options.keys()), key="hist_detail_sel")
    chosen_id = options[chosen_label]
    detail = inspection_repo.get_inspection(chosen_id)

    if detail:
        st.caption(f"Verification policy · {detail['verification_policy']}")
        render_verdict_banner(
            detail["overall_status"],
            detail["verdict_reason"],
            {"CH-01": detail["component_status"], "CH-02": detail["circuit_status"]},
        )

        with st.container(border=True):
            m1, m2, m3, m4, m5 = st.columns(5)
            m1.markdown(f"**Operator**<br>{html.escape(str(detail['operator_name']))}", unsafe_allow_html=True)
            m2.markdown(f"**Reference**<br>{html.escape(str(detail['reference_method']))}", unsafe_allow_html=True)
            m3.markdown(f"**Conf / IoU**<br>{detail['confidence_threshold']} / {detail['iou_threshold']}", unsafe_allow_html=True)
            m4.markdown(f"**Time**<br>{detail['processing_time_sec']:.3f} s", unsafe_allow_html=True)
            m5.markdown(
                f"**Image Link**<br>{_format_correspondence(detail.get('images_correspondence_confirmed'))}",
                unsafe_allow_html=True,
            )

        comp_img = load_image_from_path(detail.get("comp_annotated_path"))
        circ_img = load_image_from_path(detail.get("circ_annotated_path"))
        if comp_img is not None or circ_img is not None:
            ic1, ic2 = st.columns(2)
            with ic1:
                if comp_img is not None:
                    render_image_panel(comp_img, "Saved CH-01 Annotated Image", "Component View (CH-01)", f"h_zm_c_{chosen_id}", max_height=310)
            with ic2:
                if circ_img is not None:
                    render_image_panel(circ_img, "Saved CH-02 Annotated Image", "Circuit View (CH-02)", f"h_zm_d_{chosen_id}", max_height=310)

        if detail.get("inventory_items"):
            st.markdown("<div class='aoi-section-title' style='margin-top:0.8rem;'>Saved Inventory Snapshot</div>", unsafe_allow_html=True)
            render_inventory_comparison_table(detail["inventory_items"], key_prefix=f"h_inv_{chosen_id}")

        if detail.get("defects"):
            st.markdown("<div class='aoi-section-title' style='margin-top:0.8rem;'>Saved Circuit Defects</div>", unsafe_allow_html=True)
            render_circuit_defects_table(detail["defects"])

        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Export Historical Report</div>", unsafe_allow_html=True)
            if "hist_export_cache" not in st.session_state:
                st.session_state["hist_export_cache"] = {}
            ec1, ec2, ec3, ec4 = st.columns(4)
            for fmt, lbl, mime, col in [
                ("pdf", "PDF Report", "application/pdf", ec1),
                ("xlsx", "Excel Workbook", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ec2),
                ("csv", "CSV Data", "text/csv", ec3),
                ("json", "JSON Data", "application/json", ec4),
            ]:
                with col:
                    ck = f"{chosen_id}:{fmt}"
                    if st.button(f"Generate {lbl}", key=f"h_gen_{chosen_id}_{fmt}", use_container_width=True):
                        b = ReportExporterFactory.get_exporter(fmt).export_bytes(detail)
                        if b:
                            st.session_state["hist_export_cache"][ck] = b
                    if ck in st.session_state["hist_export_cache"]:
                        st.download_button(
                            f"Download {lbl}",
                            data=st.session_state["hist_export_cache"][ck],
                            file_name=f"{chosen_id}.{fmt}",
                            mime=mime,
                            key=f"h_dl_{chosen_id}_{fmt}",
                            use_container_width=True,
                        )
