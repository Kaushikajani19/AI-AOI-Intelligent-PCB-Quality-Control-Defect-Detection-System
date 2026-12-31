import base64
import html
import io
from pathlib import Path
from typing import Optional

from PIL import Image
import streamlit as st


def _pil_to_data_uri(image: Image.Image, max_dim: int = 1200) -> str:
    """Convert PIL image to a compact PNG/JPEG data URI for aspect-ratio-safe bounded previews."""
    preview = image.copy()
    if max(preview.size) > max_dim:
        preview.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    preview.convert("RGB").save(buf, format="JPEG", quality=88)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def render_image_preview_only(
    image: Optional[Image.Image],
    caption: str = "",
    max_height: int = 280,
) -> None:
    """Render a bounded-height image preview preserving original aspect ratio."""
    if image is None:
        st.info("No image available.")
        return
    uri = _pil_to_data_uri(image)
    cap_html = f"<div class='aoi-img-caption'>{html.escape(caption)}</div>" if caption else ""
    st.markdown(
        f"<div class='aoi-img-frame' style='max-height:{int(max_height)}px;'>"
        f"<img src='{uri}' alt='{html.escape(caption)}' style='max-height:{int(max_height) - 14}px;' />"
        f"</div>{cap_html}",
        unsafe_allow_html=True,
    )


def render_image_panel(
    image: Optional[Image.Image],
    caption: str,
    title: str = "",
    enlarge_key: str = "img_zoom",
    max_height: int = 340,
) -> None:
    """Display a bounded image preview with a supported full-resolution Streamlit dialog."""
    if title:
        st.markdown(f"<div class='aoi-section-title'>{html.escape(title)}</div>", unsafe_allow_html=True)
    if image is None:
        st.info("No image available.")
        return

    render_image_preview_only(image, caption=caption, max_height=max_height)
    if st.button("Enlarge Image", key=enlarge_key, icon=":material/zoom_in:", use_container_width=False):
        _open_zoom_dialog(image, caption)


@st.dialog("Inspection Image Preview", width="large")
def _open_zoom_dialog(image: Image.Image, caption: str) -> None:
    st.image(image, caption=caption, width="stretch")


def load_image_from_path(path_str: Optional[str]) -> Optional[Image.Image]:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.exists():
        return None
    try:
        return Image.open(p).convert("RGB")
    except Exception:
        return None


def load_uploaded_image(uploaded_file) -> Optional[Image.Image]:
    if uploaded_file is None:
        return None
    try:
        raw = uploaded_file.getvalue()
        return Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        return None
