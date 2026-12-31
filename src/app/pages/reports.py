import streamlit as st

from src.app.components.metric_cards import (
    render_empty_state,
    render_kpi_card,
    render_page_header,
    render_verdict_banner,
)
from src.database.inspection_repository import InspectionRepository
from src.utils.report_exporter import ReportExporterFactory


def render_reports_page(inspection_repo: InspectionRepository) -> None:
    render_page_header(
        "Reports",
        "Generate and download PDF, Excel, CSV, and JSON reports for any completed inspection.",
    )

    rows = inspection_repo.list_inspections(limit=500)
    if not rows:
        render_empty_state(
            "No Saved Inspections to Export",
            "Run an inspection in New Inspection first. Reports are created on demand from saved inspection records.",
        )
        return

    options = {
        f"{r['inspection_id']} — {r['profile_name'] or 'Detection Only'} ({r['profile_revision'] or 'N/A'}) · {r['created_at']} [{r['overall_status']}]": r["inspection_id"]
        for r in rows
    }
    selected_label = st.selectbox("Select Inspection Record", list(options.keys()), key="rep_sel_insp")
    selected_id = options[selected_label]
    detail = inspection_repo.get_inspection(selected_id)

    if not detail:
        st.error("Could not load selected inspection record.")
        return

    render_verdict_banner(
        detail["overall_status"],
        detail["verdict_reason"],
        {"CH-01": detail["component_status"], "CH-02": detail["circuit_status"]},
    )

    st.caption(f"{selected_id} · Verification policy · {detail['verification_policy']}")
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_kpi_card("Expected", detail["expected_total"], "Reference total", "#2563EB")
    with m2:
        render_kpi_card("Detected", detail["detected_total"], "Detected count", "#2563EB")
    with m3:
        render_kpi_card("Missing", detail["missing_total"], "Count shortfall", "#D97706")
    with m4:
        render_kpi_card("Defects", detail["defect_count"], "Circuit faults", "#DC2626" if (detail["defect_count"] or 0) > 0 else "#16A34A")

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

    if "rep_cache" not in st.session_state:
        st.session_state["rep_cache"] = {}

    c1, c2, c3, c4 = st.columns(4)
    specs = [
        ("pdf", "PDF", "application/pdf", ":material/picture_as_pdf:", "Complete visual inspection report with verdict, tables, and annotated images.", c1),
        ("xlsx", "Excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ":material/table_chart:", "Detailed inspection workbook with summary, inventory, detections, and defects.", c2),
        ("csv", "CSV", "text/csv", ":material/view_list:", "Component comparison, detections, and defect records in tabular CSV format.", c3),
        ("json", "JSON", "application/json", ":material/data_object:", "Structured inspection data ready for downstream processing or archiving.", c4),
    ]

    for fmt, title, mime, icon_name, desc, col in specs:
        with col:
            with st.container(border=True):
                st.markdown(
                    f"<div class='aoi-section-title' style='margin-bottom:0.25rem;'>{title}</div>"
                    f"<p style='font-size:0.82rem;color:#64748B;margin:0 0 0.85rem 0;min-height:3.8rem;line-height:1.4;'>{desc}</p>",
                    unsafe_allow_html=True,
                )
                ck = f"{selected_id}:{fmt}"
                if st.button(
                    f"Generate {title}",
                    key=f"rep_gen_{selected_id}_{fmt}",
                    icon=icon_name,
                    type="primary",
                    use_container_width=True,
                ):
                    with st.spinner(f"Building {title} report..."):
                        blob = ReportExporterFactory.get_exporter(fmt).export_bytes(detail)
                    if blob:
                        st.session_state["rep_cache"][ck] = blob
                    else:
                        st.error(f"Failed generating {title} report.")

                if ck in st.session_state["rep_cache"]:
                    blob_size = len(st.session_state["rep_cache"][ck])
                    st.download_button(
                        f"Download {title} ({blob_size / 1024:.1f} KB)",
                        data=st.session_state["rep_cache"][ck],
                        file_name=f"{selected_id}.{fmt}",
                        mime=mime,
                        key=f"rep_dl_{selected_id}_{fmt}",
                        icon=":material/download:",
                        use_container_width=True,
                    )
