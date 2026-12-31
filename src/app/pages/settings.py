import pandas as pd
import streamlit as st

from src.ai.model_manager import ModelManager
from src.app.components.metric_cards import render_kv_rows, render_page_header
from src.database.database_manager import DatabaseManager
from src.utils.config_loader import ConfigLoader
from src.utils.constants import APP_VERSION


def render_settings_page(
    db: DatabaseManager,
    config: ConfigLoader,
    model_manager: ModelManager,
) -> None:
    render_page_header(
        "Settings",
        "Configure default inspection parameters and review active AI models and runtime environment.",
    )

    cur_conf = float(db.get_setting("default_confidence", str(config.get("inspection.confidence", 0.25))))
    cur_iou = float(db.get_setting("default_iou", str(config.get("inspection.iou", 0.45))))
    cur_op = db.get_setting("default_operator", str(config.get("dashboard.default_operator", "Operator_AOI_04")))

    # Group 1 & 2: Inspection Defaults + AI Inference Settings
    with st.container(border=True):
        st.markdown("<div class='aoi-section-title'>Inspection Defaults &amp; AI Inference Settings</div>", unsafe_allow_html=True)
        with st.form("settings_defaults_form"):
            c1, c2, c3 = st.columns(3)
            with c1:
                new_op = st.text_input("Default Operator Name", value=cur_op)
            with c2:
                new_conf = st.slider("Default Confidence Threshold", 0.05, 0.95, cur_conf, 0.05)
            with c3:
                new_iou = st.slider("Default IoU Threshold", 0.05, 0.95, cur_iou, 0.05)

            choices = ["Auto", "CPU", "CUDA"]
            device = st.selectbox("Requested inference device", choices, index=choices.index(model_manager.request))
            if st.form_submit_button("Save Defaults", type="primary"):
                db.set_setting("device", device)
                db.set_setting("default_confidence", f"{new_conf:.2f}")
                db.set_setting("default_iou", f"{new_iou:.2f}")
                db.set_setting("default_operator", new_op.strip() or "Operator_AOI_04")
                st.success("Default inspection settings saved.")
                st.rerun()

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

    # Group 3 & 4: Active Component Model + Available Defect Models
    comp_info = model_manager.get_component_model_info()
    with st.container(border=True):
        st.markdown("<div class='aoi-section-title'>Active Component Model (CH-01)</div>", unsafe_allow_html=True)
        render_kv_rows(
            [
                ("Model Name", comp_info["name"]),
                ("Weights File", comp_info["path_rel"]),
                ("Weights Available", "Yes" if comp_info["exists"] else "No"),
                ("Memory Cache", "Loaded" if comp_info["loaded"] else "Lazy (loads on first inspection)"),
                ("Class Count", f"{comp_info['class_count']}" if comp_info["loaded"] else "22 (configured)"),
            ]
        )

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

    defect_models = model_manager.get_available_defect_models()
    with st.container(border=True):
        st.markdown("<div class='aoi-section-title'>Available Defect Models (CH-02)</div>", unsafe_allow_html=True)
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Model Name": m["name"],
                        "Default Profile Mapping": m["default_profile"],
                        "Weights Path": m["path_rel"],
                        "Available": "Yes" if m["exists"] else "No",
                    }
                    for m in defect_models.values()
                ]
            ),
            width="stretch",
            hide_index=True,
        )
        st.caption(
            "Configured defect models were trained on generic bare-board defect datasets "
            "(DeepPCB, DsPCBSD+, HRIPCB, TDD-PCB) rather than board-specific custom PCBs."
        )

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

    # Group 5 & 6: Runtime Environment + System Information (non-clipped key-value rows!)
    dev_info = model_manager.get_system_device_info()
    actual_dev = dev_info.get("actual_device")
    actual_dev_disp = actual_dev if actual_dev else "Not yet verified (run an inspection)"

    ec1, ec2 = st.columns(2)
    with ec1:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Runtime Environment</div>", unsafe_allow_html=True)
            render_kv_rows(
                [
                    ("PyTorch Version", dev_info.get("torch_version", "unknown")),
                    ("CUDA Runtime", dev_info["cuda_runtime"]),
                    ("Requested Device", model_manager.request),
                    ("CUDA Available", "Yes" if dev_info.get("cuda_available") else "No"),
                    ("Detected GPU", dev_info.get("cuda_device_name", "N/A")),
                    ("Preferred Inference Device", dev_info.get("preferred_device", "cpu")),
                    ("Actual Inference Device", actual_dev_disp),
                ]
            )
    with ec2:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>System Information</div>", unsafe_allow_html=True)
            render_kv_rows(
                [
                    ("Application Version", f"PCB AOI Suite {APP_VERSION}"),
                    ("Operating Mode", "Uploaded PCB images (no hardware rig connected)"),
                    ("Database Path", str(db.db_path)),
                    ("Configs Directory", str(config.project_root / "configs")),
                    ("Templates Directory", str(config.project_root / "templates")),
                    ("Log File", str(config.project_root / "logs" / "inspection.log")),
                ]
            )

    with st.container(border=True):
        st.subheader("Last inference by model")
        for name in [comp_info["name"], *defect_models]:
            run = dev_info["runs"].get(name)
            st.write(f"{name} · " + (
                f"{run['device']} · {run['duration_ms']} ms · {run['fallback'] or 'No fallback'}"
                if run else "Not yet verified for this selection"
            ))
