from pathlib import Path
import shutil
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.core.config import settings
from app.schemas.inspection import PackageSide, ReadabilityStatus, ScanImageRecord
from app.schemas.ocr import ImageOCRResult, OCRLineBlock, OCRWordBox
from app.services import storage_service
from app.services.preprocessing_service import map_ocr_bbox_to_original

_RAPID_OCR_INSTANCE = None


def _get_rapid_ocr():
    global _RAPID_OCR_INSTANCE
    if _RAPID_OCR_INSTANCE is None:
        from rapidocr_onnxruntime import RapidOCR

        _RAPID_OCR_INSTANCE = RapidOCR()
    return _RAPID_OCR_INSTANCE


def resolve_tesseract_cmd() -> Optional[str]:
    candidates = [
        settings.TESSERACT_CMD.strip() if settings.TESSERACT_CMD else "",
        shutil.which("tesseract") or "",
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        str(Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def _run_rapid_paddle_ocr(bgr: np.ndarray, image_id: str, side: PackageSide) -> Tuple[str, List[OCRLineBlock], float, int]:
    """Run local PaddleOCR PP-OCRv4 models via RapidOCR ONNX Runtime."""
    engine = _get_rapid_ocr()
    result, _ = engine(bgr)
    if not result:
        return "", [], 0.0, 0

    raw_lines: List[OCRLineBlock] = []
    confs: List[float] = []
    word_count = 0

    # Sort detections top-to-bottom, left-to-right
    sorted_res = sorted(result, key=lambda r: (min(p[1] for p in r[0]), min(p[0] for p in r[0])))

    for idx, item in enumerate(sorted_res, start=1):
        poly, text, score = item
        text_clean = (text or "").strip()
        if not text_clean:
            continue
        conf_pct = round(float(score) * 100.0, 2)
        xs = [int(round(p[0])) for p in poly]
        ys = [int(round(p[1])) for p in poly]
        x1, y1, x2, y2 = max(0, min(xs)), max(0, min(ys)), max(xs), max(ys)

        tokens = text_clean.split()
        word_count += len(tokens)
        confs.append(conf_pct)

        # Approximate per-word boxes proportionally along line width
        span = max(1, x2 - x1)
        total_chars = max(1, sum(len(t) for t in tokens))
        words: List[OCRWordBox] = []
        cursor = x1
        for t in tokens:
            w_span = max(4, int(round(span * (len(t) / total_chars))))
            wx2 = min(x2, cursor + w_span)
            words.append(OCRWordBox(text=t, confidence=conf_pct, bbox=[cursor, y1, wx2, y2]))
            cursor = wx2 + 2

        raw_lines.append(
            OCRLineBlock(
                line_id=f"{image_id}-L{idx:03d}",
                image_id=image_id,
                side=side,
                text=text_clean,
                confidence=conf_pct,
                bbox=[x1, y1, x2, y2],
                words=words,
            )
        )

    raw_full_text = "\n".join(l.text for l in raw_lines)
    mean_conf = round(sum(confs) / len(confs), 2) if confs else 0.0
    return raw_full_text, raw_lines, mean_conf, word_count


def _run_tesseract_ocr(bgr: np.ndarray, tesseract_cmd: str, image_id: str, side: PackageSide) -> Tuple[str, List[OCRLineBlock], float, int]:
    import pytesseract
    from pytesseract import Output

    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    config = "--oem 3 --psm 6"
    data = pytesseract.image_to_data(rgb, lang="eng", config=config, output_type=Output.DICT)
    raw_text = pytesseract.image_to_string(rgb, lang="eng", config=config).strip()

    lines_map: Dict[Tuple[int, int, int], List[OCRWordBox]] = {}
    all_confs: List[float] = []

    for i in range(len(data["text"])):
        word = (data["text"][i] or "").strip()
        if not word:
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        if conf < 0:
            continue
        x, y, w, h = int(data["left"][i]), int(data["top"][i]), int(data["width"][i]), int(data["height"][i])
        if w <= 0 or h <= 0:
            continue
        key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
        lines_map.setdefault(key, []).append(
            OCRWordBox(text=word, confidence=round(conf, 2), bbox=[x, y, x + w, y + h])
        )
        all_confs.append(conf)

    blocks: List[OCRLineBlock] = []
    sorted_groups = sorted(lines_map.values(), key=lambda wg: (min(w.bbox[1] for w in wg), min(w.bbox[0] for w in wg)))
    for idx, wg in enumerate(sorted_groups, start=1):
        wg_sorted = sorted(wg, key=lambda w: w.bbox[0])
        x1 = min(w.bbox[0] for w in wg_sorted)
        y1 = min(w.bbox[1] for w in wg_sorted)
        x2 = max(w.bbox[2] for w in wg_sorted)
        y2 = max(w.bbox[3] for w in wg_sorted)
        blocks.append(
            OCRLineBlock(
                line_id=f"{image_id}-L{idx:03d}",
                image_id=image_id,
                side=side,
                text=" ".join(w.text for w in wg_sorted),
                confidence=round(sum(w.confidence for w in wg_sorted) / len(wg_sorted), 2),
                bbox=[x1, y1, x2, y2],
                words=wg_sorted,
            )
        )
    mean_conf = round(sum(all_confs) / len(all_confs), 2) if all_confs else 0.0
    return raw_text, blocks, mean_conf, len(all_confs)


def _run_ocr_engine(bgr: np.ndarray, image_id: str, side: PackageSide) -> Tuple[str, str, List[OCRLineBlock], float, int]:
    try:
        raw_text, lines, mean_conf, wc = _run_rapid_paddle_ocr(bgr, image_id, side)
        return "PaddleOCR (PP-OCRv4 local ONNX)", raw_text, lines, mean_conf, wc
    except ImportError:
        tess = resolve_tesseract_cmd()
        if not tess:
            raise RuntimeError("Neither rapidocr-onnxruntime (PaddleOCR) nor Tesseract OCR is installed locally.")
        raw_text, lines, mean_conf, wc = _run_tesseract_ocr(bgr, tess, image_id, side)
        return "Tesseract OCR (local)", raw_text, lines, mean_conf, wc


def extract_ocr_for_image(image_rec: ScanImageRecord) -> ImageOCRResult:
    """
    Run local OCR on a single preprocessed image.
    Preserves raw OCR text and tries 90/180/270 rotations if initial pass yields low yield.
    """
    img_path = storage_service.resolve_stored_path(image_rec.preprocessed_rel_path)
    bgr = cv2.imread(str(img_path))
    if bgr is None:
        raise RuntimeError(f"Failed to load preprocessed image at {img_path}")

    best_rot = 0
    engine_name, raw_text, lines, mean_conf, word_count = _run_ocr_engine(bgr, image_rec.image_id, image_rec.side)
    best_img = bgr

    if word_count < 3 or mean_conf < 45.0:
        for rot_deg, rot_code in [
            (90, cv2.ROTATE_90_CLOCKWISE),
            (180, cv2.ROTATE_180),
            (270, cv2.ROTATE_90_COUNTERCLOCKWISE),
        ]:
            cand_img = cv2.rotate(bgr, rot_code)
            _, c_raw, c_lines, c_conf, c_count = _run_ocr_engine(cand_img, image_rec.image_id, image_rec.side)
            if (c_count > word_count and c_conf >= mean_conf) or (c_conf > mean_conf + 12.0 and c_count >= 2):
                best_rot = rot_deg
                raw_text, lines, mean_conf, word_count = c_raw, c_lines, c_conf, c_count
                best_img = cand_img

    h, w = best_img.shape[:2]
    orig_w = image_rec.quality.original_width_px
    orig_h = image_rec.quality.original_height_px
    for ln in lines:
        ln.original_bbox = map_ocr_bbox_to_original(
            bbox=ln.bbox,
            ocr_w=w,
            ocr_h=h,
            orig_w=orig_w,
            orig_h=orig_h,
            applied_rotation_deg=best_rot,
            geometry=image_rec.geometry,
        )

    warnings: List[str] = []
    if image_rec.quality.readability_status == ReadabilityStatus.POOR:
        warnings.append("Source image quality is POOR; OCR results require manual verification.")
    if word_count == 0:
        warnings.append("No readable text detected by OCR on this package surface.")
    elif mean_conf < settings.OCR_LOW_CONFIDENCE_THRESHOLD:
        warnings.append(
            f"Mean OCR confidence ({mean_conf:.1f}%) is below {settings.OCR_LOW_CONFIDENCE_THRESHOLD:.0f}% threshold."
        )
    if best_rot != 0:
        warnings.append(f"Image required {best_rot}° rotation during OCR orientation recovery.")

    return ImageOCRResult(
        image_id=image_rec.image_id,
        side=image_rec.side,
        ocr_engine=engine_name,
        applied_rotation_deg=best_rot,
        canvas_width_px=w,
        canvas_height_px=h,
        mean_confidence=mean_conf,
        word_count=word_count,
        raw_full_text=raw_text,
        lines=lines,
        warnings=warnings,
    )
