import html
from typing import Dict, Optional

import streamlit as st

from src.utils.constants import STATUS_COLORS


def render_page_header(title: str, subtitle: str = "") -> None:
    sub_html = f"<p class='aoi-page-subtitle'>{html.escape(subtitle)}</p>" if subtitle else ""
    st.markdown(
        f"<h1 class='aoi-page-title'>{html.escape(title)}</h1>{sub_html}",
        unsafe_allow_html=True,
    )


def status_badge_html(status: str) -> str:
    label = str(status or "READY").upper()
    colors = STATUS_COLORS.get(label, {"bg": "#F1F5F9", "fg": "#475569", "border": "#CBD5E1"})
    return (
        f"<span class='aoi-badge' style='background:{colors['bg']};"
        f"color:{colors['fg']};border-color:{colors['border']};'>{html.escape(label)}</span>"
    )


def render_kpi_card(
    label: str,
    value: object,
    subtitle: str = "",
    accent_color: str = "#2563EB",
) -> None:
    val_str = "—" if value is None else str(value)
    sub_html = f"<div class='aoi-kpi-sub'>{html.escape(subtitle)}</div>" if subtitle else ""
    st.markdown(
        f"""
        <div class="aoi-kpi" style="border-top-color:{accent_color};">
            <div class="aoi-kpi-label">{html.escape(label)}</div>
            <div class="aoi-kpi-value">{html.escape(val_str)}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_verdict_banner(
    overall_status: str,
    reason: str,
    channel_statuses: Optional[Dict[str, str]] = None,
) -> None:
    label = str(overall_status or "READY").upper()
    colors = STATUS_COLORS.get(label, {"bg": "#F1F5F9", "fg": "#334155", "border": "#CBD5E1"})
    chips_html = ""
    if channel_statuses:
        chips = []
        for ch_label, ch_status in channel_statuses.items():
            c_html = status_badge_html(ch_status)
            chips.append(
                f"<span style='font-size:0.76rem;color:#334155;font-weight:600;margin-left:0.55rem;'>"
                f"{html.escape(ch_label)}: {c_html}</span>"
            )
        chips_html = "<div style='display:flex;align-items:center;flex-wrap:wrap;gap:0.25rem;'>" + "".join(chips) + "</div>"

    st.markdown(
        f"""
        <div class="aoi-verdict" style="background:{colors['bg']};border-color:{colors['border']};">
            <div style="flex:1;min-width:240px;">
                <div class="aoi-verdict-title" style="color:{colors['fg']};">Verdict: {html.escape(label)}</div>
                <div class="aoi-verdict-reason" style="color:{colors['fg']};">{html.escape(reason or '')}</div>
            </div>
            {chips_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, message: str) -> None:
    st.markdown(
        f"""
        <div class="aoi-empty">
            <h4>{html.escape(title)}</h4>
            <p>{html.escape(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kv_rows(rows: list) -> None:
    """Render clean key-value rows without text clipping."""
    inner = "".join(
        f"<div class='aoi-kv-row'>"
        f"<span class='aoi-kv-key'>{html.escape(str(k))}</span>"
        f"<span class='aoi-kv-val'>{html.escape(str(v))}</span>"
        f"</div>"
        for k, v in rows
    )
    st.markdown(f"<div>{inner}</div>", unsafe_allow_html=True)
