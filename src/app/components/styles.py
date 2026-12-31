import streamlit as st


def inject_global_styles() -> None:
    """
    PCB AOI Suite V3 design system CSS.
    Palette:
      Sidebar:   #0F172A
      App bg:    #F5F7FB
      Surface:   #FFFFFF
      Primary:   #2563EB
      Text:      #0F172A
      Secondary: #64748B
      Success:   #16A34A
      Warning:   #D97706
      Error:     #DC2626
      Border:    #E2E8F0
    """
    st.markdown(
        """
        <style>
            /* Global canvas */
            [data-testid="stAppViewContainer"] {
                background-color: #F5F7FB;
                color: #0F172A;
                font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            }
            header[data-testid="stHeader"] {
                background: transparent;
            }
            #MainMenu, footer, [data-testid="stAppDeployButton"] {
                visibility: hidden;
                display: none;
            }
            .block-container {
                padding-top: 1.4rem;
                padding-bottom: 2.5rem;
                max-width: 1440px;
            }

            /* Main surface containers with border */
            [data-testid="stMain"] [data-testid="stVerticalBlockBorderWrapper"] {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 12px;
                box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
            }

            /* Deep navy sidebar (#0F172A) */
            [data-testid="stSidebar"] {
                background-color: #0F172A;
                border-right: 1px solid #1E293B;
            }
            [data-testid="stSidebar"] [data-testid="stSidebarContent"] {
                padding-top: 1.1rem;
                padding-bottom: 1rem;
            }
            [data-testid="stSidebar"] hr {
                border-color: #1E293B;
                margin: 0.7rem 0;
            }

            /* Sidebar navigation buttons (no radio circles!) */
            [data-testid="stSidebar"] .stButton > button {
                width: 100%;
                justify-content: flex-start !important;
                text-align: left !important;
                border-radius: 8px !important;
                padding: 0.48rem 0.75rem !important;
                font-size: 0.88rem !important;
                font-weight: 500 !important;
                min-height: 2.35rem !important;
                margin-bottom: 0.1rem !important;
                transition: background-color 0.14s ease, border-color 0.14s ease;
                box-shadow: none !important;
            }
            [data-testid="stSidebar"] .stButton > button > div {
                justify-content: flex-start !important;
                width: 100%;
                gap: 0.55rem;
            }
            [data-testid="stSidebar"] .stButton > button[kind="secondary"] {
                background-color: transparent !important;
                border: 1px solid transparent !important;
                color: #CBD5E1 !important;
            }
            [data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {
                background-color: #1E293B !important;
                color: #FFFFFF !important;
            }
            [data-testid="stSidebar"] .stButton > button[kind="primary"] {
                background-color: #2563EB !important;
                border: 1px solid #3B82F6 !important;
                color: #FFFFFF !important;
                font-weight: 600 !important;
            }
            [data-testid="stSidebar"] .stButton > button[kind="primary"]:hover {
                background-color: #1D4ED8 !important;
            }
            [data-testid="stSidebar"] .stButton > button p,
            [data-testid="stSidebar"] .stButton > button span {
                color: inherit !important;
            }

            /* Sidebar section group labels */
            .aoi-nav-group {
                font-size: 0.67rem;
                font-weight: 700;
                letter-spacing: 0.08em;
                text-transform: uppercase;
                color: #64748B;
                margin: 0.85rem 0 0.25rem 0.45rem;
            }
            .aoi-brand {
                padding: 0.2rem 0.35rem 0.75rem 0.35rem;
                border-bottom: 1px solid #1E293B;
                margin-bottom: 0.45rem;
            }
            .aoi-brand-title {
                font-size: 1.02rem;
                font-weight: 750;
                color: #FFFFFF;
                margin: 0;
                letter-spacing: 0.03em;
            }
            .aoi-brand-sub {
                font-size: 0.75rem;
                color: #94A3B8;
                margin: 0.15rem 0 0 0;
            }
            .aoi-sidebar-footer {
                background: #162033;
                border: 1px solid #24324B;
                border-radius: 10px;
                padding: 0.7rem 0.8rem;
                font-size: 0.76rem;
                line-height: 1.5;
                color: #CBD5E1;
                margin-top: 1rem;
            }
            .aoi-sidebar-dot {
                display: inline-block;
                width: 8px;
                height: 8px;
                border-radius: 50%;
                margin-right: 6px;
                vertical-align: middle;
            }

            /* Typography helpers */
            .aoi-page-title {
                font-size: 1.5rem;
                font-weight: 700;
                color: #0F172A;
                margin: 0 0 0.15rem 0;
                letter-spacing: -0.018em;
                line-height: 1.25;
            }
            .aoi-page-subtitle {
                font-size: 0.88rem;
                color: #64748B;
                margin: 0 0 1rem 0;
                line-height: 1.4;
            }
            .aoi-section-title {
                font-size: 0.94rem;
                font-weight: 650;
                color: #0F172A;
                margin: 0 0 0.5rem 0;
                line-height: 1.3;
            }

            /* KPI Cards */
            .aoi-kpi {
                background: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-top: 3px solid #2563EB;
                border-radius: 10px;
                padding: 0.8rem 0.95rem;
                box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
                height: 100%;
                min-height: 88px;
                display: flex;
                flex-direction: column;
                justify-content: space-between;
            }
            .aoi-kpi-label {
                font-size: 0.70rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.04em;
                color: #64748B;
                margin-bottom: 0.25rem;
                white-space: nowrap;
                overflow: hidden;
                text-overflow: ellipsis;
            }
            .aoi-kpi-value {
                font-size: 1.45rem;
                font-weight: 700;
                color: #0F172A;
                line-height: 1.15;
                font-variant-numeric: tabular-nums;
                overflow-wrap: anywhere;
            }
            .aoi-kpi-sub {
                font-size: 0.72rem;
                color: #64748B;
                margin-top: 0.2rem;
                line-height: 1.25;
            }

            /* Verdict Banner */
            .aoi-verdict {
                border-radius: 12px;
                padding: 0.95rem 1.2rem;
                margin-bottom: 0.9rem;
                border: 1px solid #E2E8F0;
                display: flex;
                align-items: center;
                justify-content: space-between;
                flex-wrap: wrap;
                gap: 0.75rem;
            }
            .aoi-verdict-title {
                font-size: 1.12rem;
                font-weight: 700;
                letter-spacing: 0.015em;
                margin: 0;
            }
            .aoi-verdict-reason {
                font-size: 0.86rem;
                margin: 0.2rem 0 0 0;
                line-height: 1.4;
            }

            /* Badges */
            .aoi-badge {
                display: inline-block;
                padding: 0.16rem 0.55rem;
                border-radius: 999px;
                font-size: 0.71rem;
                font-weight: 700;
                letter-spacing: 0.025em;
                border: 1px solid transparent;
                white-space: nowrap;
            }

            /* Bounded aspect-ratio-preserving image preview box */
            .aoi-img-frame {
                background: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 10px;
                padding: 0.45rem;
                display: flex;
                align-items: center;
                justify-content: center;
                overflow: hidden;
                margin-bottom: 0.35rem;
            }
            .aoi-img-frame img {
                max-width: 100%;
                width: auto;
                height: auto;
                object-fit: contain;
                border-radius: 6px;
                display: block;
            }
            .aoi-img-caption {
                font-size: 0.76rem;
                color: #64748B;
                margin-bottom: 0.35rem;
                overflow-wrap: anywhere;
            }

            /* Empty state */
            .aoi-empty {
                background: #FFFFFF;
                border: 1px dashed #CBD5E1;
                border-radius: 12px;
                padding: 2.1rem 1.4rem;
                text-align: center;
                color: #64748B;
                margin: 0.65rem 0;
            }
            .aoi-empty h4 {
                color: #0F172A;
                margin: 0 0 0.35rem 0;
                font-size: 1.02rem;
                font-weight: 650;
            }
            .aoi-empty p {
                margin: 0;
                font-size: 0.86rem;
                line-height: 1.45;
            }

            /* Consistent main buttons */
            [data-testid="stMain"] .stButton > button,
            [data-testid="stMain"] .stDownloadButton > button {
                border-radius: 8px;
                font-weight: 600;
            }

            /* Clean Tabs */
            [data-testid="stMain"] [data-baseweb="tab-list"] {
                gap: 0.5rem;
                border-bottom: 1px solid #E2E8F0;
            }
            [data-testid="stMain"] button[data-baseweb="tab"] {
                font-weight: 600;
                font-size: 0.86rem;
                padding: 0.45rem 0.9rem;
            }

            /* Info key-value card used on Settings */
            .aoi-kv-row {
                display: flex;
                justify-content: space-between;
                align-items: flex-start;
                gap: 0.75rem;
                padding: 0.42rem 0;
                border-bottom: 1px solid #F1F5F9;
                font-size: 0.84rem;
            }
            .aoi-kv-row:last-child {
                border-bottom: none;
            }
            .aoi-kv-key {
                color: #64748B;
                font-weight: 500;
                flex-shrink: 0;
            }
            .aoi-kv-val {
                color: #0F172A;
                font-weight: 600;
                text-align: right;
                overflow-wrap: anywhere;
                word-break: break-word;
            }

            /* Responsive Recent Inspections table (DEF-04: zero status clipping) */
            .aoi-table-wrap {
                width: 100%;
                overflow-x: auto;
            }
            .aoi-table {
                width: 100%;
                border-collapse: collapse;
                font-size: 0.83rem;
                color: #0F172A;
            }
            .aoi-table th {
                text-align: left;
                font-size: 0.72rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.04em;
                color: #64748B;
                padding: 0.55rem 0.6rem;
                border-bottom: 1px solid #E2E8F0;
                background: #F8FAFC;
                white-space: nowrap;
            }
            .aoi-table td {
                padding: 0.55rem 0.6rem;
                border-bottom: 1px solid #F1F5F9;
                vertical-align: middle;
                line-height: 1.35;
            }
            .aoi-table tr:last-child td {
                border-bottom: none;
            }
            .aoi-table tr:hover td {
                background: #F8FAFC;
            }
            .aoi-table td.aoi-col-id {
                font-variant-numeric: tabular-nums;
                font-weight: 600;
                white-space: nowrap;
            }
            .aoi-table td.aoi-col-time {
                white-space: nowrap;
                color: #475569;
                font-variant-numeric: tabular-nums;
            }
            .aoi-table td.aoi-col-pcb {
                overflow-wrap: anywhere;
                min-width: 150px;
            }
            .aoi-table td.aoi-col-num,
            .aoi-table th.aoi-col-num {
                text-align: right;
                font-variant-numeric: tabular-nums;
                white-space: nowrap;
            }
            .aoi-table td.aoi-col-status {
                white-space: nowrap;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )
