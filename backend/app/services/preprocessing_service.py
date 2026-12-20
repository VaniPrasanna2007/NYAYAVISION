import hashlib
import threading
from collections import OrderedDict
import io
from typing import List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.schemas.inspection import CropRegion, ImageGeometryMeta, ImageQualityMetrics, ReadabilityStatus


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _apply_perspective_if_feasible(img: np.ndarray) -> Tuple[np.ndarray, bool, Optional[List[List[float]]]]:
    """Detect a clear 4-corner package/label boundary covering >= 25% of frame and warp it flat."""
    h, w = img.shape[:2]
    frame_area = float(h * w)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 0.25 * frame_area or area > 0.96 * frame_area:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            pts = approx.reshape(4, 2).astype("float32")
            rect = _order_quad_points(pts)
            (tl, tr, br, bl) = rect
            max_w = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
            max_h = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
            if max_w < 200 or max_h < 200:
                continue
            # Guard against warping onto an inner nutrition/label border box and slicing outer declarations (e.g. Net Qty)
            xs_pts, ys_pts = rect[:, 0], rect[:, 1]
            qx1, qy1 = max(0, int(xs_pts.min())), max(0, int(ys_pts.min()))
            qx2, qy2 = min(w, int(xs_pts.max())), min(h, int(ys_pts.max()))
            outer_strips = [gray[:qy1, :], gray[qy2:, :], gray[:, :qx1], gray[:, qx2:]]
            non_empty_outer = [s for s in outer_strips if s.size >= 1500]
            if area < 0.85 * frame_area and non_empty_outer and any(float(np.std(s)) > 26.0 for s in non_empty_outer):
                continue
            dst = np.array(
                [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
                dtype="float32",
            )
            matrix = cv2.getPerspectiveTransform(rect, dst)
            inv_matrix = np.linalg.inv(matrix).tolist()
            warped = cv2.warpPerspective(img, matrix, (max_w, max_h))
            return warped, True, inv_matrix
    return img, False, None


def _auto_crop_uniform_margins(img: np.ndarray) -> Tuple[np.ndarray, bool, int, int]:
    """Trim only genuinely uniform flat outer margins (e.g. scanner/white borders) without slicing pouch text."""
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 35, 110)
    pts = cv2.findNonZero(edges)
    if pts is None:
        return img, False, 0, 0

    x, y, bw, bh = cv2.boundingRect(pts)
    pad_x = max(12, int(0.03 * w))
    pad_y = max(12, int(0.03 * h))
    x1 = max(0, x - pad_x)
    y1 = max(0, y - pad_y)
    x2 = min(w, x + bw + pad_x)
    y2 = min(h, y + bh + pad_y)

    cropped_area_ratio = ((x2 - x1) * (y2 - y1)) / float(w * h)
    if not (0.35 <= cropped_area_ratio <= 0.90 and (x2 - x1) >= 240 and (y2 - y1) >= 240):
        return img, False, 0, 0

    # Verify trimmed outer strips are truly low-detail uniform borders before cropping
    strips = [gray[:y1, :], gray[y2:, :], gray[:, :x1], gray[:, x2:]]
    non_empty_strips = [s for s in strips if s.size >= 1000]
    if non_empty_strips and any(float(np.std(s)) > 22.0 for s in non_empty_strips):
        return img, False, 0, 0
    return img[y1:y2, x1:x2], True, x1, y1


def _estimate_and_deskew(img: np.ndarray) -> Tuple[np.ndarray, float]:
    """Estimate dominant horizontal skew angle via HoughLinesP and correct if between 0.5 and 15 deg."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    min_line_len = max(40, min(img.shape[:2]) // 8)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180.0, threshold=80, minLineLength=min_line_len, maxLineGap=10)
    if lines is None:
        return img, 0.0

    angles = []
    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        dx = float(x2 - x1)
        dy = float(y2 - y1)
        if abs(dx) < 1e-3:
            continue
        deg = float(np.degrees(np.arctan2(dy, dx)))
        if -15.0 <= deg <= 15.0:
            angles.append(deg)

    if len(angles) < 3:
        return img, 0.0

    median_angle = float(np.median(angles))
    if abs(median_angle) < 0.5:
        return img, 0.0

    h, w = img.shape[:2]
    center = (w / 2.0, h / 2.0)
    rot_mat = cv2.getRotationMatrix2D(center, median_angle, 1.0)
    deskewed = cv2.warpAffine(img, rot_mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return deskewed, round(median_angle, 2)


def _resize_for_ocr(img: np.ndarray) -> Tuple[np.ndarray, bool]:
    h, w = img.shape[:2]
    max_side = max(h, w)
    min_side = min(h, w)
    if max_side > 2100:
        scale = 2100.0 / float(max_side)
        resized = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
        return resized, True
    if min_side < 1050:
        scale = min(1.3, 1150.0 / float(min_side))
        if int(max_side * scale) > 2100:
            scale = 2100.0 / float(max_side)
        if scale > 1.05:
            resized = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_LINEAR)
            return resized, True
    return img, False


def _assess_quality(
    original_bgr: np.ndarray,
    orig_w: int,
    orig_h: int,
    proc_w: int,
    proc_h: int,
    skew_deg: float,
    perspective_corrected: bool,
    auto_cropped: bool,
    user_cropped: bool,
    resized: bool,
) -> ImageQualityMetrics:
    gray = cv2.cvtColor(original_bgr, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness_mean = float(np.mean(gray))
    contrast_std = float(np.std(gray))

    hsv = cv2.cvtColor(original_bgr, cv2.COLOR_BGR2HSV)
    glare_mask = (hsv[:, :, 2] >= 245) & (hsv[:, :, 1] <= 30)
    glare_ratio = float(np.mean(glare_mask))

    warnings: List[str] = []
    score = 100.0

    min_orig_dim = min(orig_w, orig_h)
    if min_orig_dim < 400:
        score -= 35.0
        warnings.append(f"Very low resolution ({orig_w}x{orig_h}px); fine text such as MRP/PIN may be unreadable.")
    elif min_orig_dim < 650:
        score -= 15.0
        warnings.append(f"Moderate-low resolution ({orig_w}x{orig_h}px); recommend >= 800px shortest edge.")

    if blur_score < 45.0:
        score -= 40.0
        warnings.append(f"Severe motion/focus blur detected (Laplacian variance {blur_score:.1f} < 45).")
    elif blur_score < 100.0:
        score -= 18.0
        warnings.append(f"Slight blur detected (Laplacian variance {blur_score:.1f} < 100); OCR accuracy may degrade.")

    # Exposure / lighting check (high-contrast black text on white paper is NOT washed out)
    if brightness_mean < 50.0:
        score -= 25.0
        warnings.append(f"Image is severely underexposed/dark (mean brightness {brightness_mean:.1f}/255).")
    elif brightness_mean > 242.0 and contrast_std < 25.0:
        score -= 25.0
        warnings.append(f"Image is severely overexposed/washed out (mean brightness {brightness_mean:.1f}/255).")

    # Contrast check
    if contrast_std < 22.0:
        score -= 25.0
        warnings.append(f"Very low contrast detected (std {contrast_std:.1f} < 22); label text poorly separated.")
    elif contrast_std < 32.0:
        score -= 10.0
        warnings.append(f"Low contrast detected (std {contrast_std:.1f} < 32).")

    # Specular glare check: only flag hotspots on non-white-paper backgrounds (where glare washes out dark/midtone areas)
    if brightness_mean < 215.0:
        if glare_ratio > 0.18:
            score -= 25.0
            warnings.append(f"Heavy glossy glare/reflection covers {glare_ratio*100:.1f}% of the frame.")
        elif glare_ratio > 0.08:
            score -= 10.0
            warnings.append(f"Moderate glare detected on {glare_ratio*100:.1f}% of the frame.")

    if abs(skew_deg) >= 5.0:
        warnings.append(f"Label tilt of {skew_deg:.1f}° detected and corrected via deskew.")

    # Detect label/package cutoff at frame edges using outer 2% border gradient activity
    border_px = max(6, int(round(0.02 * min(gray.shape[:2]))))
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = np.hypot(gx, gy)
    interior_g = float(np.mean(grad_mag[border_px:-border_px, border_px:-border_px])) if min(gray.shape[:2]) > 40 else 0.0
    edge_bands = [
        float(np.mean(grad_mag[:border_px, :])),
        float(np.mean(grad_mag[-border_px:, :])),
        float(np.mean(grad_mag[:, :border_px])),
        float(np.mean(grad_mag[:, -border_px:])),
    ]
    cutoff_sides = sum(1 for bg in edge_bands if interior_g > 8.0 and bg > max(28.0, interior_g * 1.15))
    if cutoff_sides >= 2:
        score -= 10.0
        warnings.append(
            f"Label edge touches {cutoff_sides} frame boundaries; check that printed declarations are not cropped or cut off."
        )

    from app.schemas.inspection import QualityCondition

    score = max(0.0, min(100.0, round(score, 1)))

    # Specific condition & actionable retake guidance (without fabricating readability)
    retake_guidance: List[str] = []
    if min_orig_dim < 400:
        quality_condition = QualityCondition.LOW_RESOLUTION
        retake_guidance.append("Move camera closer or switch to higher resolution (>= 720p) so statutory print is legible.")
    elif brightness_mean < 45.0:
        quality_condition = QualityCondition.TOO_DARK
        retake_guidance.append("Move to brighter, even lighting and avoid casting shadows over the package.")
    elif brightness_mean > 246.0 or (glare_ratio > 0.65 and contrast_std < 28.0):
        quality_condition = QualityCondition.OVEREXPOSED
        retake_guidance.append("Tilt package slightly away from direct overhead flash/glare on glossy film.")
    elif blur_score < 45.0:
        quality_condition = QualityCondition.BLURRED
        retake_guidance.append("Hold phone steady, tap to focus on the declaration block, and recapture.")
    elif abs(skew_deg) > 10.0 and not perspective_corrected:
        quality_condition = QualityCondition.ANGLED_DISTORTED
        retake_guidance.append("Hold camera parallel to the package face and fit the panel squarely in frame.")
    elif contrast_std < 20.0 or (score < 40.0 and len(warnings) >= 2):
        quality_condition = QualityCondition.INSUFFICIENT_EVIDENCE
        retake_guidance.append("Package surface lacks contrast/detail; recapture with flat lighting and full panel framing.")
    elif score < 80.0 or len(warnings) > 0:
        quality_condition = QualityCondition.ACCEPTABLE
        if blur_score < 70.0:
            retake_guidance.append("Optional: recapture steadier photo for sharper small print.")
        elif glare_ratio > 0.06 and contrast_std < 35.0:
            retake_guidance.append("Optional: reduce specular glare on printed panel if text is unclear.")
    else:
        quality_condition = QualityCondition.GOOD

    if score < 55.0 or blur_score < 45.0 or min_orig_dim < 400 or contrast_std < 20.0:
        readability = ReadabilityStatus.POOR
        retake_recommended = True
        retake_reason = (
            warnings[0]
            if warnings
            else f"Image rated {quality_condition.value} (score {score}/100); recapture recommended."
        )
    elif score < 80.0 or len(warnings) > 0:
        readability = ReadabilityStatus.FAIR
        retake_recommended = quality_condition in (
            QualityCondition.BLURRED,
            QualityCondition.TOO_DARK,
            QualityCondition.OVEREXPOSED,
            QualityCondition.LOW_RESOLUTION,
            QualityCondition.ANGLED_DISTORTED,
            QualityCondition.INSUFFICIENT_EVIDENCE,
        )
        retake_reason = warnings[0] if (retake_recommended and warnings) else None
    else:
        readability = ReadabilityStatus.GOOD
        retake_recommended = False
        retake_reason = None

    from app.services.quality_gate import issue
    blocking = issue(gray)
    if blocking:
        quality_condition = QualityCondition(blocking[0])
        retake_reason = blocking[1]
        retake_guidance.insert(0, retake_reason)
        readability = ReadabilityStatus.POOR
        retake_recommended = True
    elif quality_condition == QualityCondition.LOW_RESOLUTION:
        readability = ReadabilityStatus.FAIR
        # Advisory only. The readability gate alone controls retake_required.
        retake_recommended = True
        retake_reason = "Higher resolution may improve fine print recognition."
    return ImageQualityMetrics(
        retake_required=bool(blocking),
        blur_score=round(blur_score, 2),
        brightness_mean=round(brightness_mean, 2),
        contrast_std=round(contrast_std, 2),
        glare_ratio=round(glare_ratio, 4),
        skew_angle_deg=round(skew_deg, 2),
        perspective_corrected=perspective_corrected,
        auto_cropped=auto_cropped,
        user_cropped=user_cropped,
        denoised=True,
        contrast_enhanced=True,
        resized=resized,
        original_width_px=orig_w,
        original_height_px=orig_h,
        processed_width_px=proc_w,
        processed_height_px=proc_h,
        quality_score=score,
        readability_status=readability,
        quality_condition=quality_condition,
        retake_recommended=retake_recommended,
        retake_reason=retake_reason,
        retake_guidance=retake_guidance,
        warnings=warnings,
    )


def build_ocr_retry_variants(bgr: np.ndarray) -> List[Tuple[str, np.ndarray]]:
    """Build compact non-destructive OpenCV enhancement variants for difficult/glared/colored labels."""
    variants: List[Tuple[str, np.ndarray]] = []
    # 1. Green-channel contrast (turns red/yellow & green/white packaging print into high-contrast mono)
    g_ch = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(bgr[:, :, 1])
    variants.append(("green_channel_clahe", cv2.cvtColor(g_ch, cv2.COLOR_GRAY2BGR)))

    # 2. Illumination-normalized grayscale -> 3ch (helps shadows & uneven foil/bottle glare)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    bg = cv2.GaussianBlur(gray, (51, 51), 0)
    norm_gray = cv2.divide(gray, np.maximum(bg, 1), scale=235)
    norm_bgr = cv2.cvtColor(norm_gray, cv2.COLOR_GRAY2BGR)
    variants.append(("illumination_normalized", norm_bgr))

    # 3. Mild bilateral + CLAHE + unsharp sharpen for curved pouches
    bil = cv2.bilateralFilter(bgr, 5, 40, 40)
    lab = cv2.cvtColor(bil, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(8, 8))
    enhanced_lab = cv2.merge((clahe.apply(l_ch), a_ch, b_ch))
    enh_bgr = cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)
    blur_enh = cv2.GaussianBlur(enh_bgr, (0, 0), 1.0)
    unsharp = cv2.addWeighted(enh_bgr, 1.40, blur_enh, -0.40, 0)
    variants.append(("clahe_bilateral_unsharp", unsharp))

    return variants


# Preflight and submission often decode the exact same image within seconds.
# Retain only a bounded number of compressed intermediate artifacts in RAM.
_prepared = OrderedDict()
_prepare_lock = threading.Lock()
_prepare_slots = threading.BoundedSemaphore(2)
_prepare_keys = [threading.Lock() for _ in range(32)]


def preprocess_package_image(raw_bytes: bytes, crop: Optional[CropRegion] = None) -> Tuple[bytes, bytes, ImageQualityMetrics, ImageGeometryMeta]:
    key = (hashlib.sha256(raw_bytes).digest(), str(crop))
    with _prepare_lock:
        hit = _prepared.get(key)
    if hit is None:
        with _prepare_keys[hash(key) % len(_prepare_keys)], _prepare_slots:
            with _prepare_lock:
                hit = _prepared.get(key)
            if hit is None:
                hit = _prepare_uncached(raw_bytes, crop)
                if len(hit[0])+len(hit[1]) <= 8*1024*1024:
                    with _prepare_lock:
                        _prepared[key] = hit
                        if len(_prepared)>6:
                            _prepared.popitem(last=False)
    return hit[0], hit[1], hit[2].model_copy(deep=True), hit[3].model_copy(deep=True)


def _prepare_uncached(
    raw_bytes: bytes,
    crop: Optional[CropRegion] = None,
) -> Tuple[bytes, bytes, ImageQualityMetrics, ImageGeometryMeta]:
    """
    Run OpenCV preprocessing pipeline on raw uploaded bytes.
    Returns (cropped_png_bytes, preprocessed_png_bytes, ImageQualityMetrics, ImageGeometryMeta).
    """
    pil_img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_bytes))).convert("RGB")
    orig_w, orig_h = pil_img.size
    bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    user_cropped = False
    auto_cropped = False
    crop_x = 0
    crop_y = 0
    if crop is not None:
        x1 = int(round(crop.x * orig_w))
        y1 = int(round(crop.y * orig_h))
        x2 = min(orig_w, int(round((crop.x + crop.width) * orig_w)))
        y2 = min(orig_h, int(round((crop.y + crop.height) * orig_h)))
        if (x2 - x1) >= 150 and (y2 - y1) >= 150:
            bgr = bgr[y1:y2, x1:x2]
            crop_x, crop_y = x1, y1
            user_cropped = True
    else:
        bgr, auto_cropped, crop_x, crop_y = _auto_crop_uniform_margins(bgr)

    bgr, perspective_corrected, inv_persp = _apply_perspective_if_feasible(bgr)

    cropped_h, cropped_w = bgr.shape[:2]
    ok_crop, crop_buf = cv2.imencode(".png", bgr, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    if not ok_crop:
        raise RuntimeError("Failed to encode cropped PNG")
    cropped_png = crop_buf.tobytes()

    resized_bgr, resized = _resize_for_ocr(bgr)
    proc_h, proc_w = resized_bgr.shape[:2]
    scale_x = proc_w / float(cropped_w)
    scale_y = proc_h / float(cropped_h)

    deskewed_bgr, skew_deg = _estimate_and_deskew(resized_bgr)

    # Preserve crisp text on sharp labels via mild LAB CLAHE (clipLimit=1.15, no unsharp ringing); stronger CLAHE + unsharp when softer/low-contrast
    deskew_gray = cv2.cvtColor(deskewed_bgr, cv2.COLOR_BGR2GRAY)
    blur_raw = float(cv2.Laplacian(deskew_gray, cv2.CV_64F).var())
    contrast_raw = float(np.std(deskew_gray))

    lab = cv2.cvtColor(deskewed_bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clip_lim = 1.15 if (blur_raw >= 120.0 and contrast_raw >= 42.0) else 1.50
    clahe = cv2.createCLAHE(clipLimit=clip_lim, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l_chan)
    clahe_bgr = cv2.cvtColor(cv2.merge((l_enhanced, a_chan, b_chan)), cv2.COLOR_LAB2BGR)
    if blur_raw >= 120.0 and contrast_raw >= 42.0:
        enhanced_bgr = clahe_bgr
    else:
        gauss = cv2.GaussianBlur(clahe_bgr, (0, 0), 0.9)
        enhanced_bgr = cv2.addWeighted(clahe_bgr, 1.28, gauss, -0.28, 0)

    ok_proc, proc_buf = cv2.imencode(".png", enhanced_bgr, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    if not ok_proc:
        raise RuntimeError("Failed to encode preprocessed PNG")
    preprocessed_png = proc_buf.tobytes()

    quality = _assess_quality(
        original_bgr=bgr,
        orig_w=orig_w,
        orig_h=orig_h,
        proc_w=proc_w,
        proc_h=proc_h,
        skew_deg=skew_deg,
        perspective_corrected=perspective_corrected,
        auto_cropped=auto_cropped,
        user_cropped=user_cropped,
        resized=resized,
    )
    geometry = ImageGeometryMeta(
        crop_x=crop_x,
        crop_y=crop_y,
        cropped_width_px=cropped_w,
        cropped_height_px=cropped_h,
        scale_x=round(scale_x, 6),
        scale_y=round(scale_y, 6),
        skew_angle_deg=skew_deg,
        perspective_corrected=perspective_corrected,
        inv_perspective_matrix=inv_persp,
    )
    return cropped_png, preprocessed_png, quality, geometry


def map_ocr_bbox_to_original(
    bbox: List[int],
    ocr_w: int,
    ocr_h: int,
    orig_w: int,
    orig_h: int,
    applied_rotation_deg: int,
    geometry: Optional[ImageGeometryMeta],
) -> List[int]:
    """Map bounding box from OCR canvas coordinates back to unmodified original image pixel space."""
    x1, y1, x2, y2 = [float(v) for v in bbox]
    corners = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype="float64")

    # 1. Undo OCR rotation (90/180/270 CW)
    if applied_rotation_deg == 90:
        # rotated CW: (x_rot, y_rot) = (H - 1 - y, x) => x = y_rot, y = H - 1 - x_rot
        # original pre-rot width = ocr_h, height = ocr_w
        corners = np.column_stack([corners[:, 1], (ocr_w - 1) - corners[:, 0]])
        pre_rot_w, pre_rot_h = ocr_h, ocr_w
    elif applied_rotation_deg == 180:
        corners = np.column_stack([(ocr_w - 1) - corners[:, 0], (ocr_h - 1) - corners[:, 1]])
        pre_rot_w, pre_rot_h = ocr_w, ocr_h
    elif applied_rotation_deg == 270:
        # rotated CCW: (x_rot, y_rot) = (y, W - 1 - x) => x = W - 1 - y_rot, y = x_rot
        corners = np.column_stack([(ocr_h - 1) - corners[:, 1], corners[:, 0]])
        pre_rot_w, pre_rot_h = ocr_h, ocr_w
    else:
        pre_rot_w, pre_rot_h = ocr_w, ocr_h

    if geometry is None:
        return [
            max(0, int(round(np.min(corners[:, 0])))),
            max(0, int(round(np.min(corners[:, 1])))),
            min(orig_w, int(round(np.max(corners[:, 0])))),
            min(orig_h, int(round(np.max(corners[:, 1])))),
        ]

    # 2. Undo deskew rotation (-skew_angle_deg)
    if abs(geometry.skew_angle_deg) >= 0.5:
        cx, cy = pre_rot_w / 2.0, pre_rot_h / 2.0
        inv_rot = cv2.getRotationMatrix2D((cx, cy), -geometry.skew_angle_deg, 1.0)
        ones = np.ones((4, 1), dtype="float64")
        corners = (inv_rot @ np.hstack([corners, ones]).T).T

    # 3. Undo resize scale
    sx = geometry.scale_x if geometry.scale_x > 0 else 1.0
    sy = geometry.scale_y if geometry.scale_y > 0 else 1.0
    corners[:, 0] /= sx
    corners[:, 1] /= sy

    # 4. Undo perspective warp if applied
    if geometry.perspective_corrected and geometry.inv_perspective_matrix:
        mat = np.array(geometry.inv_perspective_matrix, dtype="float64")
        pts = corners.reshape(-1, 1, 2)
        corners = cv2.perspectiveTransform(pts, mat).reshape(4, 2)

    # 5. Undo crop offset
    corners[:, 0] += geometry.crop_x
    corners[:, 1] += geometry.crop_y

    ox1 = max(0, min(orig_w - 1, int(round(float(np.min(corners[:, 0]))))))
    oy1 = max(0, min(orig_h - 1, int(round(float(np.min(corners[:, 1]))))))
    ox2 = max(ox1 + 1, min(orig_w, int(round(float(np.max(corners[:, 0]))))))
    oy2 = max(oy1 + 1, min(orig_h, int(round(float(np.max(corners[:, 1]))))))
    return [ox1, oy1, ox2, oy2]
