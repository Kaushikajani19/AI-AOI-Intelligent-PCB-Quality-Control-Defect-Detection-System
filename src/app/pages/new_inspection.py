from src.utils.constants import VERIFICATION_POLICY
import hashlib
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

import streamlit as st

from src.ai.detection_engine import (
    run_circuit_inspection,
    run_component_inspection,
    validate_uploaded_image_file,
)
from src.ai.model_manager import ModelManager
from src.app.components.image_viewer import (
    load_image_from_path,
    load_uploaded_image,
    render_image_panel,
    render_image_preview_only,
)
from src.app.components.inventory_table import (
    render_circuit_defects_table,
    render_inventory_comparison_table,
)
from src.app.components.metric_cards import (
    render_kpi_card,
    render_page_header,
    render_verdict_banner,
)
from src.database.inspection_repository import InspectionRepository
from src.database.profile_repository import ProfileRepository
from src.inspection.decision_engine import DecisionEngine
from src.inspection.inventory_checker import InventoryChecker
from src.utils.constants import (
    DEFAULT_CONFIDENCE,
    DEFAULT_IOU,
    INSPECTION_MODE_LABELS,
    MODE_CIRCUIT_ONLY,
    MODE_COMBINED,
    MODE_COMPONENT_ONLY,
    STATUS_DETECTION_ONLY,
    STATUS_READY,
)
from src.utils.report_exporter import ReportExporterFactory


def _compute_file_hash(uploaded_file: Any) -> str:
    if uploaded_file is None:
        return "none"
    try:
        raw = uploaded_file.getvalue()
        return f"{uploaded_file.name}:{len(raw)}:{hashlib.sha256(raw).hexdigest()}"
    except Exception:
        return str(id(uploaded_file))


def _clear_inspection_state() -> None:
    st.session_state["ni_active_result"] = None
    st.session_state["ni_run_fingerprint"] = None
    st.session_state["ni_next_id"] = _new_inspection_id()
    st.session_state["ni_export_cache"] = {}


def _new_inspection_id() -> str:
    return f"INS-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"


def render_new_inspection_page(
    profile_repo: ProfileRepository,
    inspection_repo: InspectionRepository,
    model_manager: ModelManager,
    default_operator: str,
    default_conf: float = DEFAULT_CONFIDENCE,
    default_iou: float = DEFAULT_IOU,
) -> None:
    render_page_header(
        "New Inspection",
        "Verify PCB component counts (CH-01) and inspect circuit defects (CH-02).",
    )

    if "ni_next_id" not in st.session_state:
        st.session_state["ni_next_id"] = _new_inspection_id()
    if "ni_active_result" not in st.session_state:
        st.session_state["ni_active_result"] = None
    if "ni_export_cache" not in st.session_state:
        st.session_state["ni_export_cache"] = {}
    if "ni_upload_nonce" not in st.session_state:
        st.session_state["ni_upload_nonce"] = 0

    profiles = profile_repo.list_profiles(include_archived=False)
    profile_choices: Dict[str, Optional[Dict[str, Any]]] = {
        "None — Detection Only (no reference profile)": None
    }
    for p in profiles:
        tag = "APPROVED" if p["approval_status"] == "approved" else p["approval_status"].upper()
        label = f"{p['name']} — {p['revision']} ({tag}, {p['expected_total']} exp)"
        profile_choices[label] = p

    # ==================================================================
    # SECTION 1 — INSPECTION CONFIGURATION
    # ==================================================================
    with st.container(border=True):
        st.markdown("<div class='aoi-section-title'>1. Inspection Configuration</div>", unsafe_allow_html=True)
        tc1, tc2, tc3, tc4 = st.columns([1.95, 1.4, 1.0, 1.55])
        with tc1:
            selected_profile_label = st.selectbox(
                "PCB Profile",
                options=list(profile_choices.keys()),
                key="ni_profile_sel",
            )
            selected_profile = profile_choices[selected_profile_label]
            has_approved_profile = (
                selected_profile is not None and selected_profile.get("approval_status") == "approved"
            )
        if has_approved_profile and not selected_profile["configured_class_count"]:
            st.warning("Update this profile with an included positive minimum before verification.")
        with tc2:
            mode_key = st.selectbox(
                "Inspection Mode",
                options=[MODE_COMBINED, MODE_COMPONENT_ONLY, MODE_CIRCUIT_ONLY],
                format_func=lambda k: INSPECTION_MODE_LABELS[k],
                key="ni_mode_sel",
            )
        with tc3:
            operator_name = st.text_input("Operator", value=default_operator, key="ni_operator")
        with tc4:
            st.text_input("Inspection ID", value=st.session_state["ni_next_id"], disabled=True, key="ni_id_disp")

        available_defects = model_manager.get_available_defect_models()
        chosen_defect_model_name: Optional[str] = (
            selected_profile.get("defect_model_name") if selected_profile else None
        )
        need_ch1 = mode_key in (MODE_COMPONENT_ONLY, MODE_COMBINED)
        need_ch2 = mode_key in (MODE_CIRCUIT_ONLY, MODE_COMBINED)

        if need_ch2:
            dm_options = ["None (Unconfigured)"] + sorted(available_defects.keys())
            default_dm_idx = (
                dm_options.index(chosen_defect_model_name)
                if chosen_defect_model_name in dm_options
                else 0
            )
            dm_pick = st.selectbox(
                "Defect Detection Model (CH-02)",
                options=dm_options,
                index=default_dm_idx,
                key=f"ni_defect_pick_{selected_profile['profile_id'] if selected_profile else 'none'}",
                help="Available defect models were trained on generic PCB defect datasets.",
            )
            chosen_defect_model_name = None if dm_pick.startswith("None") else dm_pick

        if selected_profile and not has_approved_profile:
            st.caption("Selected profile is still a draft. Component inspection runs in Detection Only mode until approved.")

    # ==================================================================
    # SECTION 2 — IMAGE INPUT
    # ==================================================================
    nonce = st.session_state["ni_upload_nonce"]
    comp_file = None
    circ_file = None
    images_correspondence_confirmed = True

    with st.container(border=True):
        st.markdown("<div class='aoi-section-title'>2. Image Input</div>", unsafe_allow_html=True)

        if need_ch1 and need_ch2:
            uc1, uc2 = st.columns(2)
            with uc1:
                st.markdown("<div style='font-size:0.84rem;font-weight:600;color:#0F172A;margin-bottom:0.25rem;'>CH-01 — Component Image</div>", unsafe_allow_html=True)
                comp_file = st.file_uploader(
                    "Upload CH-01 component PCB image",
                    type=["png", "jpg", "jpeg", "webp", "bmp"],
                    key=f"ni_comp_up_{nonce}",
                    label_visibility="collapsed",
                )
                if comp_file is not None:
                    prev_c = load_uploaded_image(comp_file)
                    if prev_c is not None:
                        render_image_preview_only(prev_c, f"{comp_file.name} ({prev_c.width}×{prev_c.height}px)", max_height=250)
            with uc2:
                st.markdown("<div style='font-size:0.84rem;font-weight:600;color:#0F172A;margin-bottom:0.25rem;'>CH-02 — Circuit Defect Image</div>", unsafe_allow_html=True)
                circ_file = st.file_uploader(
                    "Upload CH-02 circuit image",
                    type=["png", "jpg", "jpeg", "webp", "bmp"],
                    key=f"ni_circ_up_{nonce}",
                    label_visibility="collapsed",
                )
                if circ_file is not None:
                    prev_d = load_uploaded_image(circ_file)
                    if prev_d is not None:
                        render_image_preview_only(prev_d, f"{circ_file.name} ({prev_d.width}×{prev_d.height}px)", max_height=250)

            st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)
            st.info(
                "For a combined board-level PASS or FAIL verdict, both images must capture the **same physical PCB**. "
                "You may still leave this unchecked to run independent channel demonstrations."
            )
            images_correspondence_confirmed = st.checkbox(
                "I confirm that CH-01 and CH-02 images correspond to the same physical PCB.",
                value=False,
                key=f"ni_corr_confirm_{nonce}_{st.session_state.get('ni_confirm_epoch', 0)}_{_compute_file_hash(comp_file)}_{_compute_file_hash(circ_file)}",
                disabled=comp_file is None or circ_file is None,
                help="Recorded as operator-declared metadata; the system does not verify physical image correspondence automatically.",
            )
        elif need_ch1:
            st.markdown("<div style='font-size:0.84rem;font-weight:600;color:#0F172A;margin-bottom:0.25rem;'>CH-01 — Component Image</div>", unsafe_allow_html=True)
            comp_file = st.file_uploader(
                "Upload CH-01 component PCB image",
                type=["png", "jpg", "jpeg", "webp", "bmp"],
                key=f"ni_comp_up_{nonce}",
                label_visibility="collapsed",
            )
            if comp_file is not None:
                prev_c = load_uploaded_image(comp_file)
                if prev_c is not None:
                    col_prev, _ = st.columns([1.2, 1])
                    with col_prev:
                        render_image_preview_only(prev_c, f"{comp_file.name} ({prev_c.width}×{prev_c.height}px)", max_height=260)
        else:
            st.markdown("<div style='font-size:0.84rem;font-weight:600;color:#0F172A;margin-bottom:0.25rem;'>CH-02 — Circuit Defect Image</div>", unsafe_allow_html=True)
            circ_file = st.file_uploader(
                "Upload CH-02 circuit image",
                type=["png", "jpg", "jpeg", "webp", "bmp"],
                key=f"ni_circ_up_{nonce}",
                label_visibility="collapsed",
            )
            if circ_file is not None:
                prev_d = load_uploaded_image(circ_file)
                if prev_d is not None:
                    col_prev, _ = st.columns([1.2, 1])
                    with col_prev:
                        render_image_preview_only(prev_d, f"{circ_file.name} ({prev_d.width}×{prev_d.height}px)", max_height=260)

        if need_ch1 and selected_profile and selected_profile.get("golden_image_path"):
            golden_img = load_image_from_path(selected_profile["golden_image_path"])
            if golden_img is not None:
                with st.expander("View Approved Golden Reference Image", expanded=False):
                    render_image_panel(
                        golden_img,
                        caption=f"Golden Reference: {selected_profile['name']} ({selected_profile['revision']})",
                        enlarge_key="ni_ref_zm",
                        max_height=260,
                    )

    # ==================================================================
    # SECTION 3 — ADVANCED SETTINGS
    # ==================================================================
    comp_info = model_manager.get_component_model_info()
    device_info = model_manager.get_system_device_info()

    with st.expander("3. Advanced Settings (Thresholds & Model Details)", expanded=False):
        ac1, ac2 = st.columns(2)
        with ac1:
            conf_slider = st.slider(
                "Confidence Threshold",
                min_value=0.05,
                max_value=0.95,
                value=float(default_conf),
                step=0.05,
                key="ni_conf_slider",
            )
        with ac2:
            iou_slider = st.slider(
                "IoU Overlap Threshold",
                min_value=0.05,
                max_value=0.95,
                value=float(default_iou),
                step=0.05,
                key="ni_iou_slider",
            )
        detail_parts = []
        if need_ch1:
            detail_parts.append(f"Component model: {comp_info['name']} ({'Ready' if comp_info['exists'] else 'Missing'})")
        if need_ch2:
            dm_ready = (
                f"{chosen_defect_model_name} ({'Ready' if available_defects[chosen_defect_model_name]['exists'] else 'Missing'})"
                if chosen_defect_model_name and chosen_defect_model_name in available_defects
                else "Not selected"
            )
            detail_parts.append(f"Defect model: {dm_ready}")
        detail_parts.append(f"Requested: {model_manager.request} · Preferred device: {device_info['preferred_device']}")
        if device_info.get("actual_device"):
            detail_parts.append(f"Verified runtime device: {device_info['actual_device']}")
        st.caption(" | ".join(detail_parts))

    # Automatic stale-result invalidation whenever any input, profile, mode, threshold, or confirmation changes
    corr_sig = "1" if images_correspondence_confirmed else "0"
    input_sig = "|".join(
        [
            selected_profile["profile_id"] if selected_profile else "none",
            selected_profile["updated_at"] if selected_profile else "none",
            mode_key,
            str(chosen_defect_model_name or "none"),
            _compute_file_hash(comp_file),
            _compute_file_hash(circ_file),
            f"{conf_slider:.2f}",
            f"{iou_slider:.2f}",
            model_manager.request,
            str((comp_info.get("file_mtime"), comp_info.get("file_size"))) if need_ch1 else "",
            str(selected_profile.get("components")) if selected_profile else "",
            corr_sig if (need_ch1 and need_ch2) else "na",
        ]
    )
    if st.session_state.get("ni_last_input_sig") is not None and st.session_state["ni_last_input_sig"] != input_sig:
        if st.session_state.get("ni_active_result") is not None:
            _clear_inspection_state()
            st.warning("Inspection inputs or settings changed. Previous results were cleared to keep verdicts accurate.")
    st.session_state["ni_last_input_sig"] = input_sig

    # ==================================================================
    # SECTION 4 — INSPECTION ACTIONS
    # ==================================================================
    b1, b2, b3, _ = st.columns([1.4, 1.0, 1.0, 2.6])
    with b1:
        run_clicked = st.button(
            "Run Inspection",
            type="primary",
            icon=":material/play_arrow:",
            use_container_width=True,
            key="ni_run_btn",
        )
    with b2:
        reset_clicked = st.button(
            "Reset Inspection",
            icon=":material/refresh:",
            use_container_width=True,
            key="ni_reset_btn",
        )
    with b3:
        clear_imgs_clicked = st.button(
            "Clear Images",
            icon=":material/delete_sweep:",
            use_container_width=True,
            key="ni_clear_btn",
        )

    if reset_clicked:
        st.session_state["ni_confirm_epoch"] = st.session_state.get("ni_confirm_epoch", 0) + 1
        _clear_inspection_state()
        st.rerun()
    if clear_imgs_clicked:
        _clear_inspection_state()
        st.session_state["ni_upload_nonce"] += 1
        st.rerun()

    # ------------------------------------------------------------------
    # EXECUTE INSPECTION
    # ------------------------------------------------------------------
    if run_clicked:
        if need_ch1 and not need_ch2 and comp_file is None:
            st.error("Please upload a CH-01 component image before running Component Inspection Only.")
        elif need_ch2 and not need_ch1 and circ_file is None:
            st.error("Please upload a CH-02 circuit defect image before running Circuit Defect Inspection Only.")
        elif need_ch1 and need_ch2 and comp_file is None and circ_file is None:
            st.error("Please upload at least one image before running Combined Inspection.")
        else:
            st.session_state["ni_active_result"] = None
            st.session_state["ni_export_cache"] = {}

            inspection_id = st.session_state["ni_next_id"]
            run_fingerprint = hashlib.sha256(f"{inspection_id}|{input_sig}".encode("utf-8")).hexdigest()[:32]
            comp_res: Optional[Dict[str, Any]] = None
            circ_res: Optional[Dict[str, Any]] = None
            inv_res: Optional[Dict[str, Any]] = None
            total_proc_sec = 0.0
            actual_device_used: Optional[str] = None

            with st.spinner("Running PCB optical inspection..."):
                if need_ch1 and comp_file is not None:
                    comp_model = None
                    comp_load_err = None
                    try:
                        comp_model = model_manager.get_component_model()
                    except Exception as exc:
                        comp_load_err = str(exc)

                    if comp_load_err:
                        comp_res = {
                            "success": False,
                            "error": f"Component model load failed: {comp_load_err}",
                            "status": "ERROR",
                            "processing_time_sec": 0.0,
                            "processing_time": "0.000 sec",
                            "component_statistics": {"total_detected": 0, "unique_types_count": 0, "avg_confidence": 0.0, "by_type": {}},
                            "detected_components": [],
                            "detected_counts": {},
                            "annotated_image": None,
                            "original_image": None,
                        }
                    else:
                        comp_res = run_component_inspection(
                            uploaded_image=comp_file,
                            component_model=comp_model,
                            conf_slider=conf_slider,
                            iou_slider=iou_slider,
                            active_template={"board_name": selected_profile["name"] if selected_profile else "Detection Only", "components": []},
                            position_tolerance_slider=1.5,
                            validate_image=True,
                        )
                    total_proc_sec += float(comp_res.get("processing_time_sec", 0.0))

                    if comp_res.get("success", False):
                        checker = InventoryChecker()
                        if has_approved_profile and selected_profile is not None:
                            try:
                                avail_classes = model_manager.get_component_class_names()
                            except Exception:
                                avail_classes = None
                            inv_res = checker.compare(
                                expected_components=selected_profile.get("components", []),
                                detected_counts=comp_res.get("detected_counts", {}),
                                available_classes=avail_classes,
                            )
                        else:
                            inv_res = checker.build_detection_only_summary(comp_res.get("detected_counts", {}))

                if need_ch2 and circ_file is not None:
                    def_model = None
                    def_load_err = None
                    if not chosen_defect_model_name:
                        def_load_err = "No defect model selected for CH-02 circuit inspection."
                    else:
                        try:
                            def_model = model_manager.get_defect_model_by_name(chosen_defect_model_name)
                        except Exception as exc:
                            def_load_err = str(exc)

                    if def_load_err:
                        circ_res = {
                            "success": False,
                            "error": def_load_err,
                            "status": "ERROR",
                            "processing_time_sec": 0.0,
                            "processing_time": "0.000 sec",
                            "defects": [],
                            "annotated_image": None,
                            "original_image": None,
                        }
                    else:
                        circ_res = run_circuit_inspection(
                            uploaded_image=circ_file,
                            defect_model=def_model,
                            conf_slider=conf_slider,
                            iou_slider=iou_slider,
                            defect_mode=False,
                            validate_image=True,
                            allow_simulated_fallback=False,
                        )
                    total_proc_sec += float(circ_res.get("processing_time_sec", 0.0))

            runs = [r["runtime"] for r in (comp_res, circ_res) if r and r.get("runtime")]
            actual_device_used = ", ".join(dict.fromkeys(run["device"] for run in runs)) or "unverified"
            for run in runs:
                if run["fallback"]:
                    st.warning(run["fallback"] + " (used " + run["device"] + ")")

            corr_value: Optional[bool] = (
                bool(images_correspondence_confirmed) if mode_key == MODE_COMBINED else None
            )

            decision = DecisionEngine().evaluate_overall(
                inspection_mode=mode_key,
                comp_result=comp_res,
                circ_result=circ_res,
                inventory_result=inv_res,
                has_approved_profile=has_approved_profile,
                images_correspondence_confirmed=bool(images_correspondence_confirmed) if mode_key == MODE_COMBINED else True,
            )

            comp_stats = (comp_res or {}).get("component_statistics", {})
            avg_conf = comp_stats.get("avg_confidence") if (comp_res and comp_res.get("success")) else None
            defects = (circ_res or {}).get("defects", []) if (circ_res and circ_res.get("success")) else []
            ref_snapshot = {
                "profile_id": selected_profile["profile_id"] if selected_profile else None,
                "name": selected_profile["name"] if selected_profile else "",
                "revision": selected_profile["revision"] if selected_profile else "",
                "approval_status": selected_profile["approval_status"] if selected_profile else "none",
                "components": selected_profile.get("components", []) if selected_profile else [],
            }

            record: Dict[str, Any] = {
                "inspection_id": inspection_id,
                "run_fingerprint": run_fingerprint,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "profile_id": selected_profile["profile_id"] if selected_profile else None,
                "profile_name": selected_profile["name"] if selected_profile else "",
                "profile_model": selected_profile["model"] if selected_profile else "",
                "profile_revision": selected_profile["revision"] if selected_profile else "",
                "reference_method": selected_profile["reference_method"] if selected_profile else "none",
                "operator_name": operator_name.strip() or default_operator,
                "inspection_mode": mode_key,
                "images_correspondence_confirmed": corr_value,
                "component_model_name": comp_info["name"] if need_ch1 else None,
                "component_model_path": comp_info["resolved_path"] if need_ch1 else None,
                "defect_model_name": chosen_defect_model_name if need_ch2 else None,
                "defect_model_path": (
                    available_defects[chosen_defect_model_name]["resolved_path"]
                    if (need_ch2 and chosen_defect_model_name in available_defects)
                    else None
                ),
                "inference_device": actual_device_used,
                "confidence_threshold": float(conf_slider),
                "iou_threshold": float(iou_slider),
                "expected_total": inv_res.get("expected_total") if inv_res else None,
                "detected_total": inv_res.get("detected_total") if inv_res else (comp_stats.get("total_detected") if comp_res else None),
                "matched_total": inv_res.get("matched_total") if inv_res else None,
                "missing_total": inv_res.get("missing_total") if inv_res else None,
                "verification_policy": VERIFICATION_POLICY,
                "runtime": {
                    "requested": model_manager.request,
                    "CH-01": (comp_res or {}).get("runtime"),
                    "CH-02": (circ_res or {}).get("runtime"),
                },
                "defect_count": len(defects) if (circ_res and circ_res.get("success")) else None,
                "avg_confidence": float(avg_conf) if avg_conf is not None else None,
                "processing_time_sec": round(total_proc_sec, 4),
                "component_status": decision["component_status"],
                "circuit_status": decision["circuit_status"],
                "overall_status": decision["overall_status"],
                "verdict_reason": decision["reason"],
                "comp_image_name": comp_file.name if comp_file else None,
                "circ_image_name": circ_file.name if circ_file else None,
                "comp_annotated_image": (comp_res or {}).get("annotated_image"),
                "comp_original_image": (comp_res or {}).get("original_image"),
                "circ_annotated_image": (circ_res or {}).get("annotated_image"),
                "circ_original_image": (circ_res or {}).get("original_image"),
                "inventory_items": inv_res.get("items", []) if inv_res else [],
                "detected_components": (comp_res or {}).get("detected_components", []),
                "defects": defects,
                "reference_snapshot": ref_snapshot,
                "golden_image_path": selected_profile.get("golden_image_path") if selected_profile else None,
            }

            try:
                inspection_repo.save_inspection(record)
            except Exception as exc:
                st.warning(f"Inspection completed, but saving to local history failed: {exc}")

            st.session_state["ni_active_result"] = record
            st.session_state["ni_next_id"] = _new_inspection_id()

    # ==================================================================
    # SECTION 5 — RESULTS
    # ==================================================================
    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
    record = st.session_state.get("ni_active_result")
    if record is None:
        render_verdict_banner(
            STATUS_READY,
            "Configure the inspection above, upload the required image(s), and click Run Inspection.",
        )
        return

    channel_chips = {}
    if record["inspection_mode"] in (MODE_COMPONENT_ONLY, MODE_COMBINED):
        channel_chips["CH-01"] = record["component_status"]
    if record["inspection_mode"] in (MODE_CIRCUIT_ONLY, MODE_COMBINED):
        channel_chips["CH-02"] = record["circuit_status"]

    render_verdict_banner(record["overall_status"], record["verdict_reason"], channel_chips)

    if (
        record["inspection_mode"] == MODE_COMBINED
        and record.get("images_correspondence_confirmed") is False
    ):
        st.warning(
            "Independent demonstration mode: CH-01 and CH-02 findings are displayed separately and "
            "no board-level PASS or FAIL verdict was assigned."
        )

    # Dynamic KPI cards: hide irrelevant inventory metrics in detection-only mode!
    kpi_items = []
    has_inventory_check = (
        record["inspection_mode"] in (MODE_COMPONENT_ONLY, MODE_COMBINED)
        and record.get("expected_total") is not None
        and record.get("component_status") != STATUS_DETECTION_ONLY
    )
    if record["inspection_mode"] in (MODE_COMPONENT_ONLY, MODE_COMBINED):
        if has_inventory_check:
            kpi_items.append(("Expected", record["expected_total"], "Reference total", "#2563EB"))
        kpi_items.append(("Detected", record["detected_total"], "Component detections", "#2563EB"))
        if has_inventory_check:
            kpi_items.append(("Satisfied", record["matched_total"], "Minimums covered", "#16A34A"))
            miss_v = record["missing_total"]
            kpi_items.append(("Suspected Missing", miss_v, "Count shortfall", "#D97706" if (miss_v or 0) > 0 else "#64748B"))
        avg_c_str = (
            f"{record['avg_confidence'] * 100:.1f}%"
            if isinstance(record["avg_confidence"], (int, float))
            else None
        )
        kpi_items.append(("Avg Confidence", avg_c_str, "Mean detection score", "#2563EB"))
    if record["inspection_mode"] in (MODE_CIRCUIT_ONLY, MODE_COMBINED):
        d_cnt = record["defect_count"]
        kpi_items.append(("Circuit Defects", d_cnt, "Detected defects", "#DC2626" if (d_cnt or 0) > 0 else "#16A34A"))
    kpi_items.append(("Processing Time", f"{record['processing_time_sec']:.3f} s", f"Device: {record['inference_device']}", "#475569"))

    for i in range(0, len(kpi_items), 4):
        chunk = kpi_items[i : i + 4]
        cols = st.columns(len(chunk))
        for col, (lbl, val, sub, color) in zip(cols, chunk):
            with col:
                render_kpi_card(lbl, val, sub, color)

    st.markdown("<div style='height:0.7rem;'></div>", unsafe_allow_html=True)

    # Image comparison tabs
    view_tabs = []
    if record["inspection_mode"] in (MODE_COMPONENT_ONLY, MODE_COMBINED):
        view_tabs.append("Component Inspection (CH-01)")
    if record["inspection_mode"] in (MODE_CIRCUIT_ONLY, MODE_COMBINED):
        view_tabs.append("Circuit Defects (CH-02)")

    tabs = st.tabs(view_tabs)
    t_idx = 0

    if record["inspection_mode"] in (MODE_COMPONENT_ONLY, MODE_COMBINED):
        with tabs[t_idx]:
            if record.get("comp_annotated_image") is not None:
                gold_img = load_image_from_path(record.get("golden_image_path"))
                if gold_img is not None:
                    ic1, ic2, ic3 = st.columns(3)
                    with ic1:
                        render_image_panel(gold_img, "Approved Golden Reference", "Golden Reference", f"zm_gold_{record['inspection_id']}", max_height=310)
                    with ic2:
                        render_image_panel(record.get("comp_original_image"), f"Original ({record.get('comp_image_name')})", "Inspection Original", f"zm_corig_{record['inspection_id']}", max_height=310)
                    with ic3:
                        render_image_panel(record.get("comp_annotated_image"), "Detected Components", "Annotated Result", f"zm_cann_{record['inspection_id']}", max_height=310)
                else:
                    ic1, ic2 = st.columns(2)
                    with ic1:
                        render_image_panel(record.get("comp_original_image"), f"Original ({record.get('comp_image_name')})", "Inspection Original", f"zm_corig_{record['inspection_id']}", max_height=340)
                    with ic2:
                        render_image_panel(record.get("comp_annotated_image"), "Detected Components", "Annotated Result", f"zm_cann_{record['inspection_id']}", max_height=340)
            else:
                st.warning("Component annotated image is unavailable.")

            st.markdown("<div class='aoi-section-title' style='margin-top:0.85rem;'>Component Inventory Comparison</div>", unsafe_allow_html=True)
            st.caption("Count-based verification compares class quantities and does not identify physical locations of missing components.")
            render_inventory_comparison_table(record.get("inventory_items", []), key_prefix=f"ni_inv_{record['inspection_id']}")
        t_idx += 1

    if record["inspection_mode"] in (MODE_CIRCUIT_ONLY, MODE_COMBINED):
        with tabs[t_idx]:
            if record.get("circ_annotated_image") is not None:
                cc1, cc2 = st.columns(2)
                with cc1:
                    render_image_panel(record.get("circ_original_image"), f"Original ({record.get('circ_image_name')})", "Circuit Original", f"zm_dorig_{record['inspection_id']}", max_height=340)
                with cc2:
                    render_image_panel(record.get("circ_annotated_image"), "Detected Circuit Defects", "Defect Overlay", f"zm_dann_{record['inspection_id']}", max_height=340)
            else:
                st.warning("Circuit annotated image is unavailable.")

            st.markdown("<div class='aoi-section-title' style='margin-top:0.85rem;'>Circuit Defect Detections</div>", unsafe_allow_html=True)
            render_circuit_defects_table(record.get("defects", []))

    # Report downloads
    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown("<div class='aoi-section-title'>Export Inspection Report</div>", unsafe_allow_html=True)
        ec1, ec2, ec3, ec4 = st.columns(4)
        iid = record["inspection_id"]
        fmt_specs = [
            ("pdf", "PDF Report", "application/pdf", ec1),
            ("xlsx", "Excel Workbook", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ec2),
            ("csv", "CSV Data", "text/csv", ec3),
            ("json", "JSON Data", "application/json", ec4),
        ]
        for fmt, label, mime, col in fmt_specs:
            with col:
                cache_key = f"{iid}:{fmt}"
                if st.button(f"Prepare {label}", key=f"ni_prep_{iid}_{fmt}", use_container_width=True):
                    exporter = ReportExporterFactory.get_exporter(fmt)
                    data_bytes = exporter.export_bytes(record)
                    if data_bytes:
                        st.session_state["ni_export_cache"][cache_key] = data_bytes
                    else:
                        st.error(f"Failed generating {label}.")
                if cache_key in st.session_state["ni_export_cache"]:
                    st.download_button(
                        f"Download {label}",
                        data=st.session_state["ni_export_cache"][cache_key],
                        file_name=f"{iid}.{fmt}",
                        mime=mime,
                        key=f"ni_dl_{iid}_{fmt}",
                        use_container_width=True,
                    )

    # Optional technical metadata expander (keeps main operator view clean)
    with st.expander("Technical Details", expanded=False):
        st.code(
            f"Inspection ID   : {record['inspection_id']}\n"
            f"Timestamp       : {record['created_at']}\n"
            f"Mode            : {record['inspection_mode']}\n"
            f"Same PCB Confirm: {record.get('images_correspondence_confirmed')}\n"
            f"Component Model : {record.get('component_model_name') or 'N/A'}\n"
            f"Defect Model    : {record.get('defect_model_name') or 'N/A'}\n"
            f"Thresholds      : conf={record['confidence_threshold']:.2f}, iou={record['iou_threshold']:.2f}\n"
            f"Inference Device: {record['inference_device']}\n"
            f"Processing Time : {record['processing_time_sec']:.4f} s",
            language="text",
        )
