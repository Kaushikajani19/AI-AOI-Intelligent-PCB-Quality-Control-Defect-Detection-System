from src.inspection.inventory_checker import is_required
import hashlib
import html
import json
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

from src.ai.detection_engine import run_component_inspection, validate_uploaded_image_file
from src.ai.model_manager import ModelManager
from src.app.components.image_viewer import load_image_from_path, render_image_panel
from src.app.components.metric_cards import (
    render_empty_state,
    render_kpi_card,
    render_page_header,
    status_badge_html,
)
from src.database.profile_repository import ProfileRepository
from src.utils.constants import DEFAULT_CONFIDENCE, DEFAULT_IOU

FALLBACK_COMPONENT_CLASSES = [
    "battery", "button", "buzzer", "capacitor", "clock", "connector",
    "diode", "display", "fuse", "heatsink", "ic", "inductor", "led",
    "pads", "pins", "potentiometer", "relay", "resistor", "switch",
    "transducer", "transformer", "transistor",
]

ZERO_DETECTION_WARNING = (
    "No components were detected in the reference image. "
    "Please upload a clearer PCB image, adjust the detection settings or configure the inventory manually."
)


def compute_golden_reference_fingerprint(
    image_bytes: bytes,
    conf: float,
    iou: float,
    model_info: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Build a content-based SHA-256 fingerprint for a golden reference draft.
    Includes image bytes digest, confidence threshold, IoU threshold, and active model identity.
    Two images with the same filename and byte size but different pixels produce distinct digests.
    """
    img_digest = hashlib.sha256(image_bytes or b"").hexdigest()
    m = model_info or {}
    model_id = "|".join(
        [
            str(m.get("name", "unknown")),
            str(m.get("path_rel", "")),
            str(m.get("file_size", "")),
            str(m.get("file_mtime", "")),
            str(m.get("device_request", "")),
        ]
    )
    payload = f"sha256:{img_digest}|conf:{float(conf):.4f}|iou:{float(iou):.4f}|model:{model_id}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_inventory_signature(components: List[Dict[str, Any]]) -> str:
    """Return a deterministic SHA-256 signature over edited inventory values."""
    normalized = sorted(
        [
            {
                "class_name": str(c.get("class_name", "")).strip(),
                "expected_qty": None if c.get("expected_qty") is None else int(c["expected_qty"]),
                "is_included": bool(c.get("is_included", True)),
                "notes": str(c.get("notes", "")).strip(),
            }
            for c in components
        ],
        key=lambda item: item["class_name"],
    )
    encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def count_eligible_profile_classes(components: List[Dict[str, Any]]) -> int:
    """Count classes with an included positive minimum."""
    return sum(
        1
        for c in components
        if is_required(c)
    )


def can_approve_golden_reference(
    total_detected: int,
    components: List[Dict[str, Any]],
) -> Tuple[bool, str]:
    """Validate whether a golden reference draft may be approved and saved."""
    if int(total_detected) <= 0:
        return False, ZERO_DETECTION_WARNING
    if count_eligible_profile_classes(components) == 0:
        return (
            False,
            "No component classes are configured for verification. "
            "Include at least one class with a positive minimum before approving.",
        )
    return True, ""


def _clear_golden_draft_state() -> None:
    st.session_state["cr_golden_sig"] = None
    st.session_state["cr_golden_result"] = None
    st.session_state["cr_golden_error"] = None
    st.session_state["cr_golden_seed_df"] = None
    st.session_state["cr_golden_total_detected"] = 0


def _get_canonical_classes(model_manager: ModelManager) -> List[str]:
    try:
        classes = model_manager.get_component_class_names()
        if classes:
            return classes
    except Exception:
        pass
    return list(FALLBACK_COMPONENT_CLASSES)


def _editor_df_to_components(df: pd.DataFrame) -> List[Dict[str, Any]]:
    components: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        cls = str(row["Component"]).strip()
        raw_qty = row["Expected Qty"]
        if pd.isna(raw_qty) or raw_qty is None or str(raw_qty).strip() == "":
            qty: Optional[int] = None
        else:
            qty_val = float(raw_qty)
            if qty_val < 0 or not qty_val.is_integer():
                raise ValueError(f"Expected quantity for '{cls}' must be a non-negative integer.")
            qty = int(qty_val)
        components.append(
            {
                "class_name": cls,
                "expected_qty": qty,
                "is_included": bool(row["Included"]),
                "notes": "" if pd.isna(row["Notes"]) else str(row["Notes"]).strip(),
            }
        )
    return components


def _components_to_editor_df(
    classes: List[str],
    existing_components: Optional[List[Dict[str, Any]]] = None,
    detected_counts: Optional[Dict[str, int]] = None,
    default_unconfigured: bool = True,
) -> pd.DataFrame:
    existing_map = {c["class_name"]: c for c in (existing_components or [])}
    rows = []
    for cls in classes:
        if cls in existing_map:
            c = existing_map[cls]
            rows.append(
                {
                    "Component": cls,
                    "Expected Qty": c.get("expected_qty"),
                    "Included": bool(c.get("is_included", True)),
                    "Notes": c.get("notes", ""),
                }
            )
        elif detected_counts is not None:
            rows.append(
                {
                    "Component": cls,
                    "Expected Qty": int(detected_counts.get(cls, 0)),
                    "Included": True,
                    "Notes": "",
                }
            )
        else:
            rows.append(
                {
                    "Component": cls,
                    "Expected Qty": None if default_unconfigured else 0,
                    "Included": True,
                    "Notes": "",
                }
            )
    df = pd.DataFrame(rows)
    df["Expected Qty"] = pd.array(df["Expected Qty"], dtype="Int64")
    return df


def _render_inventory_editor(
    df: pd.DataFrame,
    editor_key: str,
) -> pd.DataFrame:
    st.caption(
        "Positive quantities are minimums. Blank = unconfigured | 0 = no minimum | Unchecked Included = excluded."
    )
    st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
    edited = st.data_editor(
        df,
        key=editor_key,
        width="stretch",
        hide_index=True,
        num_rows="fixed",
        height=min(560, max(280, (len(df) + 1) * 35 + 16)),
        column_config={
            "Component": st.column_config.TextColumn("Component", disabled=True, width="medium"),
            "Expected Qty": st.column_config.NumberColumn(
                "Expected Quantity",
                min_value=0,
                step=1,
                format="%d",
                help="Positive quantities are minimums. Blank = unconfigured, 0 = no minimum, >0 = required minimum.",
            ),
            "Included": st.column_config.CheckboxColumn("Included", default=True),
            "Notes": st.column_config.TextColumn("Notes", width="large"),
        },
    )

    included_cfg = edited[edited["Included"] & edited["Expected Qty"].fillna(0).gt(0)]
    total_qty = int(included_cfg["Expected Qty"].sum()) if len(included_cfg) > 0 else 0
    excluded_cnt = int((~edited["Included"]).sum())
    unconf_cnt = int((edited["Included"] & edited["Expected Qty"].isna()).sum())

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_kpi_card("Required Types", int(len(included_cfg)), "Eligible for check", "#2563EB")
    with m2:
        render_kpi_card("Expected Total", total_qty, "Sum of included counts", "#0F172A")
    with m3:
        render_kpi_card("Excluded Classes", excluded_cnt, "Ignored during check", "#64748B")
    with m4:
        render_kpi_card("Unconfigured", unconf_cnt, "Blank expected quantity", "#D97706")
    st.markdown("<div style='height:0.4rem;'></div>", unsafe_allow_html=True)
    return edited


def render_pcb_profiles_page(
    profile_repo: ProfileRepository,
    model_manager: ModelManager,
    default_operator: str,
    default_conf: float = DEFAULT_CONFIDENCE,
    default_iou: float = DEFAULT_IOU,
) -> None:
    render_page_header(
        "PCB Profiles",
        "Manage reference inventories for component verification using a golden reference image or manual configuration.",
    )

    if notice := st.session_state.pop("cr_saved_notice", None):
        st.success(notice)
    if "cr_golden_nonce" not in st.session_state:
        st.session_state["cr_golden_nonce"] = 0
    if "cr_manual_nonce" not in st.session_state:
        st.session_state["cr_manual_nonce"] = 0

    canonical_classes = _get_canonical_classes(model_manager)
    comp_model_info = dict(model_manager.get_component_model_info(), device_request=model_manager.request)

    tab_browse, tab_create = st.tabs(["Saved Profiles", "Create New Profile"])

    # ------------------------------------------------------------------
    # TAB 1: BROWSE / VIEW / EDIT / DUPLICATE / ARCHIVE / DELETE
    # ------------------------------------------------------------------
    with tab_browse:
        with st.container(border=True):
            fc1, fc2, fc3, fc4 = st.columns([2.2, 1.0, 1.0, 1.0])
            with fc1:
                search_q = st.text_input("Search", placeholder="Search name, model, or revision...", key="prf_search")
            with fc2:
                status_filter = st.selectbox("Status", ["all", "approved", "draft", "archived"], key="prf_status_flt")
            with fc3:
                method_filter = st.selectbox(
                    "Reference Method",
                    ["all", "golden_image", "manual"],
                    format_func=lambda v: {"all": "All", "golden_image": "Golden Image", "manual": "Manual"}[v],
                    key="prf_method_flt",
                )
            with fc4:
                st.markdown("<div style='height:1.75rem;'></div>", unsafe_allow_html=True)
                show_archived = st.checkbox("Include archived", value=False, key="prf_show_arch")

        profiles = profile_repo.list_profiles(
            search=search_q,
            approval_status=status_filter,
            reference_method=method_filter,
            include_archived=show_archived,
        )

        if not profiles:
            render_empty_state(
                "No PCB Profiles Found",
                "Open 'Create New Profile' to register a PCB using Option A (Golden Reference Image) or Option B (Manual Configuration).",
            )
        else:
            df_list = pd.DataFrame(
                [
                    {
                        "Profile ID": p["profile_id"],
                        "PCB Name": p["name"],
                        "Revision": p["revision"],
                        "Method": "Golden" if p["reference_method"] == "golden_image" else "Manual",
                        "Classes": p["configured_class_count"],
                        "Exp Total": p["expected_total"],
                        "Defect Model": p["defect_model_name"] or "None",
                        "Status": p["approval_status"].upper(),
                    }
                    for p in profiles
                ]
            )
            st.dataframe(
                df_list,
                width="stretch",
                hide_index=True,
                column_config={
                    "Profile ID": st.column_config.TextColumn(width="small"),
                    "PCB Name": st.column_config.TextColumn(width="large"),
                    "Revision": st.column_config.TextColumn(width="small"),
                    "Method": st.column_config.TextColumn(width="small"),
                    "Classes": st.column_config.NumberColumn(width="small"),
                    "Exp Total": st.column_config.NumberColumn(width="small"),
                    "Defect Model": st.column_config.TextColumn(width="small"),
                    "Status": st.column_config.TextColumn(width="small"),
                },
            )

            st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
            option_labels = {
                f"{p['name']} — {p['revision']} [{p['profile_id']}] ({p['approval_status'].upper()})": p["profile_id"]
                for p in profiles
            }
            selected_label = st.selectbox("Select profile to inspect or manage", list(option_labels.keys()), key="prf_manage_sel")
            sel_id = option_labels[selected_label]
            profile = profile_repo.get_profile(sel_id)

            if profile:
                with st.container(border=True):
                    hc1, hc2 = st.columns([3, 1])
                    with hc1:
                        method_disp = "Golden Reference Image" if profile["reference_method"] == "golden_image" else "Manual Configuration"
                        st.markdown(
                            f"<div class='aoi-section-title' style='margin-bottom:0.2rem;'>"
                            f"{html.escape(str(profile['name']))} ({html.escape(str(profile['revision']))})</div>"
                            f"<div style='font-size:0.82rem;color:#64748B;'>"
                            f"ID: {html.escape(str(profile['profile_id']))} &nbsp;|&nbsp; Method: {html.escape(method_disp)} &nbsp;|&nbsp; "
                            f"Updated: {html.escape(str(profile['updated_at']))}</div>",
                            unsafe_allow_html=True,
                        )
                    with hc2:
                        st.markdown(
                            f"<div style='text-align:right;padding-top:0.2rem;'>"
                            f"{status_badge_html(profile['approval_status'].upper())}</div>",
                            unsafe_allow_html=True,
                        )

                if profile["golden_image_path"]:
                    ref_img = load_image_from_path(profile["golden_image_path"])
                    if ref_img is not None:
                        with st.expander("View Approved Golden Reference Image", expanded=False):
                            render_image_panel(
                                ref_img,
                                caption=f"Golden Reference: {profile['name']} ({profile['revision']})",
                                enlarge_key=f"prf_zm_{sel_id}",
                                max_height=340,
                            )

                act_view, act_edit, act_dup, act_arch = st.tabs(
                    ["View Inventory", "Edit Profile", "Duplicate", "Archive / Delete"]
                )

                with act_view:
                    rows = []
                    for c in profile["components"]:
                        if not c["is_included"]:
                            state = "EXCLUDED"
                        elif c["expected_qty"] is None:
                            state = "UNCONFIGURED"
                        elif c["expected_qty"] == 0:
                            state = "NO MINIMUM"
                        else:
                            state = "CONFIGURED"
                        rows.append(
                            {
                                "Component": c["class_name"],
                                "Expected Quantity": "—" if c["expected_qty"] is None else str(c["expected_qty"]),
                                "State": state,
                                "Notes": c["notes"],
                            }
                        )
                    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

                with act_edit:
                    ec1, ec2, ec3 = st.columns(3)
                    with ec1:
                        edit_name = st.text_input("PCB Name", value=profile["name"], key=f"ed_name_{sel_id}")
                    with ec2:
                        edit_model = st.text_input("PCB Model", value=profile["model"], key=f"ed_model_{sel_id}")
                    with ec3:
                        edit_rev = st.text_input("Revision / Version", value=profile["revision"], key=f"ed_rev_{sel_id}")

                    edit_desc = st.text_area("Description", value=profile["description"], key=f"ed_desc_{sel_id}", height=68)
                    edit_df = _components_to_editor_df(canonical_classes, existing_components=profile["components"])
                    edited_df = _render_inventory_editor(edit_df, editor_key=f"ed_tbl_{sel_id}")

                    edit_val_error = None
                    edit_comps: List[Dict[str, Any]] = []
                    try:
                        edit_comps = _editor_df_to_components(edited_df)
                        edit_eligible = count_eligible_profile_classes(edit_comps)
                        edit_inv_sig = compute_inventory_signature(edit_comps)[:12]
                    except ValueError as exc:
                        edit_val_error = str(exc)
                        edit_eligible = 0
                        edit_inv_sig = "invalid"

                    saved_inv_sig = compute_inventory_signature(profile["components"])[:12]
                    default_appr = (
                        profile["approval_status"] == "approved"
                        and (edit_name, edit_rev, edit_model) == (profile["name"], profile["revision"], profile["model"])
                        and edit_inv_sig == saved_inv_sig
                        and edit_eligible > 0
                    )
                    if edit_val_error:
                        st.error(edit_val_error)
                    elif edit_eligible == 0:
                        st.warning(
                            "No component classes are configured for verification. "
                            "Enter a positive minimum for an included class before approving this profile."
                        )

                    approve_chk = st.checkbox(
                        "Confirm and approve this reference inventory for inspection",
                        value=default_appr,
                        disabled=(edit_eligible == 0 or edit_val_error is not None),
                        key=f"ed_appr_{sel_id}_{(edit_name, edit_rev, edit_model)}_{edit_inv_sig}",
                    )
                    if st.button("Save Changes", type="primary", disabled=(edit_val_error is not None), key=f"ed_save_{sel_id}"):
                        try:
                            if approve_chk and edit_eligible == 0:
                                st.error("Cannot approve a profile with no positive minimum.")
                            else:
                                profile_repo.update_profile(
                                    profile_id=sel_id,
                                    name=edit_name,
                                    model=edit_model,
                                    revision=edit_rev,
                                    description=edit_desc,
                                    update_defect_model=False,
                                    components=edit_comps,
                                    approved=approve_chk,
                                    approved_by=default_operator if approve_chk else None,
                                )
                                st.success(f"Profile '{edit_name} ({edit_rev})' updated.")
                                st.rerun()
                        except Exception as exc:
                            st.error(f"Could not save profile: {exc}")

                with act_dup:
                    dc1, dc2 = st.columns(2)
                    with dc1:
                        dup_name = st.text_input("New PCB Name", value=profile["name"], key=f"dup_name_{sel_id}")
                    with dc2:
                        dup_rev = st.text_input("New Revision / Version", value=f"{profile['revision']}-copy", key=f"dup_rev_{sel_id}")
                    if st.button("Duplicate Profile", key=f"dup_btn_{sel_id}"):
                        try:
                            new_p = profile_repo.duplicate_profile(sel_id, new_revision=dup_rev, new_name=dup_name)
                            st.success(f"Duplicated as draft {new_p['profile_id']} — {new_p['name']} ({new_p['revision']}).")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Duplication failed: {exc}")

                with act_arch:
                    if not profile["is_archived"]:
                        if st.button("Archive Profile", key=f"arch_btn_{sel_id}"):
                            profile_repo.archive_profile(sel_id, archived=True)
                            st.success("Profile archived. Historical inspections are preserved.")
                            st.rerun()
                    else:
                        if st.button("Restore Profile", key=f"rest_btn_{sel_id}"):
                            profile_repo.archive_profile(sel_id, archived=False)
                            st.success("Profile restored as draft. Re-approve when ready.")
                            st.rerun()

                    st.markdown("---")
                    st.warning(
                        "Deleting permanently removes this profile record. Historical inspection records "
                        "remain preserved because each inspection stores its own reference snapshot."
                    )
                    confirm_del = st.checkbox(
                        f"Confirm deleting '{profile['name']} ({profile['revision']})'",
                        key=f"del_chk_{sel_id}",
                    )
                    if st.button("Delete Permanently", disabled=not confirm_del, key=f"del_btn_{sel_id}"):
                        try:
                            profile_repo.delete_profile(sel_id)
                            st.success("Profile deleted.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Delete failed: {exc}")

    # ------------------------------------------------------------------
    # TAB 2: CREATE NEW PROFILE (OPTION A: GOLDEN IMAGE | OPTION B: MANUAL)
    # ------------------------------------------------------------------
    with tab_create:
        with st.container(border=True):
            st.markdown("<div class='aoi-section-title'>Board Identification</div>", unsafe_allow_html=True)
            mc1, mc2, mc3 = st.columns(3)
            with mc1:
                new_name = st.text_input("PCB Name *", placeholder="e.g., Arduino Uno R3", key="cr_name")
            with mc2:
                new_model = st.text_input("PCB Model", placeholder="e.g., ATmega328P Dev Board", key="cr_model")
            with mc3:
                new_rev = st.text_input("Revision / Version *", placeholder="e.g., Rev 1", key="cr_rev")

            new_desc = st.text_input(
                "Description (optional)",
                placeholder="Board purpose, build variant, or notes...",
                key="cr_desc",
            )

        # Clear side-by-side Option A vs Option B selector
        oc1, oc2 = st.columns(2)
        with oc1:
            with st.container(border=True):
                st.markdown(
                    "<div style='font-size:0.72rem;font-weight:700;color:#2563EB;text-transform:uppercase;letter-spacing:0.05em;'>Option A</div>"
                    "<div class='aoi-section-title' style='margin-top:0.15rem;'>Golden Reference Image</div>"
                    "<div style='font-size:0.84rem;color:#64748B;'>Automatically detect components from a known-good PCB image and review the generated quantities before approval.</div>",
                    unsafe_allow_html=True,
                )
        with oc2:
            with st.container(border=True):
                st.markdown(
                    "<div style='font-size:0.72rem;font-weight:700;color:#2563EB;text-transform:uppercase;letter-spacing:0.05em;'>Option B</div>"
                    "<div class='aoi-section-title' style='margin-top:0.15rem;'>Manual Configuration</div>"
                    "<div style='font-size:0.84rem;color:#64748B;'>Manually specify expected component quantities without uploading a golden reference image.</div>",
                    unsafe_allow_html=True,
                )

        method_label = st.radio(
            "Select Reference Method",
            options=["Option A — Golden Reference Image", "Option B — Manual Configuration"],
            horizontal=True,
            key="cr_method",
        )

        board_sig = hashlib.sha256(repr((new_name, new_rev, new_model)).encode()).hexdigest()
        # Reset golden draft whenever reference method switches
        if st.session_state.get("cr_prev_method") != method_label:
            _clear_golden_draft_state()
            st.session_state["cr_golden_nonce"] += 1
            st.session_state["cr_manual_nonce"] += 1
            st.session_state["cr_prev_method"] = method_label

        # ---------------- OPTION A: GOLDEN REFERENCE IMAGE ----------------
        if method_label.startswith("Option A"):
            st.info(
                "Upload a known-good, fully assembled PCB image. Because automated component detection can miss "
                "or misclassify parts (~61.8% validation recall), verify and correct quantities before approving."
            )
            g_nonce = st.session_state["cr_golden_nonce"]
            with st.container(border=True):
                gc1, gc2, gc3 = st.columns([2.2, 1, 1])
                with gc1:
                    golden_file = st.file_uploader(
                        "Upload Golden Reference Image",
                        type=["png", "jpg", "jpeg", "webp", "bmp"],
                        key=f"cr_golden_upload_{g_nonce}",
                    )
                with gc2:
                    ref_conf = st.slider(
                        "Detection Confidence",
                        0.05, 0.95, float(default_conf), 0.05,
                        key=f"cr_ref_conf_{g_nonce}",
                    )
                with gc3:
                    ref_iou = st.slider(
                        "Detection IoU",
                        0.05, 0.95, float(default_iou), 0.05,
                        key=f"cr_ref_iou_{g_nonce}",
                    )

            if golden_file is None:
                if st.session_state.get("cr_golden_sig") is not None or st.session_state.get("cr_golden_result") is not None:
                    _clear_golden_draft_state()
                st.caption("Upload a golden reference PCB image above to detect and verify expected component quantities.")
            else:
                raw_bytes = golden_file.getvalue()
                file_sig = compute_golden_reference_fingerprint(
                    image_bytes=raw_bytes,
                    conf=ref_conf,
                    iou=ref_iou,
                    model_info=comp_model_info,
                )

                # Content + settings + model fingerprint change clears all stale state
                if st.session_state.get("cr_golden_sig") != file_sig:
                    _clear_golden_draft_state()
                    st.session_state["cr_golden_sig"] = file_sig

                ok_val, msg_val, pil_preview = validate_uploaded_image_file(golden_file)
                if not ok_val:
                    st.error(f"Invalid golden reference image: {msg_val}")
                    _clear_golden_draft_state()
                    st.session_state["cr_golden_sig"] = file_sig
                else:
                    if st.button("Detect Reference Components", type="primary", key="cr_detect_btn"):
                        try:
                            comp_model = model_manager.get_component_model()
                        except Exception as exc:
                            _clear_golden_draft_state()
                            st.session_state["cr_golden_sig"] = file_sig
                            st.session_state["cr_golden_error"] = f"Component model unavailable: {exc}"
                        else:
                            with st.spinner("Detecting components on golden reference image..."):
                                det_res = run_component_inspection(
                                    uploaded_image=pil_preview,
                                    component_model=comp_model,
                                    conf_slider=ref_conf,
                                    iou_slider=ref_iou,
                                    active_template={"board_name": new_name or "Golden Reference", "components": []},
                                    position_tolerance_slider=1.5,
                                    validate_image=False,
                                )
                            if not det_res.get("success", False):
                                _clear_golden_draft_state()
                                st.session_state["cr_golden_sig"] = file_sig
                                st.session_state["cr_golden_error"] = det_res.get("error") or "Reference detection failed."
                            else:
                                st.session_state["cr_detection_generation"] = st.session_state.get("cr_detection_generation", 0) + 1
                                det_total = int(det_res.get("component_statistics", {}).get("total_detected", 0))
                                st.session_state["cr_golden_error"] = None
                                st.session_state["cr_golden_result"] = det_res
                                st.session_state["cr_golden_total_detected"] = det_total
                                if det_total > 0:
                                    st.session_state["cr_golden_seed_df"] = _components_to_editor_df(
                                        canonical_classes,
                                        detected_counts=det_res.get("detected_counts", {}),
                                        default_unconfigured=False,
                                    )
                                else:
                                    st.session_state["cr_golden_seed_df"] = None

                if st.session_state.get("cr_golden_error"):
                    st.error(st.session_state["cr_golden_error"])

                gold_res = st.session_state.get("cr_golden_result")
                if gold_res and gold_res.get("success"):
                    det_total = int(st.session_state.get("cr_golden_total_detected", 0))
                    v1, v2 = st.columns(2)
                    with v1:
                        render_image_panel(
                            gold_res["original_image"],
                            caption=f"Uploaded Golden Image ({golden_file.name})",
                            title="Reference Original",
                            enlarge_key=f"cr_gorig_zm_{file_sig[:10]}",
                            max_height=340,
                        )
                    with v2:
                        render_image_panel(
                            gold_res["annotated_image"],
                            caption=f"Detected Components ({det_total} found in {gold_res['processing_time']})",
                            title="Auto-Detected Overlay",
                            enlarge_key=f"cr_gann_zm_{file_sig[:10]}",
                            max_height=340,
                        )

                    # V3 Zero-Detection Golden Reference Guard
                    if det_total == 0:
                        st.warning(ZERO_DETECTION_WARNING)
                        st.info(
                            "Golden reference approval is blocked for empty detections. "
                            "You may upload a clearer image, lower the confidence threshold above, "
                            "or switch to **Option B — Manual Configuration**."
                        )
                    else:
                        seed_df = st.session_state.get("cr_golden_seed_df")
                        if seed_df is not None:
                            st.markdown(
                                "<div class='aoi-section-title' style='margin-top:0.8rem;'>Review &amp; Correct Expected Quantities</div>",
                                unsafe_allow_html=True,
                            )
                            edited_gold_df = _render_inventory_editor(
                                seed_df,
                                editor_key=f"cr_gold_tbl_{file_sig[:16]}_{st.session_state.get('cr_detection_generation', 0)}",
                            )

                            gold_val_err = None
                            gold_comps: List[Dict[str, Any]] = []
                            try:
                                gold_comps = _editor_df_to_components(edited_gold_df)
                                gold_inv_sig = compute_inventory_signature(gold_comps)
                                can_appr, block_reason = can_approve_golden_reference(det_total, gold_comps)
                            except ValueError as exc:
                                gold_val_err = str(exc)
                                gold_inv_sig = "invalid"
                                can_appr = False
                                block_reason = gold_val_err

                            if not can_appr:
                                st.warning(block_reason)

                            # Checkbox key incorporates BOTH file fingerprint AND edited inventory signature.
                            # Editing any quantity after checking confirmation immediately requires re-confirmation!
                            confirm_key = f"cr_gold_confirm_{board_sig}_{st.session_state.get('cr_detection_generation', 0)}_{file_sig[:12]}_{gold_inv_sig[:12]}"
                            confirm_gold = st.checkbox(
                                "I have reviewed and manually confirmed these expected component quantities.",
                                disabled=not can_appr,
                                key=confirm_key,
                            )

                            if st.button(
                                "Approve & Save Golden Profile",
                                type="primary",
                                disabled=not (can_appr and confirm_gold),
                                key="cr_gold_save",
                            ):
                                try:
                                    saved = profile_repo.create_profile(
                                        name=new_name,
                                        model=new_model,
                                        revision=new_rev,
                                        description=new_desc,
                                        reference_method="golden_image",
                                        defect_model_name=None,
                                        components=gold_comps,
                                        golden_image_bytes=raw_bytes,
                                        golden_image_filename=golden_file.name,
                                        approved=True,
                                        approved_by=default_operator,
                                    )
                                    # Reset draft & increment nonce so approval can NEVER be reused for another profile
                                    _clear_golden_draft_state()
                                    st.session_state["cr_golden_nonce"] += 1
                                    st.session_state["cr_saved_notice"] = (
                                        f"Approved profile saved: {saved['name']} ({saved['revision']}) [{saved['profile_id']}]."
                                    )
                                    st.rerun()
                                except Exception as exc:
                                    st.error(f"Could not save profile: {exc}")

        # ---------------- OPTION B: MANUAL CONFIGURATION ----------------
        else:
            st.info(
                "Enter expected component quantities without a golden reference image. "
                "Classes left blank remain unconfigured; 0 means no minimum. Positive quantities are minimum requirements."
            )
            m_nonce = st.session_state["cr_manual_nonce"]
            manual_seed = _components_to_editor_df(canonical_classes, default_unconfigured=True)
            edited_manual_df = _render_inventory_editor(manual_seed, editor_key=f"cr_manual_tbl_{m_nonce}")

            manual_err = None
            manual_comps: List[Dict[str, Any]] = []
            try:
                manual_comps = _editor_df_to_components(edited_manual_df)
                manual_eligible = count_eligible_profile_classes(manual_comps)
                manual_inv_sig = compute_inventory_signature(manual_comps)[:12]
            except ValueError as exc:
                manual_err = str(exc)
                manual_eligible = 0
                manual_inv_sig = "invalid"

            if manual_err:
                st.error(manual_err)
            elif manual_eligible == 0:
                st.caption("Enter a positive minimum for an included class before approving this profile (draft saves are still permitted).")

            save_as_approved = st.checkbox(
                "Approve this manual reference inventory for inspection",
                value=False,
                disabled=(manual_eligible == 0 or manual_err is not None),
                key=f"cr_manual_approve_{board_sig}_{m_nonce}_{manual_inv_sig}",
            )
            if st.button("Save Manual Profile", type="primary", disabled=(manual_err is not None), key="cr_manual_save"):
                try:
                    if save_as_approved and manual_eligible == 0:
                        st.error("Cannot approve a manual profile with no positive minimum.")
                    else:
                        saved = profile_repo.create_profile(
                            name=new_name,
                            model=new_model,
                            revision=new_rev,
                            description=new_desc,
                            reference_method="manual",
                            defect_model_name=None,
                            components=manual_comps,
                            approved=save_as_approved,
                            approved_by=default_operator if save_as_approved else None,
                        )
                        st.session_state["cr_manual_nonce"] += 1
                        st.session_state["cr_saved_notice"] = (
                            f"Saved manual profile: {saved['name']} ({saved['revision']}) "
                            f"[{saved['profile_id']}, {saved['approval_status'].upper()}]."
                        )
                        st.rerun()
                except Exception as exc:
                    st.error(f"Could not save profile: {exc}")
