from src.utils.constants import LEGACY_POLICY
import csv
import io
import json
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image

from src.utils.constants import STATUS_PASS, STATUS_FAIL, STATUS_REVIEW_REQUIRED, STATUS_ERROR
from src.utils.logger import logger

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        Image as RLImage,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False


def _sanitize_for_json(obj: Any) -> Any:
    """Recursively remove PIL Images and non-JSON-serializable values."""
    if isinstance(obj, Image.Image):
        return f"<PIL.Image mode={obj.mode} size={obj.size[0]}x{obj.size[1]}>"
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, dict):
        return {
            str(k): _sanitize_for_json(v)
            for k, v in obj.items()
            if k not in ("comp_annotated_image", "circ_annotated_image", "original_image", "annotated_image")
        }
    if isinstance(obj, (list, tuple)):
        return [_sanitize_for_json(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


def _extract_defects(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Unify legacy 'cracks' and current 'defects' keys without duplicating items."""
    defects = data.get("defects")
    if defects is not None:
        return list(defects)
    return list(data.get("cracks", []))


def _resolve_status_hex(status: str) -> str:
    s = str(status or "").upper()
    if s == STATUS_PASS:
        return "#0f6e3a"
    if s == STATUS_FAIL:
        return "#a61b1b"
    if s == STATUS_REVIEW_REQUIRED:
        return "#9a5b00"
    if s == STATUS_ERROR:
        return "#9c1646"
    return "#334e68"


def _fmt_opt(val: Any, suffix: str = "") -> str:
    if val is None or val == "":
        return "N/A"
    return f"{val}{suffix}"


def _build_metadata_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize unified inspection report metadata from either live or DB records."""
    stats = data.get("component_statistics", {}) or {}
    dets = data.get("detected_components", []) or []
    defects = _extract_defects(data)

    expected_total = data.get("expected_total")
    if expected_total is None and "total_expected" in stats:
        expected_total = stats.get("total_expected")

    detected_total = data.get("detected_total")
    if detected_total is None:
        detected_total = stats.get("total_detected", len(dets))

    avg_conf = data.get("avg_confidence")
    if avg_conf is None:
        avg_conf = stats.get("avg_confidence")
    if avg_conf is None and dets:
        avg_conf = sum(float(d.get("confidence", 0.0)) for d in dets) / len(dets)

    proc_time = data.get("processing_time_sec")
    if proc_time is None:
        proc_str = str(data.get("processing_time", "N/A"))
    else:
        proc_str = f"{float(proc_time):.3f} sec"

    profile_name = data.get("profile_name") or data.get("profile_name_snapshot") or data.get("template_name") or "No Profile"
    revision = data.get("profile_revision") or data.get("profile_revision_snapshot") or "N/A"
    created_at = data.get("created_at") or data.get("inspection_date") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    overall_status = data.get("overall_status") or data.get("status") or "UNKNOWN"

    return {
        "project_title": "AI-Powered PCB Automated Optical Inspection (AOI) System",
        "inspection_id": data.get("inspection_id", "N/A"),
        "profile_name": profile_name,
        "profile_model": data.get("profile_model") or data.get("profile_model_snapshot") or "",
        "profile_revision": revision,
        "operator_name": data.get("operator_name") or data.get("operator") or "N/A",
        "created_at": created_at,
        "reference_method": data.get("reference_method") or data.get("reference_method_snapshot") or "none",
        "inspection_mode": data.get("inspection_mode", "combined"),
        "component_model_name": data.get("component_model_name") or "N/A",
        "defect_model_name": data.get("defect_model_name") or "N/A",
        "inference_device": data.get("inference_device") or "unknown",
        "confidence_threshold": data.get("confidence_threshold", 0.25),
        "iou_threshold": data.get("iou_threshold", 0.45),
        "expected_total": expected_total,
        "detected_total": detected_total,
        "matched_total": data.get("matched_total"),
        "missing_total": data.get("missing_total"),
        "verification_policy": data.get("verification_policy") or LEGACY_POLICY,
        "defect_count": data.get("defect_count") if data.get("defect_count") is not None else len(defects),
        "avg_confidence": avg_conf,
        "processing_time": proc_str,
        "component_status": data.get("component_status", "N/A"),
        "circuit_status": data.get("circuit_status", "N/A"),
        "overall_status": overall_status,
        "images_correspondence_confirmed": (
            "N/A"
            if data.get("images_correspondence_confirmed") is None
            else ("Confirmed (Same PCB)" if data.get("images_correspondence_confirmed") else "Not Confirmed (Independent)")
        ),
        "verdict_reason": data.get("verdict_reason") or "",
    }


def _pil_or_path_to_bytes(img_obj: Any, path_str: Optional[str]) -> Optional[bytes]:
    try:
        if isinstance(img_obj, Image.Image):
            buf = io.BytesIO()
            img_obj.save(buf, format="PNG")
            return buf.getvalue()
        if path_str and Path(path_str).exists():
            return Path(path_str).read_bytes()
    except Exception as exc:
        logger.warning(f"Failed loading annotated image for PDF export: {exc}")
    return None


class BaseReportExporter(ABC):
    """Abstract Base Class outlining the interface for all report exporters."""

    file_extension: str = ".tmp"

    @abstractmethod
    def export(self, data: Dict[str, Any], target_path: Path) -> bool:
        pass

    def export_bytes(self, data: Dict[str, Any]) -> Optional[bytes]:
        """Generate report content using a project-local temp folder (never C:\\ temp)."""
        import tempfile
        tmp_dir = Path(__file__).resolve().parent.parent.parent / "data" / "tmp_exports"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(suffix=self.file_extension, dir=str(tmp_dir), delete=False) as tf:
            tmp_path = Path(tf.name)
        try:
            if self.export(data, tmp_path) and tmp_path.exists():
                return tmp_path.read_bytes()
            return None
        finally:
            tmp_path.unlink(missing_ok=True)


class JSONReportExporter(BaseReportExporter):
    """Structured JSON inspection report exporter (strips PIL image objects)."""

    file_extension: str = ".json"

    def export(self, data: Dict[str, Any], target_path: Path) -> bool:
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            meta = _build_metadata_dict(data)
            payload = {
                "metadata": meta,
                "runtime": data.get("runtime", {}),
                "inventory_comparison": _sanitize_for_json(data.get("inventory_items", [])),
                "detected_components": _sanitize_for_json(data.get("detected_components", [])),
                "circuit_defects": _sanitize_for_json(_extract_defects(data)),
                "reference_snapshot": _sanitize_for_json(data.get("reference_snapshot", {})),
            }
            with open(target_path, "w", encoding="utf-8") as file:
                json.dump(payload, file, indent=2, ensure_ascii=False)
            logger.info(f"JSON Report successfully exported to: {target_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to export JSON report: {e}")
            return False


class CSVReportExporter(BaseReportExporter):
    """Flat CSV inspection report containing metadata, inventory comparison, detections, and defects."""

    file_extension: str = ".csv"

    def export(self, data: Dict[str, Any], target_path: Path) -> bool:
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            meta = _build_metadata_dict(data)
            inv_items = data.get("inventory_items", [])
            dets = data.get("detected_components", [])
            defects = _extract_defects(data)

            with open(target_path, "w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                # Metadata section
                writer.writerow(["SECTION", "KEY", "VALUE"])
                for k, v in meta.items():
                    val = f"{v * 100.0:.2f}%" if (k == "avg_confidence" and isinstance(v, (int, float))) else v
                    writer.writerow(["METADATA", k, val])
                writer.writerow([])

                # Inventory comparison section
                writer.writerow(["SECTION", "Component", "Expected", "Detected", "Satisfied", "Missing", "Status", "Notes"])
                for item in inv_items:
                    writer.writerow([
                        "INVENTORY",
                        item.get("class_name", ""),
                        "" if item.get("expected_qty") is None else item.get("expected_qty"),
                        item.get("detected_qty", 0),
                        item.get("matched_qty", 0),
                        item.get("missing_qty", 0),
                        item.get("item_status", ""),
                        item.get("notes", ""),
                    ])
                writer.writerow([])

                # Raw detections & defects ledger
                writer.writerow(["SECTION", "ID", "Class Name", "Class ID", "Confidence", "X1", "Y1", "X2", "Y2", "Center (x%, y%)"])
                for idx, d in enumerate(dets, start=1):
                    writer.writerow([
                        "COMPONENT_DETECTION",
                        d.get("detection_id", d.get("id", f"DET_{idx:02d}")),
                        d.get("class_name", d.get("type", "Unknown")),
                        d.get("class_id", -1),
                        f"{float(d.get('confidence', 0.0)) * 100.0:.2f}%",
                        f"{float(d.get('x1', 0.0)):.1f}",
                        f"{float(d.get('y1', 0.0)):.1f}",
                        f"{float(d.get('x2', 0.0)):.1f}",
                        f"{float(d.get('y2', 0.0)):.1f}",
                        f"({float(d.get('center_x_pct', 0.0)):.2f}%, {float(d.get('center_y_pct', 0.0)):.2f}%)",
                    ])
                for idx, d in enumerate(defects, start=1):
                    writer.writerow([
                        "CIRCUIT_DEFECT",
                        d.get("id", f"DEF_{idx:02d}"),
                        d.get("class_name", "Unknown"),
                        d.get("class_id", -1),
                        f"{float(d.get('confidence', 0.0)) * 100.0:.2f}%",
                        f"{float(d.get('x1', 0.0)):.1f}",
                        f"{float(d.get('y1', 0.0)):.1f}",
                        f"{float(d.get('x2', 0.0)):.1f}",
                        f"{float(d.get('y2', 0.0)):.1f}",
                        f"({float(d.get('center_x_pct', 0.0)):.2f}%, {float(d.get('center_y_pct', 0.0)):.2f}%)",
                    ])

            logger.info(f"CSV Report successfully exported to: {target_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to export CSV report: {e}")
            return False


class PDFReportExporter(BaseReportExporter):
    """Formal industrial PDF QC report generator using ReportLab with embedded annotated images."""

    file_extension: str = ".pdf"

    def export(self, data: Dict[str, Any], target_path: Path) -> bool:
        if not REPORTLAB_AVAILABLE:
            logger.error("ReportLab library not available. Skipping PDF generation.")
            return False

        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            meta = _build_metadata_dict(data)
            inv_items = data.get("inventory_items", [])
            defects = _extract_defects(data)

            doc = SimpleDocTemplate(
                str(target_path),
                pagesize=letter,
                rightMargin=36,
                leftMargin=36,
                topMargin=36,
                bottomMargin=36,
            )
            story = []
            styles = getSampleStyleSheet()

            title_style = ParagraphStyle(
                "DocTitle",
                parent=styles["Heading1"],
                fontSize=16,
                leading=20,
                textColor=colors.HexColor("#0f1e36"),
                spaceAfter=4,
            )
            subtitle_style = ParagraphStyle(
                "DocSub",
                parent=styles["Normal"],
                fontSize=9,
                leading=12,
                textColor=colors.HexColor("#475569"),
                spaceAfter=10,
            )
            h2_style = ParagraphStyle(
                "SectionHeader",
                parent=styles["Heading2"],
                fontSize=11,
                leading=14,
                textColor=colors.HexColor("#0f1e36"),
                spaceBefore=12,
                spaceAfter=5,
            )
            body_style = ParagraphStyle(
                "BodyTextCustom",
                parent=styles["BodyText"],
                fontSize=8.5,
                leading=11,
                textColor=colors.HexColor("#1e293b"),
            )

            # Title & Verdict Banner
            story.append(Paragraph("PCB AUTOMATED OPTICAL INSPECTION (AOI) REPORT", title_style))
            story.append(Paragraph(meta["project_title"], subtitle_style))

            status_hex = _resolve_status_hex(meta["overall_status"])
            verdict_html = (
                f"<font color='{status_hex}' size='12'><b>FINAL VERDICT: {meta['overall_status']}</b></font><br/>"
                f"<font color='#334155' size='8.5'>{meta['verdict_reason'] or 'No additional verdict notes.'}</font>"
            )
            verdict_tbl = Table([[Paragraph(verdict_html, body_style)]], colWidths=[540])
            verdict_tbl.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                    ("BOX", (0, 0), (-1, -1), 1.0, colors.HexColor(status_hex)),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ])
            )
            story.append(verdict_tbl)
            story.append(Spacer(1, 10))

            # Metadata grid
            avg_conf_str = (
                f"{float(meta['avg_confidence']) * 100.0:.1f}%"
                if isinstance(meta["avg_confidence"], (int, float))
                else "N/A"
            )
            meta_rows = [
                [
                    Paragraph("<b>Inspection ID:</b>", body_style), Paragraph(str(meta["inspection_id"]), body_style),
                    Paragraph("<b>Date / Time:</b>", body_style), Paragraph(str(meta["created_at"]), body_style),
                ],
                [
                    Paragraph("<b>PCB Profile:</b>", body_style), Paragraph(f"{meta['profile_name']} ({meta['profile_revision']})", body_style),
                    Paragraph("<b>Operator:</b>", body_style), Paragraph(str(meta["operator_name"]), body_style),
                ],
                [
                    Paragraph("<b>Reference Method:</b>", body_style), Paragraph(str(meta["reference_method"]), body_style),
                    Paragraph("<b>Inspection Mode:</b>", body_style), Paragraph(str(meta["inspection_mode"]), body_style),
                ],
                [
                    Paragraph("<b>Component Model:</b>", body_style), Paragraph(str(meta["component_model_name"]), body_style),
                    Paragraph("<b>Defect Model:</b>", body_style), Paragraph(str(meta["defect_model_name"]), body_style),
                ],
                [
                    Paragraph("<b>Conf / IoU:</b>", body_style), Paragraph(f"{meta['confidence_threshold']} / {meta['iou_threshold']}", body_style),
                    Paragraph("<b>Device / Time:</b>", body_style), Paragraph(f"{meta['inference_device']} / {meta['processing_time']}", body_style),
                ],
                [
                    Paragraph("<b>CH-01 Status:</b>", body_style), Paragraph(str(meta["component_status"]), body_style),
                    Paragraph("<b>CH-02 Status:</b>", body_style), Paragraph(str(meta["circuit_status"]), body_style),
                ],
                [
                    Paragraph("<b>Same PCB Confirmed:</b>", body_style), Paragraph(str(meta["images_correspondence_confirmed"]), body_style),
                    Paragraph("Verification Policy", body_style), Paragraph(str(meta["verification_policy"]), body_style),
                ],
            ]
            meta_tbl = Table(meta_rows, colWidths=[105, 165, 105, 165])
            meta_tbl.setStyle(
                TableStyle([
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ])
            )
            story.append(meta_tbl)

            # Summary KPIs row
            story.append(Paragraph("Inspection Summary Metrics", h2_style))
            kpi_data = [
                ["Expected", "Detected", "Satisfied", "Suspected Missing", "Defects", "Avg Conf"],
                [
                    _fmt_opt(meta["expected_total"]),
                    _fmt_opt(meta["detected_total"]),
                    _fmt_opt(meta["matched_total"]),
                    _fmt_opt(meta["missing_total"]),
                    _fmt_opt(meta["defect_count"]),
                    avg_conf_str,
                ],
            ]
            kpi_tbl = Table(kpi_data, colWidths=[82, 82, 82, 116, 84, 94])
            kpi_tbl.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f1e36")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ])
            )
            story.append(kpi_tbl)

            # Class-Wise Inventory Comparison Table
            story.append(Paragraph(f"Class-Wise Component Inventory ({len(inv_items)} classes)", h2_style))
            if inv_items:
                inv_rows = [["Component", "Expected", "Detected", "Satisfied", "Missing", "Status"]]
                for item in inv_items:
                    inv_rows.append([
                        str(item.get("class_name", "")),
                        "-" if item.get("expected_qty") is None else str(item.get("expected_qty")),
                        str(item.get("detected_qty", 0)),
                        str(item.get("matched_qty", 0)),
                        str(item.get("missing_qty", 0)),
                        str(item.get("item_status", "")),
                    ])
                inv_tbl = Table(inv_rows, colWidths=[130, 70, 70, 70, 70, 130])
                inv_tbl.setStyle(
                    TableStyle([
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ALIGN", (1, 0), (-2, -1), "CENTER"),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                    ])
                )
                story.append(inv_tbl)
            else:
                story.append(Paragraph("No component inventory rows recorded for this inspection.", body_style))

            detections = data.get("detected_components") or []
            if detections:
                story.append(Paragraph(f"Detected Components ({len(detections)})", h2_style))
                observed = [["Detection ID", "Class ID", "Class", "Confidence", "Box (x1, y1, x2, y2)"]]
                for d in detections:
                    observed.append([
                        d.get("detection_id") or d.get("id", ""),
                        str(d.get("class_id", "")), d.get("class_name", d.get("type", "")),
                        f"{float(d.get('confidence', 0)):.4f}",
                        ", ".join(f"{float(d.get(k, 0)):.1f}" for k in ("x1", "y1", "x2", "y2")),
                    ])
                table = Table(observed, colWidths=[90, 55, 110, 80, 205], repeatRows=1)
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ]))
                story.append(table)

            # Circuit Defects Table
            story.append(Paragraph(f"Circuit Defects ({len(defects)})", h2_style))
            if defects:
                def_rows = [["Defect ID", "Class ID", "Defect Class", "Confidence", "Bounding Box (x1, y1, x2, y2)"]]
                for d in defects:
                    bbox = f"({float(d.get('x1', 0)):.1f}, {float(d.get('y1', 0)):.1f}, {float(d.get('x2', 0)):.1f}, {float(d.get('y2', 0)):.1f})"
                    def_rows.append([
                        str(d.get("id", "N/A")),
                        str(d.get("class_id", -1)),
                        str(d.get("class_name", "Unknown")),
                        f"{float(d.get('confidence', 0.0)) * 100.0:.1f}%",
                        bbox,
                    ])
                def_tbl = Table(def_rows, colWidths=[115, 55, 110, 70, 190])
                def_tbl.setStyle(
                    TableStyle([
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#fee2e2")),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ALIGN", (1, 0), (1, -1), "CENTER"),
                        ("ALIGN", (3, 0), (3, -1), "CENTER"),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#fca5a5")),
                        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                    ])
                )
                story.append(def_tbl)
            else:
                story.append(Paragraph("No circuit defects recorded for this inspection.", body_style))

            # Embedded Annotated Images (when available)
            comp_bytes = _pil_or_path_to_bytes(data.get("comp_annotated_image"), data.get("comp_annotated_path"))
            circ_bytes = _pil_or_path_to_bytes(data.get("circ_annotated_image"), data.get("circ_annotated_path"))

            if comp_bytes or circ_bytes:
                story.append(Paragraph("Annotated Inspection Images", h2_style))
                img_cells = []
                if comp_bytes:
                    rl_comp = RLImage(io.BytesIO(comp_bytes), width=3.5 * inch, height=2.6 * inch, kind="proportional")
                    img_cells.append([Paragraph("<b>CH-01: Component Detections</b>", body_style), rl_comp])
                if circ_bytes:
                    rl_circ = RLImage(io.BytesIO(circ_bytes), width=3.5 * inch, height=2.6 * inch, kind="proportional")
                    img_cells.append([Paragraph("<b>CH-02: Circuit Defect Detections</b>", body_style), rl_circ])
                for pair in img_cells:
                    story.append(pair[0])
                    story.append(Spacer(1, 3))
                    story.append(pair[1])
                    story.append(Spacer(1, 8))

            story.append(Spacer(1, 8))
            story.append(
                Paragraph(
                    "Note: Component verification is class-wise and count-based only. It does not determine the exact physical location of suspected missing components.",
                    ParagraphStyle("Note", parent=body_style, fontSize=7.5, textColor=colors.HexColor("#64748b")),
                )
            )

            doc.build(story)
            logger.info(f"PDF Report successfully exported to: {target_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to export PDF report: {e}")
            return False


class ExcelReportExporter(BaseReportExporter):
    """Multi-sheet Excel (.xlsx) exporter: Summary, Inventory Comparison, Detected Components, Circuit Defects."""

    file_extension: str = ".xlsx"

    def export(self, data: Dict[str, Any], target_path: Path) -> bool:
        try:
            import pandas as pd
            target_path.parent.mkdir(parents=True, exist_ok=True)
            meta = _build_metadata_dict(data)
            inv_items = data.get("inventory_items", [])
            dets = data.get("detected_components", [])
            defects = _extract_defects(data)

            # Sheet 1: Summary
            summary_rows = []
            for k, v in meta.items():
                label = k.replace("_", " ").title()
                val = f"{v * 100.0:.2f}%" if (k == "avg_confidence" and isinstance(v, (int, float))) else v
                summary_rows.append({"Field": label, "Value": val})
            df_summary = pd.DataFrame(summary_rows)

            # Sheet 2: Inventory Comparison
            inv_rows = [
                {
                    "Component": item.get("class_name", ""),
                    "Expected": item.get("expected_qty"),
                    "Detected": item.get("detected_qty", 0),
                    "Satisfied": item.get("matched_qty", 0),
                    "Missing": item.get("missing_qty", 0),
                    "Included": bool(item.get("is_included", True)),
                    "Configured": bool(item.get("is_configured", True)),
                    "Status": item.get("item_status", ""),
                    "Notes": item.get("notes", ""),
                }
                for item in inv_items
            ]
            df_inv = pd.DataFrame(inv_rows) if inv_rows else pd.DataFrame(
                columns=["Component", "Expected", "Detected", "Satisfied", "Missing", "Included", "Configured", "Status", "Notes"]
            )

            # Sheet 3: Detected Components
            det_rows = [
                {
                    "#": idx,
                    "Detection ID": d.get("detection_id", d.get("id", f"DET_{idx:02d}")),
                    "Class Name": d.get("class_name", d.get("type", "Unknown")),
                    "Class ID": d.get("class_id", -1),
                    "Confidence": round(float(d.get("confidence", 0.0)), 4),
                    "X1": round(float(d.get("x1", 0.0)), 1),
                    "Y1": round(float(d.get("y1", 0.0)), 1),
                    "X2": round(float(d.get("x2", 0.0)), 1),
                    "Y2": round(float(d.get("y2", 0.0)), 1),
                    "Center X (%)": round(float(d.get("center_x_pct", 0.0)), 2),
                    "Center Y (%)": round(float(d.get("center_y_pct", 0.0)), 2),
                }
                for idx, d in enumerate(dets, start=1)
            ]
            df_dets = pd.DataFrame(det_rows) if det_rows else pd.DataFrame(
                columns=["#", "Detection ID", "Class Name", "Class ID", "Confidence", "X1", "Y1", "X2", "Y2", "Center X (%)", "Center Y (%)"]
            )

            # Sheet 4: Circuit Defects
            def_rows = [
                {
                    "Defect ID": d.get("id", f"DEF_{idx:02d}"),
                    "Class ID": d.get("class_id", -1),
                    "Defect Class": d.get("class_name", "Unknown"),
                    "Confidence": round(float(d.get("confidence", 0.0)), 4),
                    "X1": round(float(d.get("x1", 0.0)), 1),
                    "Y1": round(float(d.get("y1", 0.0)), 1),
                    "X2": round(float(d.get("x2", 0.0)), 1),
                    "Y2": round(float(d.get("y2", 0.0)), 1),
                    "Center X (%)": round(float(d.get("center_x_pct", 0.0)), 2),
                    "Center Y (%)": round(float(d.get("center_y_pct", 0.0)), 2),
                }
                for idx, d in enumerate(defects, start=1)
            ]
            df_defects = pd.DataFrame(def_rows) if def_rows else pd.DataFrame(
                columns=["Defect ID", "Class ID", "Defect Class", "Confidence", "X1", "Y1", "X2", "Y2", "Center X (%)", "Center Y (%)"]
            )

            with pd.ExcelWriter(str(target_path), engine="openpyxl") as writer:
                df_summary.to_excel(writer, sheet_name="Summary", index=False)
                df_inv.to_excel(writer, sheet_name="Inventory Comparison", index=False)
                df_dets.to_excel(writer, sheet_name="Detected Components", index=False)
                df_defects.to_excel(writer, sheet_name="Circuit Defects", index=False)

                # Auto-size columns reasonably
                for ws in writer.sheets.values():
                    for col_cells in ws.columns:
                        max_len = max((len(str(c.value)) if c.value is not None else 0) for c in col_cells)
                        ws.column_dimensions[col_cells[0].column_letter].width = min(48, max(12, max_len + 3))

            logger.info(f"Excel Report successfully exported to: {target_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to export Excel report: {e}")
            return False


class ReportExporterFactory:
    """Factory to resolve the appropriate exporter based on format suffix."""

    @staticmethod
    def get_exporter(format_suffix: str) -> BaseReportExporter:
        clean_suffix = format_suffix.strip().lower().replace(".", "")
        if clean_suffix == "json":
            return JSONReportExporter()
        elif clean_suffix == "csv":
            return CSVReportExporter()
        elif clean_suffix in ("xlsx", "excel", "xls"):
            return ExcelReportExporter()
        elif clean_suffix == "pdf":
            return PDFReportExporter()
        else:
            raise ValueError(f"No exporter implementation mapped for format suffix: '{format_suffix}'")
