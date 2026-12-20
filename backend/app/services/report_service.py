from datetime import datetime, timezone
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional, Tuple
import uuid

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from fastapi import HTTPException, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.core.categories import get_category_label
from app.core.datetime_utils import format_ist_datetime
from app.schemas.auth import UserPublic
from app.schemas.report import (
    GeneratedReportRecord,
    ReportGenerateRequest,
    ReportPreliminaryStatus,
    ScanReportsOverviewResponse,
    SupportingAttachmentRecord,
)
from app.services import evidence_service, product_service, rule_kb_service, storage_service
from app.services.evidence_annotator import analyze_font_and_contrast, render_annotated_evidence_images

NAVY_HEX = "#0F1E36"
GOLD_HEX = "#C89B3C"
SLATE_HEX = "#F4F6F9"


def determine_preliminary_status(scan_doc: Dict[str, Any]) -> ReportPreliminaryStatus:
    ocr_res = scan_doc.get("ocr_results")
    findings = scan_doc.get("evidence_findings") or []
    if not ocr_res or len(findings) == 0:
        return ReportPreliminaryStatus.INCOMPLETE_INSPECTION

    potential_issues = sum(1 for f in findings if f.get("visual_indicator") == "POTENTIAL_ISSUE")
    unreadable = sum(1 for f in findings if f.get("visual_indicator") == "UNREADABLE")
    not_detected = sum(1 for f in findings if f.get("visual_indicator") == "NOT_DETECTED")
    review_req = sum(1 for f in findings if f.get("visual_indicator") == "REVIEW_REQUIRED")
    extracted = scan_doc.get("extracted_declarations") or {}
    corrected = scan_doc.get("corrected_declarations") or {}
    has_conflicts = any(d.get("has_conflict") for k, d in extracted.items() if k not in corrected)

    if potential_issues > 0 or has_conflicts:
        return ReportPreliminaryStatus.POTENTIAL_ISSUES_FOUND
    if unreadable > 0 or review_req > 0 or not_detected > 0:
        return ReportPreliminaryStatus.MANUAL_REVIEW_REQUIRED
    return ReportPreliminaryStatus.PRELIMINARY_PASS


def _scaled_image_dims(img_path: Path, max_w_in: float = 5.8, max_h_in: float = 3.2) -> Tuple[float, float]:
    with PILImage.open(img_path) as im:
        w, h = im.size
    if w <= 0 or h <= 0:
        return max_w_in, max_h_in
    ratio = min(max_w_in / float(w), max_h_in / float(h))
    return round(w * ratio, 3), round(h * ratio, 3)


def _prepare_embed_image(
    src_path: Path,
    embed_cache: Dict[str, Path],
    thumb_dir: Optional[Path],
    max_dim: int = 640,
) -> Path:
    """Return a report-ready image (downscaled proportionally if oversized) preserving aspect ratio."""
    key = str(src_path)
    if key in embed_cache and embed_cache[key].exists():
        return embed_cache[key]
    if not thumb_dir or not src_path.exists():
        return src_path
    with PILImage.open(src_path) as im:
        w, h = im.size
        is_jpeg = src_path.suffix.lower() in (".jpg", ".jpeg") and im.mode == "RGB"
        if max(w, h) <= max_dim and is_jpeg:
            embed_cache[key] = src_path
            return src_path
        thumb_dir.mkdir(parents=True, exist_ok=True)
        out_path = thumb_dir / f"{uuid.uuid4().hex[:12]}.jpg"
        resized = im.convert("RGB")
        if max(w, h) > max_dim:
            resized.thumbnail((max_dim, max_dim), PILImage.Resampling.BILINEAR)
        resized.save(out_path, format="JPEG", quality=86, optimize=False)
        embed_cache[key] = out_path
        return out_path


def _assemble_report_context(
    scan_doc: Dict[str, Any],
    rules: List[Dict[str, Any]],
    report_id: str,
    version: int,
    preliminary_status: ReportPreliminaryStatus,
    actor_user: UserPublic,
    reason: str,
    custom_limitations: Optional[str],
    annotated_paths: Dict[str, Path],
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    findings = scan_doc.get("evidence_findings") or []
    extracted = scan_doc.get("extracted_declarations") or {}
    corrected = scan_doc.get("corrected_declarations") or {}
    pdp_area, req_min_mm, font_obs = analyze_font_and_contrast(scan_doc)

    reviewer_confirmed_count = sum(1 for f in findings if f.get("manual_updated_by"))
    automated_count = len(findings) - reviewer_confirmed_count

    missing_or_uncertain = [
        d
        for k, d in extracted.items()
        if d.get("status") in ("NOT_FOUND", "UNREADABLE", "NEEDS_MANUAL_REVIEW", "CONFLICT_DETECTED")
        and k not in corrected
    ]

    inspector = scan_doc.get("inspector") or {
        "email": scan_doc.get("created_by"),
        "full_name": scan_doc.get("created_by"),
        "role": "inspector",
    }

    conf_assessment = evidence_service._compute_confidence_assessment(scan_doc, findings).model_dump(mode="json")

    loc = scan_doc.get("location") or {}
    perm_st = str(loc.get("permission_status") or "not_requested")
    if loc.get("latitude") is not None and loc.get("longitude") is not None and perm_st == "granted":
        acc = f" (±{round(float(loc['accuracy_meters']))}m)" if loc.get("accuracy_meters") is not None else ""
        lbl = f"{loc['location_label']} — " if loc.get("location_label") else ""
        location_summary = f"{lbl}{float(loc['latitude']):.5f}, {float(loc['longitude']):.5f}{acc}"
    elif loc.get("location_label"):
        location_summary = f"{loc['location_label']} ({perm_st})"
    elif perm_st == "denied":
        location_summary = "Location permission denied by operator"
    elif perm_st == "unavailable":
        location_summary = "Location unavailable on device"
    else:
        location_summary = "DATA NOT AVAILABLE (Not requested)"

    return {
        "report_id": report_id,
        "version": version,
        "generated_at": format_ist_datetime(now),
        "generated_by": f"{actor_user.full_name} ({actor_user.email}, {actor_user.role.value})",
        "generation_reason": reason,
        "preliminary_status": preliminary_status.value,
        "scan_id": scan_doc["scan_id"],
        "inspection_id": scan_doc.get("inspection_id") or scan_doc["scan_id"],
        "product_id": scan_doc.get("product_id") or "N/A",
        "rule_set_snapshot_id": scan_doc["rule_set_snapshot_id"],
        "inspection_date": format_ist_datetime(scan_doc.get("inspection_date") or scan_doc.get("created_at")),
        "inspection_status": scan_doc.get("inspection_status", "OPEN"),
        "inspector": inspector,
        "location_summary": location_summary,
        "product_context": scan_doc.get("product_context") or {},
        "calibration": scan_doc.get("calibration") or {},
        "provenance": scan_doc.get("provenance") or {},
        "images": scan_doc.get("images") or [],
        "annotated_paths": annotated_paths,
        "supporting_attachments": scan_doc.get("supporting_attachments") or [],
        "extracted": extracted,
        "corrected": corrected,
        "rules": [r for r in rules if rule_kb_service.is_rule_currently_effective(r)],
        "findings": findings,
        "automated_findings_count": automated_count,
        "reviewer_confirmed_count": reviewer_confirmed_count,
        "missing_or_uncertain": missing_or_uncertain,
        "pdp_area_cm2": pdp_area,
        "req_min_mm": req_min_mm,
        "font_obs": font_obs,
        "confidence": conf_assessment,
        "comments": scan_doc.get("inspector_comments") or [],
        "notes": scan_doc.get("inspection_notes") or [],
        "custom_limitations": custom_limitations,
    }


# ---------------- PDF GENERATION (ReportLab) ---------------- #


class _NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, header_title: str = "", footer_left: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: List[dict] = []
        self._header_title = header_title
        self._footer_left = footer_left

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(num_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, page_count: int):
        page_num = self._pageNumber
        width, height = A4
        self.saveState()
        # Header bar on pages > 1 (page 1 is the cover page)
        if page_num > 1:
            self.setFillColor(colors.HexColor(NAVY_HEX))
            self.rect(0, height - 36, width, 36, stroke=0, fill=1)
            self.setFillColor(colors.HexColor(GOLD_HEX))
            self.rect(0, height - 38, width, 2, stroke=0, fill=1)
            self.setFillColor(colors.white)
            self.setFont("Helvetica-Bold", 8.5)
            self.drawString(40, height - 23, self._header_title)

        # Footer on all pages
        self.setStrokeColor(colors.HexColor(GOLD_HEX))
        self.setLineWidth(1)
        self.line(40, 38, width - 40, 38)
        self.setFillColor(colors.HexColor("#475569"))
        self.setFont("Helvetica", 8)
        self.drawString(40, 24, self._footer_left)
        self.drawRightString(width - 40, 24, f"Page {page_num} of {page_count}")
        self.restoreState()


def _pdf_table(data: List[List[Any]], col_widths: List[float]) -> Table:
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY_HEX)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(SLATE_HEX)]),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    return tbl


def _generate_pdf(ctx: Dict[str, Any], out_path: Path) -> None:
    styles = getSampleStyleSheet()
    h_sec = ParagraphStyle("HSec", parent=styles["Heading2"], textColor=colors.HexColor(NAVY_HEX), spaceBefore=10, spaceAfter=5, fontSize=12)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=8.5, leading=11.5, textColor=colors.HexColor("#1E293B"))
    cell = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=7.8, leading=10)
    cover_title = ParagraphStyle("CoverTitle", parent=styles["Title"], textColor=colors.HexColor(NAVY_HEX), fontSize=22, spaceAfter=6)
    cover_sub = ParagraphStyle("CoverSub", parent=styles["Normal"], textColor=colors.HexColor(GOLD_HEX), fontSize=11, fontName="Helvetica-Bold")
    disclaimer_style = ParagraphStyle("Disc", parent=styles["Normal"], fontSize=8.5, leading=12, textColor=colors.HexColor("#7C2D12"), backColor=colors.HexColor("#FEF3C7"), borderPadding=8)

    story: List[Any] = []

    # 1. Cover Page
    cover_banner = Table(
        [[Paragraph("<b><font color='#FFFFFF' size='14'>NYAYA VISION</font></b><br/><font color='#DDB75F' size='9'>Legal Metrology Packaged Commodity Compliance Screening System</font>", body)]],
        colWidths=[7.1 * inch],
    )
    cover_banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(NAVY_HEX)),
        ("LINEBELOW", (0, 0), (-1, -1), 3, colors.HexColor(GOLD_HEX)),
        ("TOPPADDING", (0, 0), (-1, -1), 14),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
    ]))
    story.extend([cover_banner, Spacer(1, 18)])
    story.append(Paragraph("PRELIMINARY COMPLIANCE SCREENING REPORT", cover_title))
    story.append(Paragraph(f"Overall Preliminary Assessment: {ctx['preliminary_status']}", cover_sub))
    story.append(Spacer(1, 12))

    meta_rows = [
        [Paragraph("<b>Field</b>", cell), Paragraph("<b>Recorded Value</b>", cell)],
        [Paragraph("Report ID & Version", cell), Paragraph(f"{ctx['report_id']} (Version v{ctx['version']})", cell)],
        [Paragraph("Unique Inspection ID", cell), Paragraph(ctx["inspection_id"], cell)],
        [Paragraph("Unique Scan ID", cell), Paragraph(ctx["scan_id"], cell)],
        [Paragraph("Product ID & Name", cell), Paragraph(f"{ctx['product_id']} — {ctx['product_context'].get('product_name', '')}", cell)],
        [Paragraph("Rule Set Snapshot ID", cell), Paragraph(ctx["rule_set_snapshot_id"], cell)],
        [Paragraph("Inspection Date & Status", cell), Paragraph(f"{ctx['inspection_date']} ({ctx['inspection_status']})", cell)],
        [Paragraph("Assigned Inspector", cell), Paragraph(f"{ctx['inspector'].get('full_name')} ({ctx['inspector'].get('email')})", cell)],
        [Paragraph("Inspection Location", cell), Paragraph(ctx.get("location_summary", "DATA NOT AVAILABLE"), cell)],
        [Paragraph("Report Generated By / At", cell), Paragraph(f"{ctx['generated_by']} at {ctx['generated_at']}", cell)],
        [Paragraph("Generation Reason", cell), Paragraph(ctx["generation_reason"], cell)],
    ]
    story.append(_pdf_table(meta_rows, [2.1 * inch, 5.0 * inch]))
    story.append(Spacer(1, 16))

    story.append(Paragraph(
        "<b>IMPORTANT LEGAL & TECHNICAL DISCLAIMER:</b> This document is an automated + human-assisted preliminary screening report generated by NYAYA VISION. "
        "It is <b>NOT an official Government of India certificate</b>, statutory notice, or binding legal determination. "
        "A product must <b>never</b> be labeled illegal solely from OCR output. Automated findings and reviewer-confirmed findings are explicitly separated below.",
        disclaimer_style,
    ))
    story.append(PageBreak())

    # 2, 3, 4. Product & Inspection Metadata
    story.append(Paragraph("1. Inspection, Inspector & Product Information", h_sec))
    pc = ctx["product_context"]
    cal = ctx["calibration"]
    prov = ctx.get("provenance") or {}
    perm_val = prov.get("usage_permitted")
    perm_txt = "Yes (Permitted)" if perm_val is True else "No / Unconfirmed" if perm_val is False else "DATA NOT AVAILABLE"
    prod_rows = [
        [Paragraph("<b>Attribute</b>", cell), Paragraph("<b>Value</b>", cell)],
        [Paragraph("Product / Brand / Category", cell), Paragraph(f"{pc.get('product_name')} | Brand: {pc.get('brand') or 'DATA NOT AVAILABLE'} | Category: {get_category_label(pc.get('category'))}", cell)],
        [
            Paragraph("Manufacturer / Origin / Lot / Package", cell),
            Paragraph(
                f"Mfg/Packer/Importer: {pc.get('manufacturer_or_packer') or 'DATA NOT AVAILABLE'} | "
                f"Batch/Lot: {pc.get('batch_lot_number') or 'DATA NOT AVAILABLE'} | "
                f"Country of Origin: {pc.get('country_of_origin') or 'DATA NOT AVAILABLE'} | "
                f"Package Type: {pc.get('package_type') or 'DATA NOT AVAILABLE'}",
                cell,
            ),
        ],
        [Paragraph("Statutory Scope Flags", cell), Paragraph(f"Imported={pc.get('is_imported')} | Food={pc.get('is_food')} | E-Commerce={pc.get('is_ecommerce')} | Small Pack<=10g/ml={pc.get('is_small_pack')} | Pan Masala={pc.get('is_pan_masala')}", cell)],
        [Paragraph("Calibration Mode", cell), Paragraph(f"Mode={cal.get('mode', 'none')} | PDP Area={ctx['pdp_area_cm2'] or 'DATA NOT AVAILABLE'} cm² | Rule 7 Min={ctx['req_min_mm'] or 'DATA NOT AVAILABLE'} mm", cell)],
        [Paragraph("Image Source & Ownership", cell), Paragraph(f"Source: {prov.get('image_source_type') or 'DATA NOT AVAILABLE'} | Owner: {prov.get('image_owner') or 'DATA NOT AVAILABLE'} | Collected: {prov.get('collection_date') or 'DATA NOT AVAILABLE'}", cell)],
        [Paragraph("Original Source URL & Usage", cell), Paragraph(f"URL: {prov.get('source_url') or 'DATA NOT AVAILABLE'} | Usage Permitted: {perm_txt} | Manually Verified: {'Yes' if prov.get('manually_verified') or ctx['reviewer_confirmed_count'] > 0 else 'No'} (Public images are NOT assumed free to reuse.)", cell)],
        [
            Paragraph("Independent Confidence Metrics (Never Combined)", cell),
            Paragraph(
                f"A. OCR: {ctx['confidence']['ocr_confidence']['score'] if ctx['confidence']['ocr_confidence']['available'] else 'NOT RUN'}% | "
                f"B. Evidence: {ctx['confidence']['evidence_confidence']['score'] if ctx['confidence']['evidence_confidence']['available'] else 'N/A'}% | "
                f"C. Rule Assessment: {ctx['confidence']['rule_assessment_confidence']['score'] if ctx['confidence']['rule_assessment_confidence']['available'] else 'NOT RUN'}% | "
                f"D. Complaint Evidence: {ctx['confidence']['complaint_evidence_confidence']['explanation']}",
                cell,
            ),
        ],
    ]
    story.append(_pdf_table(prod_rows, [2.1 * inch, 5.0 * inch]))

    # 5. Uploaded Product Photographs
    embed_cache = ctx.setdefault("embed_cache", {})
    thumb_dir = ctx.get("thumb_dir")
    story.append(Paragraph("2. Uploaded Product Photographs (Unmodified Originals)", h_sec))
    for im in ctx["images"]:
        raw_path = _prepare_embed_image(storage_service.resolve_stored_path(im["raw_rel_path"]), embed_cache, thumb_dir)
        w_in, h_in = _scaled_image_dims(raw_path, max_w_in=5.2, max_h_in=2.6)
        story.append(Paragraph(
            f"<b>Side: {im['side'].upper()}</b> | File: {im['original_filename']} | "
            f"{im['quality']['original_width_px']}×{im['quality']['original_height_px']}px | SHA-256: {im['sha256'][:16]}...",
            body,
        ))
        story.append(RLImage(str(raw_path), width=w_in * inch, height=h_in * inch))
        story.append(Spacer(1, 6))

    # 6. OCR Extracted Declarations
    story.append(Paragraph("3. OCR Extracted Declarations & Separate Manual Corrections", h_sec))
    decl_rows = [[
        Paragraph("<b>Declaration</b>", cell),
        Paragraph("<b>Original OCR Text</b>", cell),
        Paragraph("<b>Manual Correction</b>", cell),
        Paragraph("<b>Conf / Side</b>", cell),
        Paragraph("<b>Status</b>", cell),
    ]]
    for k, d in ctx["extracted"].items():
        corr = ctx["corrected"].get(k)
        corr_txt = f"{corr['corrected_value']} ({corr['correction_reason']})" if corr else "DATA NOT AVAILABLE"
        decl_rows.append([
            Paragraph(d.get("label", k), cell),
            Paragraph(d.get("extracted_value") or "DATA NOT AVAILABLE", cell),
            Paragraph(corr_txt, cell),
            Paragraph(f"{d.get('confidence', 0)}% ({d.get('primary_side') or 'DATA NOT AVAILABLE'})", cell),
            Paragraph(d.get("status", ""), cell),
        ])
    story.append(_pdf_table(decl_rows, [1.4 * inch, 1.8 * inch, 1.8 * inch, 1.0 * inch, 1.1 * inch]))

    # 7 & 8. Applicable Legal Requirements & Rule-by-Rule Verification Table
    story.append(Paragraph("4. Applicable Legal Requirements & Rule-by-Rule Verification", h_sec))
    story.append(Paragraph(
        f"Findings Breakdown: <b>{ctx['automated_findings_count']} Automated</b> | "
        f"<b>{ctx['reviewer_confirmed_count']} Reviewer-Confirmed / Updated</b>",
        body,
    ))
    if ctx["findings"]:
        f_rows = [[
            Paragraph("<b>Finding / Rule</b>", cell),
            Paragraph("<b>Automated vs Reviewer Status</b>", cell),
            Paragraph("<b>Side / Conf</b>", cell),
            Paragraph("<b>Observation</b>", cell),
        ]]
        for f in ctx["findings"]:
            if f.get("manual_updated_by"):
                status_str = f"Automated: {f['automated_indicator']}<br/><b>Reviewer Confirmed: {f['visual_indicator']}</b> ({f['manual_updated_by']})"
            else:
                status_str = f"<b>Automated: {f['automated_indicator']}</b><br/>Reviewer: Pending"
            f_rows.append([
                Paragraph(f"<b>{f['finding_id']}</b><br/>{f['rule_number_subrule']}<br/>({f['rule_id']})", cell),
                Paragraph(status_str, cell),
                Paragraph(f"{f.get('evidence_side') or 'DATA NOT AVAILABLE'}<br/>{f.get('ocr_confidence') if f.get('ocr_confidence') is not None else 'DATA NOT AVAILABLE'}%", cell),
                Paragraph(f"{f['message']}<br/><font color='#475569'>OCR: {f.get('ocr_text') or 'DATA NOT AVAILABLE'}</font>", cell),
            ])
        story.append(_pdf_table(f_rows, [1.5 * inch, 1.8 * inch, 0.9 * inch, 2.9 * inch]))
    else:
        story.append(Paragraph("No rule evaluation findings generated yet (Incomplete Inspection).", body))

    # 9. Missing or Uncertain Declarations
    story.append(Paragraph("5. Missing, Conflicting, or Uncertain Declarations", h_sec))
    if ctx["missing_or_uncertain"]:
        m_rows = [[Paragraph("<b>Field</b>", cell), Paragraph("<b>Status</b>", cell), Paragraph("<b>Details</b>", cell)]]
        for d in ctx["missing_or_uncertain"]:
            m_rows.append([
                Paragraph(d.get("label", d["field_key"]), cell),
                Paragraph(d.get("status", ""), cell),
                Paragraph(d.get("conflict_details") or d.get("review_reason") or "Not detected by OCR.", cell),
            ])
        story.append(_pdf_table(m_rows, [1.8 * inch, 1.5 * inch, 3.8 * inch]))
    else:
        story.append(Paragraph("No missing or unresolved uncertain declarations recorded.", body))

    # 10. Font and Readability Observations
    story.append(Paragraph("6. Font Height & Image Readability Observations", h_sec))
    q_rows = [[Paragraph("<b>Side</b>", cell), Paragraph("<b>Score / Status</b>", cell), Paragraph("<b>Telemetry & Warnings</b>", cell)]]
    for im in ctx["images"]:
        q = im["quality"]
        warns = "; ".join(q.get("warnings") or []) or "No quality warnings."
        q_rows.append([
            Paragraph(im["side"].upper(), cell),
            Paragraph(f"{q['quality_score']}/100 ({q['readability_status']})", cell),
            Paragraph(f"Blur={q['blur_score']}, Brightness={q['brightness_mean']}, Contrast={q['contrast_std']}, Skew={q['skew_angle_deg']}°. {warns}", cell),
        ])
    story.append(_pdf_table(q_rows, [1.0 * inch, 1.6 * inch, 4.5 * inch]))
    if ctx["font_obs"]:
        story.append(Spacer(1, 6))
        font_rows = [[Paragraph("<b>Field</b>", cell), Paragraph("<b>Pixel / Est. mm</b>", cell), Paragraph("<b>Contrast</b>", cell), Paragraph("<b>Observation</b>", cell)]]
        for fo in ctx["font_obs"]:
            mm_txt = f"{fo.pixel_height} px" + (f" / {fo.estimated_mm} mm" if fo.estimated_mm is not None else " (Uncalibrated)")
            font_rows.append([
                Paragraph(fo.label, cell),
                Paragraph(mm_txt, cell),
                Paragraph(f"{fo.contrast_ratio}:1" if fo.contrast_ratio else "DATA NOT AVAILABLE", cell),
                Paragraph(fo.note, cell),
            ])
        story.append(_pdf_table(font_rows, [1.4 * inch, 1.4 * inch, 0.8 * inch, 3.5 * inch]))

    # 11. Evidence Photographs with Highlighted Regions + Supporting Attachments
    story.append(Paragraph("7. Evidence Photographs with Highlighted Regions & Supporting Attachments", h_sec))
    for im in ctx["images"]:
        ann_raw = ctx["annotated_paths"].get(im["image_id"])
        if ann_raw and ann_raw.exists():
            ann_path = _prepare_embed_image(ann_raw, embed_cache, thumb_dir)
            w_in, h_in = _scaled_image_dims(ann_path, max_w_in=5.4, max_h_in=2.8)
            story.append(Paragraph(f"<b>Highlighted Evidence — {im['side'].upper()} Panel</b>", body))
            story.append(RLImage(str(ann_path), width=w_in * inch, height=h_in * inch))
            story.append(Spacer(1, 6))

    for att in ctx["supporting_attachments"]:
        att_path = _prepare_embed_image(storage_service.resolve_stored_path(att["rel_path"]), embed_cache, thumb_dir)
        w_in, h_in = _scaled_image_dims(att_path, max_w_in=4.8, max_h_in=2.5)
        story.append(Paragraph(f"<b>Supporting Photo:</b> {att['filename']} — {att['caption']} (Uploaded by {att['uploaded_by']})", body))
        story.append(RLImage(str(att_path), width=w_in * inch, height=h_in * inch))
        story.append(Spacer(1, 6))

    # 12. Reviewer Comments & Inspection Notes
    story.append(Paragraph("8. Reviewer Comments & Inspection Notes", h_sec))
    if ctx["comments"] or ctx["notes"]:
        c_rows = [[Paragraph("<b>Type</b>", cell), Paragraph("<b>Author / Role</b>", cell), Paragraph("<b>Comment / Note</b>", cell)]]
        for c in ctx["comments"]:
            c_rows.append([
                Paragraph(f"Reviewer Comment ({c.get('finding_id') or 'General'})", cell),
                Paragraph(f"{c['author_email']} ({c['author_role']})", cell),
                Paragraph(c["text"], cell),
            ])
        for n in ctx["notes"]:
            c_rows.append([
                Paragraph("Field Note", cell),
                Paragraph(f"{n['author_email']} ({n['author_role']})", cell),
                Paragraph(n["text"], cell),
            ])
        story.append(_pdf_table(c_rows, [1.6 * inch, 1.8 * inch, 3.7 * inch]))
    else:
        story.append(Paragraph("No reviewer comments or field notes recorded.", body))

    # 13 & 14. Overall Preliminary Assessment & Legal Source References
    story.append(Paragraph(f"9. Overall Preliminary Assessment: {ctx['preliminary_status']}", h_sec))
    story.append(Paragraph("10. Legal Source References (Preserved Official Gazette Records)", h_sec))
    src_rows = [[Paragraph("<b>Rule ID</b>", cell), Paragraph("<b>Notification & Date</b>", cell), Paragraph("<b>Source Document & Pages</b>", cell), Paragraph("<b>Rule Verification</b>", cell)]]
    for r in ctx["rules"]:
        src_rows.append([
            Paragraph(f"<b>{r['rule_id']}</b><br/>{r['rule_number_subrule']}", cell),
            Paragraph(f"{r.get('notification_number') or '—'}<br/>Eff: {r['effective_from_date']}", cell),
            Paragraph(f"{r['source_document_name']}<br/>Pages: {r['source_page_number']}", cell),
            Paragraph(f"{r['requirement_type']}<br/>{r['verification_status']}", cell),
        ])
    story.append(_pdf_table(src_rows, [1.5 * inch, 1.4 * inch, 2.7 * inch, 1.5 * inch]))

    # 15. Limitations & Manual Verification Notes
    story.append(Paragraph("11. Limitations & Manual Verification Notes", h_sec))
    limitations = [
        "• This report reflects preliminary technical screening and is NOT an official government compliance certificate.",
        "• OCR extraction accuracy depends on label curvature, lighting, and print contrast; all automated findings require human review prior to enforcement.",
        "• Rules marked PENDING_LEGAL_REVIEW have not yet been signed off by a qualified legal authority against the preserved official Gazette PDFs.",
        "• Physical millimeter font height under Rule 7 Table-I can only be estimated when physical PDP dimensions or scanner DPI calibration are supplied.",
    ]
    if ctx["custom_limitations"]:
        limitations.append(f"• Inspector/Reviewer Note: {ctx['custom_limitations']}")
    for lim in limitations:
        story.append(Paragraph(lim, body))

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=40, rightMargin=40, topMargin=50, bottomMargin=50)
    header_title = f"NYAYA VISION | {ctx['inspection_id']} | {ctx['preliminary_status']}"
    footer_left = f"{ctx['report_id']} v{ctx['version']} • Preliminary Screening Only (Not an Official Certificate)"
    doc.build(
        story,
        canvasmaker=lambda *a, **kw: _NumberedCanvas(*a, header_title=header_title, footer_left=footer_left, **kw),
    )


# ---------------- DOCX GENERATION (python-docx) ---------------- #


def _set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color.lstrip("#")}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _add_word_field(run, field_name: str) -> None:
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> %s </w:instrText>' % (nsdecls("w"), field_name))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def _docx_table(doc: Document, headers: List[str], rows: List[List[str]]) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        _set_cell_bg(hdr_cells[i], NAVY_HEX)
        p = hdr_cells[i].paragraphs[0]
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGBColor(255, 255, 255)
    for row_vals in rows:
        rc = table.add_row().cells
        for i, val in enumerate(row_vals):
            p = rc[i].paragraphs[0]
            r = p.add_run(str(val))
            r.font.size = Pt(8.5)
    doc.add_paragraph("")


def _generate_docx(ctx: Dict[str, Any], out_path: Path) -> None:
    doc = Document()
    section = doc.sections[0]
    section.different_first_page_header_footer = True

    # Header & Footer with PAGE / NUMPAGES
    hdr = section.header.paragraphs[0]
    hdr_run = hdr.add_run(f"NYAYA VISION | Preliminary Compliance Report | {ctx['inspection_id']} ({ctx['preliminary_status']})")
    hdr_run.font.size = Pt(8.5)
    hdr_run.font.color.rgb = RGBColor(15, 30, 54)

    ftr = section.footer.paragraphs[0]
    ftr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r1 = ftr.add_run(f"{ctx['report_id']} v{ctx['version']} — Not an Official Government Certificate   |   Page ")
    r1.font.size = Pt(8)
    _add_word_field(ftr.add_run(), "PAGE")
    r2 = ftr.add_run(" of ")
    r2.font.size = Pt(8)
    _add_word_field(ftr.add_run(), "NUMPAGES")

    # 1. Cover Page
    title_p = doc.add_paragraph()
    t_run = title_p.add_run("NYAYA VISION\nPRELIMINARY COMPLIANCE SCREENING REPORT")
    t_run.bold = True
    t_run.font.size = Pt(20)
    t_run.font.color.rgb = RGBColor(15, 30, 54)

    sub_p = doc.add_paragraph()
    s_run = sub_p.add_run(f"Overall Preliminary Assessment: {ctx['preliminary_status']}")
    s_run.bold = True
    s_run.font.size = Pt(12)
    s_run.font.color.rgb = RGBColor(168, 126, 37)

    _docx_table(
        doc,
        ["Report Metadata Field", "Recorded Value"],
        [
            ["Report ID & Version", f"{ctx['report_id']} (Version v{ctx['version']})"],
            ["Unique Inspection ID", ctx["inspection_id"]],
            ["Unique Scan ID", ctx["scan_id"]],
            ["Product ID & Name", f"{ctx['product_id']} — {ctx['product_context'].get('product_name', '')}"],
            ["Rule Set Snapshot ID", ctx["rule_set_snapshot_id"]],
            ["Inspection Date & Status", f"{ctx['inspection_date']} ({ctx['inspection_status']})"],
            ["Assigned Inspector", f"{ctx['inspector'].get('full_name')} ({ctx['inspector'].get('email')})"],
            ["Generated By / At", f"{ctx['generated_by']} at {ctx['generated_at']}"],
            ["Generation Reason", ctx["generation_reason"]],
        ],
    )

    disc = doc.add_paragraph()
    d_run = disc.add_run(
        "IMPORTANT LEGAL DISCLAIMER: This editable document is a preliminary technical screening report. "
        "It is NOT an official government certificate. Do not label any product illegal based solely on OCR results."
    )
    d_run.bold = True
    d_run.font.size = Pt(9.5)
    d_run.font.color.rgb = RGBColor(124, 45, 18)
    doc.add_page_break()

    # 2-4. Product Info
    doc.add_heading("1. Inspection, Inspector & Product Information", level=1)
    pc = ctx["product_context"]
    cal = ctx["calibration"]
    prov = ctx.get("provenance") or {}
    perm_val = prov.get("usage_permitted")
    perm_txt = "Yes (Permitted)" if perm_val is True else "No / Unconfirmed" if perm_val is False else "DATA NOT AVAILABLE"
    _docx_table(
        doc,
        ["Attribute", "Value"],
        [
            ["Product / Brand / Category", f"{pc.get('product_name')} | Brand: {pc.get('brand') or 'DATA NOT AVAILABLE'} | Category: {get_category_label(pc.get('category'))}"],
            [
                "Manufacturer / Origin / Lot / Package",
                f"Mfg/Packer/Importer: {pc.get('manufacturer_or_packer') or 'DATA NOT AVAILABLE'} | "
                f"Batch/Lot: {pc.get('batch_lot_number') or 'DATA NOT AVAILABLE'} | "
                f"Country of Origin: {pc.get('country_of_origin') or 'DATA NOT AVAILABLE'} | "
                f"Package Type: {pc.get('package_type') or 'DATA NOT AVAILABLE'}",
            ],
            ["Applicability Flags", f"Imported={pc.get('is_imported')}, Food={pc.get('is_food')}, E-Commerce={pc.get('is_ecommerce')}, SmallPack={pc.get('is_small_pack')}, PanMasala={pc.get('is_pan_masala')}"],
            ["Inspection Location", ctx.get("location_summary", "DATA NOT AVAILABLE")],
            ["Calibration", f"Mode={cal.get('mode', 'none')}, PDP Area={ctx['pdp_area_cm2'] or 'DATA NOT AVAILABLE'} cm², Rule 7 Min={ctx['req_min_mm'] or 'DATA NOT AVAILABLE'} mm"],
            ["Image Provenance", f"Source={prov.get('image_source_type') or 'DATA NOT AVAILABLE'}, Owner={prov.get('image_owner') or 'DATA NOT AVAILABLE'}, Collected={prov.get('collection_date') or 'DATA NOT AVAILABLE'}"],
            ["Source URL & Permissions", f"URL={prov.get('source_url') or 'DATA NOT AVAILABLE'}, Usage Permitted={perm_txt}, Manually Verified={'Yes' if prov.get('manually_verified') or ctx['reviewer_confirmed_count'] > 0 else 'No'}"],
            [
                "Independent Confidence Metrics",
                f"A. OCR={ctx['confidence']['ocr_confidence']['score'] if ctx['confidence']['ocr_confidence']['available'] else 'NOT RUN'}% | "
                f"B. Evidence={ctx['confidence']['evidence_confidence']['score'] if ctx['confidence']['evidence_confidence']['available'] else 'N/A'}% | "
                f"C. Rule Assessment={ctx['confidence']['rule_assessment_confidence']['score'] if ctx['confidence']['rule_assessment_confidence']['available'] else 'NOT RUN'}% | "
                f"D. Complaint={ctx['confidence']['complaint_evidence_confidence']['explanation']}",
            ],
        ],
    )

    # 5. Uploaded Product Photographs
    embed_cache = ctx.setdefault("embed_cache", {})
    thumb_dir = ctx.get("thumb_dir")
    doc.add_heading("2. Uploaded Product Photographs (Unmodified Originals)", level=1)
    for im in ctx["images"]:
        raw_path = _prepare_embed_image(storage_service.resolve_stored_path(im["raw_rel_path"]), embed_cache, thumb_dir)
        w_in, _ = _scaled_image_dims(raw_path, max_w_in=5.2, max_h_in=2.8)
        doc.add_paragraph(
            f"Side: {im['side'].upper()} | {im['original_filename']} | "
            f"{im['quality']['original_width_px']}x{im['quality']['original_height_px']}px | SHA-256: {im['sha256'][:16]}..."
        )
        doc.add_picture(str(raw_path), width=Inches(w_in))

    # 6. OCR Extracted Declarations
    doc.add_heading("3. OCR Extracted Declarations & Separate Manual Corrections", level=1)
    _docx_table(
        doc,
        ["Declaration", "Original OCR Text", "Manual Correction", "Confidence / Side", "Status"],
        [
            [
                d.get("label", k),
                d.get("extracted_value") or "DATA NOT AVAILABLE",
                f"{ctx['corrected'][k]['corrected_value']} ({ctx['corrected'][k]['correction_reason']})" if k in ctx["corrected"] else "DATA NOT AVAILABLE",
                f"{d.get('confidence', 0)}% ({d.get('primary_side') or 'DATA NOT AVAILABLE'})",
                d.get("status", ""),
            ]
            for k, d in ctx["extracted"].items()
        ],
    )

    # 7 & 8. Rule-by-Rule Verification
    doc.add_heading("4. Applicable Legal Requirements & Rule-by-Rule Verification", level=1)
    doc.add_paragraph(
        f"Automated Findings: {ctx['automated_findings_count']} | Reviewer-Confirmed/Updated Findings: {ctx['reviewer_confirmed_count']}"
    )
    if ctx["findings"]:
        _docx_table(
            doc,
            ["Finding / Rule", "Automated Status", "Reviewer Status", "Side / Conf", "Observation & OCR Text"],
            [
                [
                    f"{f['finding_id']} | {f['rule_number_subrule']} ({f['rule_id']})",
                    f["automated_indicator"],
                    f"{f['visual_indicator']} (by {f['manual_updated_by']})" if f.get("manual_updated_by") else "Pending Reviewer Confirmation",
                    f"{f.get('evidence_side') or 'DATA NOT AVAILABLE'} ({f.get('ocr_confidence') if f.get('ocr_confidence') is not None else 'DATA NOT AVAILABLE'}%)",
                    f"{f['message']} | OCR: {f.get('ocr_text') or 'DATA NOT AVAILABLE'}",
                ]
                for f in ctx["findings"]
            ],
        )
    else:
        doc.add_paragraph("No rule evaluation findings generated yet (Incomplete Inspection).")

    # 9. Missing or Uncertain Declarations
    doc.add_heading("5. Missing, Conflicting, or Uncertain Declarations", level=1)
    if ctx["missing_or_uncertain"]:
        _docx_table(
            doc,
            ["Declaration", "Status", "Details"],
            [
                [
                    d.get("label", d["field_key"]),
                    d.get("status", ""),
                    d.get("conflict_details") or d.get("review_reason") or "Not detected by OCR.",
                ]
                for d in ctx["missing_or_uncertain"]
            ],
        )
    else:
        doc.add_paragraph("No missing or unresolved uncertain declarations recorded.")

    # 10. Font & Readability Observations
    doc.add_heading("6. Font Height & Readability Observations", level=1)
    _docx_table(
        doc,
        ["Side", "Quality Score", "Readability", "Metrics & Warnings"],
        [
            [
                im["side"].upper(),
                f"{im['quality']['quality_score']}/100",
                im["quality"]["readability_status"],
                f"Blur={im['quality']['blur_score']}, Brightness={im['quality']['brightness_mean']}, Contrast={im['quality']['contrast_std']}. "
                + ("; ".join(im["quality"].get("warnings") or []) or "None"),
            ]
            for im in ctx["images"]
        ],
    )
    if ctx["font_obs"]:
        _docx_table(
            doc,
            ["Declaration", "Height", "Contrast", "Observation"],
            [
                [
                    fo.label,
                    f"{fo.pixel_height} px" + (f" / {fo.estimated_mm} mm" if fo.estimated_mm is not None else " (Uncalibrated)"),
                    f"{fo.contrast_ratio}:1" if fo.contrast_ratio else "N/A",
                    fo.note,
                ]
                for fo in ctx["font_obs"]
            ],
        )

    # 11. Highlighted Evidence Images & Supporting Photos
    doc.add_heading("7. Highlighted Evidence Photographs & Supporting Attachments", level=1)
    for im in ctx["images"]:
        ann_raw = ctx["annotated_paths"].get(im["image_id"])
        if ann_raw and ann_raw.exists():
            ann_path = _prepare_embed_image(ann_raw, embed_cache, thumb_dir)
            w_in, _ = _scaled_image_dims(ann_path, max_w_in=5.2, max_h_in=2.8)
            doc.add_paragraph(f"Highlighted Evidence — {im['side'].upper()} Panel")
            doc.add_picture(str(ann_path), width=Inches(w_in))
    for att in ctx["supporting_attachments"]:
        att_path = _prepare_embed_image(storage_service.resolve_stored_path(att["rel_path"]), embed_cache, thumb_dir)
        w_in, _ = _scaled_image_dims(att_path, max_w_in=4.8, max_h_in=2.5)
        doc.add_paragraph(f"Supporting Photo: {att['filename']} — {att['caption']}")
        doc.add_picture(str(att_path), width=Inches(w_in))

    # 12. Reviewer Comments & Notes
    doc.add_heading("8. Reviewer Comments & Inspection Notes", level=1)
    if ctx["comments"] or ctx["notes"]:
        rows = [
            [f"Reviewer Comment ({c.get('finding_id') or 'General'})", f"{c['author_email']} ({c['author_role']})", c["text"]]
            for c in ctx["comments"]
        ] + [
            ["Field Note", f"{n['author_email']} ({n['author_role']})", n["text"]]
            for n in ctx["notes"]
        ]
        _docx_table(doc, ["Type", "Author", "Content"], rows)
    else:
        doc.add_paragraph("No reviewer comments or inspection notes recorded.")

    # 13 & 14. Preliminary Assessment & Legal Source References
    doc.add_heading(f"9. Overall Preliminary Assessment: {ctx['preliminary_status']}", level=1)
    doc.add_heading("10. Legal Source References", level=1)
    _docx_table(
        doc,
        ["Rule ID & Sub-Rule", "Notification & Effective", "Source Document & Page", "Verification Status"],
        [
            [
                f"{r['rule_id']} ({r['rule_number_subrule']})",
                f"{r.get('notification_number') or '—'} | Eff: {r['effective_from_date']}",
                f"{r['source_document_name']} | {r['source_page_number']}",
                f"{r['requirement_type']} / {r['verification_status']}",
            ]
            for r in ctx["rules"]
        ],
    )

    # 15. Limitations
    doc.add_heading("11. Limitations & Manual Verification Notes", level=1)
    for line in [
        "1. This document is a preliminary screening report, NOT an official government certificate.",
        "2. Do not label any product illegal based solely on OCR extraction.",
        "3. Automated findings and reviewer-confirmed findings are separated for legal auditability.",
        "4. Rules marked PENDING_LEGAL_REVIEW await human legal sign-off against the preserved Gazette PDFs.",
    ]:
        doc.add_paragraph(line)
    if ctx["custom_limitations"]:
        doc.add_paragraph(f"Additional Note: {ctx['custom_limitations']}")

    doc.save(str(out_path))


# ---------------- SERVICE ORCHESTRATION ---------------- #


async def attach_supporting_photograph(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    file: UploadFile,
    caption: str,
    actor_user: UserPublic,
) -> ScanReportsOverviewResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    raw_bytes = await file.read()
    sha256, mime_type, canonical_ext, _, _, safe_name = storage_service.validate_and_inspect_upload(
        raw_bytes, file.filename or "supporting.jpg"
    )
    dirs = storage_service.get_scan_dirs(scan_id)
    att_id = f"ATT-{uuid.uuid4().hex[:8].upper()}"
    rel_path = storage_service.save_bytes_confined(
        dirs["supporting"] / f"{att_id}_{safe_name}",
        raw_bytes,
    )
    now = datetime.now(timezone.utc)
    rec = SupportingAttachmentRecord(
        attachment_id=att_id,
        filename=safe_name,
        mime_type=mime_type,
        file_size_bytes=len(raw_bytes),
        sha256=sha256,
        caption=caption.strip(),
        rel_path=rel_path,
        uploaded_by=actor_user.email,
        uploaded_at=now,
    ).model_dump(mode="json")

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$push": {
                "supporting_attachments": rec,
                "review_history": {
                    "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
                    "action_type": "SUPPORTING_PHOTO_ATTACHED",
                    "summary": f"Attached supporting photo '{safe_name}': {caption.strip()}",
                    "actor_email": actor_user.email,
                    "actor_role": actor_user.role.value,
                    "details": {"attachment_id": att_id},
                    "timestamp": now,
                },
            }
        },
    )
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "action": "SUPPORTING_PHOTO_ATTACHED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"attachment_id": att_id, "filename": safe_name},
        "timestamp": now,
    })
    return await list_scan_reports(db, scan_id)


async def generate_compliance_report(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    payload: ReportGenerateRequest,
    actor_user: UserPublic,
) -> GeneratedReportRecord:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    snapshot_id = doc["rule_set_snapshot_id"]
    rules = await rule_kb_service.get_rules_for_snapshot(db, snapshot_id)
    existing_reports = doc.get("generated_reports") or []
    version = len(existing_reports) + 1
    report_id = f"RPT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    preliminary_status = determine_preliminary_status(doc)

    annotated_paths = render_annotated_evidence_images(doc)
    ctx = _assemble_report_context(
        scan_doc=doc,
        rules=rules,
        report_id=report_id,
        version=version,
        preliminary_status=preliminary_status,
        actor_user=actor_user,
        reason=payload.reason,
        custom_limitations=payload.custom_limitations_note,
        annotated_paths=annotated_paths,
    )

    dirs = storage_service.get_scan_dirs(scan_id)
    pdf_path = dirs["reports"] / f"{report_id}_v{version}.pdf"
    docx_path = dirs["reports"] / f"{report_id}_v{version}.docx"
    thumb_dir = dirs["reports"] / f"_thumbs_{report_id}_v{version}"
    ctx["embed_cache"] = {}
    ctx["thumb_dir"] = thumb_dir
    try:
        _generate_pdf(ctx, pdf_path)
        _generate_docx(ctx, docx_path)
    finally:
        shutil.rmtree(thumb_dir, ignore_errors=True)

    storage_root = storage_service.settings.STORAGE_ROOT.resolve()
    pdf_rel = str(pdf_path.resolve().relative_to(storage_root)).replace("\\", "/")
    docx_rel = str(docx_path.resolve().relative_to(storage_root)).replace("\\", "/")

    now = datetime.now(timezone.utc)
    record = GeneratedReportRecord(
        report_id=report_id,
        version=version,
        scan_id=scan_id,
        inspection_id=doc.get("inspection_id") or scan_id,
        preliminary_status=preliminary_status,
        generation_reason=payload.reason,
        rule_set_snapshot_id=snapshot_id,
        pdf_rel_path=pdf_rel,
        docx_rel_path=docx_rel,
        annotated_images_count=len(annotated_paths),
        supporting_attachments_count=len(doc.get("supporting_attachments") or []),
        automated_findings_count=ctx["automated_findings_count"],
        reviewer_confirmed_count=ctx["reviewer_confirmed_count"],
        generated_by=actor_user.email,
        generated_at=now,
    )
    rec_dict = record.model_dump(mode="json")

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$set": {"updated_at": now},
            "$push": {
                "generated_reports": rec_dict,
                "review_history": {
                    "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
                    "action_type": "REPORT_GENERATED",
                    "summary": f"Generated Report {report_id} v{version} ({preliminary_status.value}): {payload.reason}",
                    "actor_email": actor_user.email,
                    "actor_role": actor_user.role.value,
                    "details": {"report_id": report_id, "version": str(version)},
                    "timestamp": now,
                },
            }
        },
    )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "action": "REPORT_GENERATED",
        "resource_type": "report",
        "resource_id": report_id,
        "details": {"scan_id": scan_id, "version": version, "status": preliminary_status.value},
        "timestamp": now,
    })
    return record


async def list_scan_reports(db: AsyncIOMotorDatabase, scan_id: str) -> ScanReportsOverviewResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    return ScanReportsOverviewResponse(
        scan_id=doc["scan_id"],
        inspection_id=doc.get("inspection_id") or doc["scan_id"],
        reports=list(reversed(doc.get("generated_reports") or [])),
        supporting_attachments=doc.get("supporting_attachments") or [],
    )


async def resolve_report_file(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    report_id: str,
    fmt: str,
) -> Tuple[Path, str, str]:
    if fmt not in ("pdf", "docx"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Format must be 'pdf' or 'docx'")
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0, "generated_reports": 1})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    rep = next((r for r in (doc.get("generated_reports") or []) if r["report_id"] == report_id), None)
    if not rep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Report '{report_id}' not found")

    rel = rep["pdf_rel_path"] if fmt == "pdf" else rep["docx_rel_path"]
    path = storage_service.resolve_stored_path(rel)
    media = (
        "application/pdf"
        if fmt == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    filename = f"{rep['inspection_id']}_{report_id}_v{rep['version']}.{fmt}"
    return path, media, filename
