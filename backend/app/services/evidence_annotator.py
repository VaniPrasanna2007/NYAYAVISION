import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.schemas.report import FontReadabilityObservation
from app.services import storage_service

# BGR colors for OpenCV drawing matching Evidence Viewer visual indicators
INDICATOR_BGR: Dict[str, Tuple[int, int, int]] = {
    "PASS": (61, 128, 21),            # Emerald Green
    "VERIFIED": (61, 128, 21),        # Legacy alias -> PASS
    "POTENTIAL_ISSUE": (28, 28, 185), # Crimson Red
    "REVIEW_REQUIRED": (6, 119, 217), # Amber Gold
    "UNREADABLE": (6, 119, 217),      # Legacy alias -> REVIEW REQUIRED
    "NOT_DETECTED": (107, 70, 193),   # Slate/Violet
    "NOT_APPLICABLE": (116, 105, 92), # Neutral Slate
}


def _relative_luminance(rgb: np.ndarray) -> float:
    # rgb shape (3,) in 0..255
    vals = rgb / 255.0
    lin = np.where(vals <= 0.03928, vals / 12.92, ((vals + 0.055) / 1.055) ** 2.4)
    return float(0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2])


def _compute_wcag_contrast(bgr_crop: np.ndarray) -> Optional[float]:
    if bgr_crop.size == 0 or bgr_crop.shape[0] < 4 or bgr_crop.shape[1] < 4:
        return None
    gray = cv2.cvtColor(bgr_crop, cv2.COLOR_BGR2GRAY)
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    fg = bgr_crop[mask == 0]
    bg = bgr_crop[mask == 255]
    if len(fg) < 4 or len(bg) < 4:
        return None
    fg_rgb = np.median(fg[:, ::-1], axis=0)
    bg_rgb = np.median(bg[:, ::-1], axis=0)
    l1 = _relative_luminance(fg_rgb)
    l2 = _relative_luminance(bg_rgb)
    bright, dark = max(l1, l2), min(l1, l2)
    return round((bright + 0.05) / (dark + 0.05), 2)


def _rule7_min_height_mm(pdp_area_cm2: float) -> float:
    if pdp_area_cm2 <= 50.0:
        return 1.0
    if pdp_area_cm2 <= 100.0:
        return 2.0  # per Corrigendum G.S.R. 1373(E)
    if pdp_area_cm2 <= 500.0:
        return 2.5
    if pdp_area_cm2 <= 2500.0:
        return 4.0
    return 6.0


def analyze_font_and_contrast(scan_doc: Dict[str, Any]) -> Tuple[Optional[float], Optional[float], List[FontReadabilityObservation]]:
    """
    Compute real pixel font heights, WCAG luminance contrast on unmodified original images,
    and calibrated mm heights ONLY when calibration dimensions/DPI are provided.
    """
    cal = scan_doc.get("calibration") or {}
    mode = cal.get("mode", "none")
    images_by_id = {im["image_id"]: im for im in scan_doc.get("images", [])}
    extracted = scan_doc.get("extracted_declarations") or {}

    pdp_area_cm2: Optional[float] = None
    req_min_mm: Optional[float] = None
    if mode == "pdp_dimensions" and cal.get("pdp_width_cm") and cal.get("pdp_height_cm"):
        pdp_area_cm2 = round(float(cal["pdp_width_cm"]) * float(cal["pdp_height_cm"]), 2)
        req_min_mm = _rule7_min_height_mm(pdp_area_cm2)

    observations: List[FontReadabilityObservation] = []
    loaded_raw_bgr: Dict[str, np.ndarray] = {}

    for field_key in ("mrp", "net_quantity", "product_name", "manufacturer_address", "mfg_pack_date", "country_of_origin"):
        decl = extracted.get(field_key) or {}
        img_id = decl.get("primary_image_id")
        bbox = decl.get("primary_original_bbox") or decl.get("primary_bbox")
        if not img_id or not bbox or len(bbox) != 4 or img_id not in images_by_id:
            continue

        img_rec = images_by_id[img_id]
        if img_id not in loaded_raw_bgr:
            raw_path = storage_service.resolve_stored_path(img_rec["raw_rel_path"])
            pil_img = ImageOps.exif_transpose(Image.open(raw_path)).convert("RGB")
            loaded_raw_bgr[img_id] = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

        bgr = loaded_raw_bgr[img_id]
        h_img, w_img = bgr.shape[:2]
        x1, y1, x2, y2 = [max(0, int(v)) for v in bbox]
        x2, y2 = min(w_img, x2), min(h_img, y2)
        px_height = max(1, y2 - y1)
        contrast = _compute_wcag_contrast(bgr[y1:y2, x1:x2])

        est_mm: Optional[float] = None
        if mode == "pdp_dimensions" and cal.get("pdp_height_cm") and h_img > 0:
            mm_per_px = (float(cal["pdp_height_cm"]) * 10.0) / float(h_img)
            est_mm = round(px_height * mm_per_px, 2)
        elif mode == "dpi" and cal.get("dpi"):
            est_mm = round((px_height / float(cal["dpi"])) * 25.4, 2)

        if est_mm is not None and req_min_mm is not None:
            note = (
                f"Calibrated box height {est_mm} mm vs Rule 7 Table-I min {req_min_mm} mm "
                f"(PDP {pdp_area_cm2} cm²); contrast {contrast if contrast is not None else 'DATA NOT AVAILABLE'}."
            )
        elif est_mm is not None:
            note = f"DPI-calibrated box height {est_mm} mm; PDP dimensions DATA NOT AVAILABLE for Table-I area check."
        else:
            note = f"Uncalibrated pixel box height {px_height} px (physical mm DATA NOT AVAILABLE without PDP cm/DPI calibration); contrast {contrast if contrast is not None else 'DATA NOT AVAILABLE'}."

        observations.append(
            FontReadabilityObservation(
                field_key=field_key,
                label=decl.get("label", field_key),
                side=decl.get("primary_side", img_rec["side"]),
                pixel_height=px_height,
                estimated_mm=est_mm,
                required_min_mm=req_min_mm,
                contrast_ratio=contrast,
                note=note,
            )
        )

    return pdp_area_cm2, req_min_mm, observations


def render_annotated_evidence_images(scan_doc: Dict[str, Any]) -> Dict[str, Path]:
    """
    Create annotated PNG copies of uploaded images highlighting all finding regions.
    NEVER modifies original raw files. Returns {image_id: annotated_path}.
    """
    scan_id = scan_doc["scan_id"]
    dirs = storage_service.get_scan_dirs(scan_id)
    findings = scan_doc.get("evidence_findings") or []
    out_paths: Dict[str, Path] = {}

    for img_rec in scan_doc.get("images", []):
        img_id = img_rec["image_id"]
        raw_path = storage_service.resolve_stored_path(img_rec["raw_rel_path"])
        pil_img = ImageOps.exif_transpose(Image.open(raw_path)).convert("RGB")
        canvas = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

        related = [f for f in findings if f.get("evidence_image_id") == img_id and f.get("evidence_bbox_original")]
        for f in related:
            x1, y1, x2, y2 = [int(v) for v in f["evidence_bbox_original"]]
            color = INDICATOR_BGR.get(f["visual_indicator"], (6, 119, 217))
            cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 4)
            tag = f"{f['finding_id']} ({f['visual_indicator']})"
            cv2.rectangle(canvas, (x1, max(0, y1 - 26)), (min(canvas.shape[1], x1 + len(tag) * 11 + 10), y1), color, -1)
            cv2.putText(
                canvas,
                tag,
                (x1 + 5, max(18, y1 - 7)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

        out_file = dirs["annotated"] / f"{img_id}_{img_rec['side']}_evidence.png"
        cv2.imwrite(str(out_file), canvas, [int(cv2.IMWRITE_PNG_COMPRESSION), 1])
        out_paths[img_id] = out_file

    return out_paths
