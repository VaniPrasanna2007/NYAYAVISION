from contextlib import contextmanager
import hashlib
import os
import json
from pathlib import Path
import queue
import re
import shutil
import threading
from contextvars import ContextVar
import time
from typing import Any, Dict, Iterator, List, Optional, Tuple

import cv2
import numpy as np

from app.core.config import settings
from app.services import paddle_bridge, visual_review
from app.schemas.inspection import PackageSide, ReadabilityStatus, ScanImageRecord
from app.schemas.ocr import ImageOCRResult, OCRLineBlock, OCRWordBox, ScriptDetectionSummary
from app.services import storage_service
from app.services.preprocessing_service import build_ocr_retry_variants, map_ocr_bbox_to_original

# OpenCV otherwise starts a machine-wide pool alongside ONNX, Torch and Paddle.
_CPU_THREADS = 2
cv2.setNumThreads(_CPU_THREADS)
_RAPID_POOL: queue.Queue = queue.Queue(maxsize=3)
_RAPID_CREATED = 0
_RAPID_LOCK = threading.Lock()
_EASY_READERS: Dict[Tuple[str, ...], Any] = {}
_EASY_LOCK = threading.Lock()
_CACHED_CAPABILITIES: Optional[Dict[str, Any]] = None
_MEM_OCR_CACHE: Dict[str, Dict[str, Any]] = {}
_MEM_CACHE_LOCK = threading.Lock()


def _compute_pipeline_cache_version() -> str:
    """Bind OCR cache keys to exact preprocessing + OCR source bytes & model IDs so edits invalidate stale results."""
    h = hashlib.sha256()
    here = Path(__file__).resolve().parent
    for fname in ("preprocessing_service.py", "ocr_service.py", "declaration_service.py",
                  "quality_gate.py", "price_review.py", "paddle_worker.py", "paddle_bridge.py", "visual_review.py"):
        fpath = here / fname
        if fpath.exists():
            h.update(fpath.read_bytes())
    from importlib.metadata import version, PackageNotFoundError
    for package in ("rapidocr-onnxruntime", "onnxruntime", "easyocr", "opencv-python-headless"):
        try:
            h.update(version(package).encode())
        except PackageNotFoundError:
            h.update(b"missing")
    h.update((paddle_bridge.ROOT/"requirements-paddle.txt").read_bytes())
    h.update(f"RapidOCR|EasyOCR-hi-te|en-hi-te|{settings.R1_GEMINI_ENABLED}|{settings.R1_GEMINI_MODEL}".encode())
    from importlib.util import find_spec
    rapid = find_spec("rapidocr_onnxruntime")
    if rapid and rapid.origin:
        for weight in sorted((Path(rapid.origin).parent/"models").glob("*.onnx")):
            h.update(weight.read_bytes())
    if paddle_bridge.available():
        for model in paddle_bridge.MODELS:
            for file in sorted((paddle_bridge.MODEL_DIR/model).glob("inference.*")):
                h.update(file.read_bytes())
    return h.hexdigest()[:16]


_PIPELINE_CACHE_VERSION = _compute_pipeline_cache_version()
_CACHE_METRICS: Dict[str, int] = {"hits": 0, "misses": 0}

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
_LATIN_RE = re.compile(r"[A-Za-z]")


def detect_ocr_engine_capabilities(force_refresh: bool = False) -> Dict[str, Any]:
    """Probe installed local OCR engines and script/language packs honestly without fabricating support."""
    global _CACHED_CAPABILITIES
    if _CACHED_CAPABILITIES is not None and not force_refresh:
        return dict(_CACHED_CAPABILITIES)

    rapid_ok = False
    try:
        import rapidocr_onnxruntime  # noqa: F401
        rapid_ok = True
    except Exception:
        rapid_ok = False

    tess_cmd = resolve_tesseract_cmd()
    tess_langs: List[str] = []
    if tess_cmd:
        try:
            import pytesseract
            pytesseract.pytesseract.tesseract_cmd = tess_cmd
            tess_langs = sorted(set(pytesseract.get_languages(config="")))
        except Exception:
            tessdata_dir = Path(tess_cmd).parent / "tessdata"
            if tessdata_dir.exists():
                tess_langs = sorted(p.stem for p in tessdata_dir.glob("*.traineddata"))

    easy_ok = False
    try:
        import easyocr  # noqa: F401
        import torch  # noqa: F401
        easy_ok = True
    except Exception:
        easy_ok = False

    hindi_supported = ("hin" in tess_langs) or easy_ok
    telugu_supported = ("tel" in tess_langs) or easy_ok
    missing_scripts = []
    if not hindi_supported:
        missing_scripts.append("hin (Hindi / Devanagari)")
    if not telugu_supported:
        missing_scripts.append("tel (Telugu)")

    if not missing_scripts:
        reg_engine = "EasyOCR (hi+en, te+en)" if easy_ok else f"Tesseract ({', '.join(tess_langs)})"
        note = (
            f"Local OCR supports English/Latin (RapidOCR PP-OCRv4 ONNX) and regional Hindi Devanagari / Telugu ({reg_engine})."
        )
    else:
        note = (
            f"RapidOCR ONNX supports English/Latin & digits locally. Missing local models for: {', '.join(missing_scripts)} "
            "(Tesseract binary/tessdata or EasyOCR language weights not installed in environment; non-Latin text is not fabricated or transliterated)."
        )
    res = {
        "rapidocr_installed": rapid_ok,
        "rapidocr_scripts": ["latin", "digits"],
        "tesseract_installed": bool(tess_cmd),
        "tesseract_path": tess_cmd,
        "tesseract_langs": tess_langs,
        "easyocr_installed": easy_ok,
        "easyocr_scripts": ["latin", "devanagari", "telugu"] if easy_ok else [],
        "hindi_supported": hindi_supported,
        "telugu_supported": telugu_supported,
        "english_supported": rapid_ok or ("eng" in tess_langs) or easy_ok,
        "limitations_note": note,
    }
    _CACHED_CAPABILITIES = res
    return dict(res)


def analyze_script_coverage(lines: List[OCRLineBlock], capabilities: Dict[str, Any]) -> ScriptDetectionSummary:
    text = "\n".join(ln.text for ln in lines)
    latin_cnt = len(_LATIN_RE.findall(text))
    deva_cnt = len(_DEVANAGARI_RE.findall(text))
    tel_cnt = len(_TELUGU_RE.findall(text))

    scripts_found: List[str] = []
    if latin_cnt > 0:
        scripts_found.append("latin")
    if deva_cnt > 0:
        scripts_found.append("devanagari")
    if tel_cnt > 0:
        scripts_found.append("telugu")

    if len(scripts_found) > 1:
        dominant = "mixed"
    elif scripts_found:
        dominant = scripts_found[0]
    else:
        dominant = "unknown"

    non_latin = (deva_cnt > 0) or (tel_cnt > 0)
    hi_ok = bool(capabilities.get("hindi_supported"))
    te_ok = bool(capabilities.get("telugu_supported"))

    if hi_ok and te_ok:
        support_status = "supported"
    elif not hi_ok and not te_ok:
        support_status = "missing_hindi_telugu_models"
    else:
        support_status = "partial_latin_only"

    return ScriptDetectionSummary(
        dominant_script=dominant,
        scripts_found=scripts_found,
        non_latin_detected=non_latin,
        language_support_status=support_status,
        limitations_note=capabilities.get("limitations_note"),
    )


@contextmanager
def _checkout_rapid_ocr() -> Iterator[object]:
    """Checkout one isolated RapidOCR ONNX instance from a bounded 3-worker pool for concurrent side OCR."""
    global _RAPID_CREATED
    try:
        inst = _RAPID_POOL.get_nowait()
    except queue.Empty:
        with _RAPID_LOCK:
            if _RAPID_CREATED < 3:
                from rapidocr_onnxruntime import RapidOCR

                # The 1.2.3 adapter ignores thread kwargs and defaults to all cores per session.
                from rapidocr_onnxruntime import utils as ort_utils
                if hasattr(ort_utils, "SessionOptions"):
                    factory = ort_utils.SessionOptions

                    def bounded_options():
                        opt = factory()
                        opt.intra_op_num_threads = _CPU_THREADS
                        opt.inter_op_num_threads = 1
                        opt.add_session_config_entry("session.intra_op.allow_spinning", "0")
                        return opt

                    ort_utils.SessionOptions = bounded_options
                    try:
                        inst = RapidOCR()
                    finally:
                        ort_utils.SessionOptions = factory
                else:
                    inst = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
                _RAPID_CREATED += 1
            else:
                inst = None
        if inst is None:
            inst = _RAPID_POOL.get()
    try:
        yield inst
    finally:
        _RAPID_POOL.put(inst)


def _get_easyocr_reader(langs: Tuple[str, ...]):
    """Return a cached EasyOCR Reader for genuine Devanagari (hi+en) / Telugu (te+en) recognition."""
    key = tuple(langs)
    with _EASY_LOCK:
        reader = _EASY_READERS.get(key)
        if reader is None:
            import easyocr
            import torch
            torch.set_num_threads(_CPU_THREADS)

            reader = easyocr.Reader(list(key), gpu=False, verbose=False)
            _EASY_READERS[key] = reader
        return reader


def _run_easyocr_multilingual(
    bgr: np.ndarray,
    langs: Tuple[str, ...],
    image_id: str,
    side: PackageSide,
    *, detection_canvas: int = 2560,
) -> Tuple[str, List[OCRLineBlock], float, int]:
    """Run local EasyOCR recognition for Hindi Devanagari, Telugu, and mixed-script product text."""
    reader = _get_easyocr_reader(langs)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    import torch
    with torch.inference_mode():
        results = reader.readtext(rgb, detail=1, paragraph=False, canvas_size=detection_canvas)
    if not results:
        return "", [], 0.0, 0

    lines: List[OCRLineBlock] = []
    word_count = 0
    for idx, item in enumerate(results, start=1):
        poly, text, conf = item
        txt = (text or "").strip()
        if not txt:
            continue
        conf_pct = round(max(0.0, min(100.0, float(conf) * 100.0)), 2)
        xs = [int(round(p[0])) for p in poly]
        ys = [int(round(p[1])) for p in poly]
        x1, y1, x2, y2 = max(0, min(xs)), max(0, min(ys)), max(xs), max(ys)
        tokens = txt.split()
        word_count += len(tokens)
        span = max(1, x2 - x1)
        total_chars = max(1, sum(len(t) for t in tokens))
        words: List[OCRWordBox] = []
        cursor = x1
        for tok in tokens:
            w_span = max(4, int(round(span * (len(tok) / total_chars))))
            wx2 = min(x2, cursor + w_span)
            words.append(OCRWordBox(text=tok, confidence=conf_pct, bbox=[cursor, y1, wx2, y2]))
            cursor = wx2 + 2
        lines.append(
            OCRLineBlock(
                line_id=f"{image_id}-ML{idx:03d}",
                image_id=image_id,
                side=side,
                text=txt,
                confidence=conf_pct,
                bbox=[x1, y1, x2, y2],
                words=words,
            )
        )
    lines = _sort_lines_visual_order(lines)
    raw_full = "\n".join(l.text for l in lines)
    total_wt = sum(max(1, len(l.text)) for l in lines) or 1
    mean_conf = round(sum(l.confidence * max(1, len(l.text)) for l in lines) / total_wt, 2) if lines else 0.0
    return raw_full, lines, mean_conf, word_count


def _get_rapid_ocr():
    from rapidocr_onnxruntime import RapidOCR

    with _checkout_rapid_ocr() as inst:
        return inst if isinstance(inst, RapidOCR) else inst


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


def _run_rapid_paddle_ocr(
    bgr: np.ndarray,
    image_id: str,
    side: PackageSide,
    *,
    box_thresh: float = 0.35,
    unclip_ratio: float = 1.80,
    use_cls: bool = True,
) -> Tuple[str, List[OCRLineBlock], float, int]:
    """Run local PaddleOCR ONNX models via thread-safe RapidOCR ONNX worker pool."""
    # RapidOCR 1.2 scales the short side to 736. Pad extreme ratios for inference
    # only to bound intermediate pixels without resampling the label.
    h, w = bgr.shape[:2]
    if max(h,w) > min(h,w)*5:
        edge = max(h,w)//5
        bgr = cv2.copyMakeBorder(bgr, 0, max(0,edge-h), 0, max(0,edge-w), cv2.BORDER_REPLICATE)
    with _checkout_rapid_ocr() as engine:
        result, _ = engine(bgr, box_thresh=box_thresh, unclip_ratio=unclip_ratio, use_cls=use_cls)  # type: ignore[misc]
    if result and max(h,w)>min(h,w)*5:
        result = [r for r in result if min(x for x,_ in r[0]) < w and min(y for _,y in r[0]) < h]
        for box, _, _ in result:
            for point in box:
                point[0], point[1] = min(w,point[0]), min(h,point[1])
    return _structure_rows(result, image_id, side)


def _structure_rows(result, image_id, side):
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
    if raw_lines:
        total_wt = sum(max(1, len(l.text)) for l in raw_lines)
        mean_conf = round(
            sum(l.confidence * max(1, len(l.text)) for l in raw_lines) / total_wt,
            2,
        )
    else:
        mean_conf = 0.0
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


def _run_ocr_engine(
    bgr: np.ndarray,
    image_id: str,
    side: PackageSide,
    *,
    box_thresh: float = 0.35,
    unclip_ratio: float = 1.80,
    use_cls: bool = True,
) -> Tuple[str, str, List[OCRLineBlock], float, int]:
    try:
        raw_text, lines, mean_conf, wc = _run_rapid_paddle_ocr(
            bgr,
            image_id,
            side,
            box_thresh=box_thresh,
            unclip_ratio=unclip_ratio,
            use_cls=use_cls,
        )
        return "PaddleOCR (RapidOCR local ONNX)", raw_text, lines, mean_conf, wc
    except ImportError:
        tess = resolve_tesseract_cmd()
        if not tess:
            raise RuntimeError("Neither rapidocr-onnxruntime (PaddleOCR) nor Tesseract OCR is installed locally.")
        raw_text, lines, mean_conf, wc = _run_tesseract_ocr(bgr, tess, image_id, side)
        return "Tesseract OCR (local)", raw_text, lines, mean_conf, wc


_DEFAULT_RUN_OCR_ENGINE = _run_ocr_engine


def _rotate_bbox_back_to_zero(
    bbox: List[int],
    rot_w: int,
    rot_h: int,
    deg: int,
) -> List[int]:
    """Map [x1, y1, x2, y2] from a rotated OCR pass (90/180/270) back into 0-degree preprocessed canvas space."""
    if deg == 0:
        return bbox
    x1, y1, x2, y2 = bbox
    corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    if deg == 90:
        mapped = [(cy, (rot_w - 1) - cx) for cx, cy in corners]
        canvas_w, canvas_h = rot_h, rot_w
    elif deg == 180:
        mapped = [((rot_w - 1) - cx, (rot_h - 1) - cy) for cx, cy in corners]
        canvas_w, canvas_h = rot_w, rot_h
    elif deg == 270:
        mapped = [((rot_h - 1) - cy, cx) for cx, cy in corners]
        canvas_w, canvas_h = rot_h, rot_w
    else:
        return bbox
    xs = [p[0] for p in mapped]
    ys = [p[1] for p in mapped]
    bx1 = max(0, min(canvas_w - 1, min(xs)))
    by1 = max(0, min(canvas_h - 1, min(ys)))
    bx2 = max(bx1 + 1, min(canvas_w, max(xs)))
    by2 = max(by1 + 1, min(canvas_h, max(ys)))
    return [bx1, by1, bx2, by2]


def _box_overlap_ratio(a: List[int], b: List[int]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = float((ix2 - ix1) * (iy2 - iy1))
    area_a = float(max(1, (ax2 - ax1) * (ay2 - ay1)))
    area_b = float(max(1, (bx2 - bx1) * (by2 - by1)))
    return inter / min(area_a, area_b)


def _box_iou(a: List[int], b: List[int]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = float((ix2 - ix1) * (iy2 - iy1))
    area_a = float(max(1, (ax2 - ax1) * (ay2 - ay1)))
    area_b = float(max(1, (bx2 - bx1) * (by2 - by1)))
    return inter / max(1.0, area_a + area_b - inter)


def _has_consumer_care_phone(text: str) -> bool:
    return bool(
        re.search(
            r"(?:1800[\s\-]?\d{2,4}[\s\-]?\d{2,5}|\+?91[\s\-]?[6-9]\d{4}[\s\-]?\d{5}|\b[6-9]\d{9}\b)",
            text,
        )
    )


def _has_party_or_pin(text: str) -> bool:
    return bool(
        re.search(
            r"(?:mfd|mfg|mkt|nikt|manufactured|marketed|packed|imported|pvt\.?\s*ltd|limited|indialtd)\b",
            text,
            re.I,
        )
    ) and bool(re.search(r"(?<!\d)[1-9]\d{2}\s?\d{3}(?!\d)", text))


def _has_consumer_care_cue(text: str) -> bool:
    return bool(
        re.search(
            r"(?:1800[\s\-]?\d{2,4}|[\w.\-]+@[\w.\-]+\.\w+|\+?91[\s\-]?[6-9]\d{9}|consumer\s*care|customer\s*care)",
            text,
            re.I,
        )
    )


def _has_statutory_values(text: str) -> bool:
    has_mrp_val = bool(
        re.search(r"(?:mrp|max\.?\s*retail|₹|rs\.?|r5\.?|inr|r[ae]?\s*\d{2,5}\s*/-)[^0-9]{0,20}\d+|\b[1-9]\d{0,4}\s*/-", text, re.I)
    )
    has_nq_val = bool(
        re.search(r"(?:net\s*(?:wt|qty|quantity|weight|vol)[^0-9]{0,20}\d|\b\d+(?:\.\d+)?\s*(?:kg|g|gm|ml|l)\b)", text, re.I)
    )
    has_date_val = bool(
        re.search(
            r"\b(?:0?[1-9]|1[0-2])\s*[/\-]\s*20\d{2}\b"
            r"|\b(?:0?[1-9]|[12]\d|3[01])\s*[/\-:]\s*(?:0?[1-9]|1[0-2])\s*[/\-:]\s*\d{2,4}\b"
            r"|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s,\-']*20\d{2}",
            text,
            re.I,
        )
    )
    return has_mrp_val and has_nq_val and has_date_val


_ORIENTATION_VOCAB_RE = __import__("re").compile(
    r"\b(?:net|weight|wt|qty|quantity|mrp|incl|all|taxes|unit|sale|price|"
    r"batch|lot|date|mfg|pkd|packed|best|before|months|years|expiry|use|"
    r"manufactured|marketed|imported|by|india|product|ingredients|"
    r"nutrition|nutritional|information|protein|energy|carbohydrate|fat|"
    r"sodium|sugar|customer|consumer|care|complaints|feedback|queries|"
    r"contact|email|store|cool|dry|place|pvt|ltd|limited|private|gram|"
    r"kcal|fssai|rs|inr)\b",
    __import__("re").I,
)


def _score_orientation_candidate(
    raw_text: str,
    lines: List[OCRLineBlock],
    mean_conf: float,
    word_count: int,
) -> float:
    """Score uprightness & readability of an OCR pass without favoring upside-down merged text."""
    import re
    if not lines or word_count == 0:
        return 0.0
    horiz_count = sum(1 for ln in lines if (ln.bbox[2] - ln.bbox[0]) >= (ln.bbox[3] - ln.bbox[1]))
    horiz_ratio = horiz_count / max(len(lines), 1)
    anchor_hits = len(_ORIENTATION_VOCAB_RE.findall(raw_text or ""))
    spaced_words = len(re.findall(r"\b[a-zA-Z]{2,14}\b", raw_text or ""))
    long_blobs = sum(1 for _ in re.findall(r"[A-Za-z]{16,}", raw_text or ""))
    horiz_w = 120.0 if word_count >= 8 else 35.0
    return (
        horiz_ratio * horiz_w
        + mean_conf * 0.55
        + min(word_count, 180) * 0.40
        + min(anchor_hits, 45) * 2.5
        + min(spaced_words, 100) * 0.35
        - long_blobs * 4.0
    )


def _sort_lines_visual_order(lines: List[OCRLineBlock]) -> List[OCRLineBlock]:
    """Order OCR blocks left-to-right within aligned horizontal rows, then top-to-bottom."""
    if not lines:
        return []
    heights = sorted(max(8, ln.bbox[3] - ln.bbox[1]) for ln in lines)
    med_h = heights[len(heights) // 2]
    row_tol = max(10, int(med_h * 0.45))

    rows: List[Tuple[float, List[OCRLineBlock]]] = []
    for ln in sorted(lines, key=lambda item: ((item.bbox[1] + item.bbox[3]) * 0.5, item.bbox[0])):
        yc = (ln.bbox[1] + ln.bbox[3]) * 0.5
        placed = False
        for idx, (row_y, row_items) in enumerate(rows):
            if abs(yc - row_y) <= row_tol:
                row_items.append(ln)
                rows[idx] = (sum((x.bbox[1] + x.bbox[3]) * 0.5 for x in row_items) / len(row_items), row_items)
                placed = True
                break
        if not placed:
            rows.append((yc, [ln]))

    ordered: List[OCRLineBlock] = []
    for _, row_items in sorted(rows, key=lambda r: r[0]):
        row_items.sort(key=lambda item: item.bbox[0])
        ordered.extend(row_items)
    return ordered


def _rescue_statutory_panel_crops(
    best_img: np.ndarray,
    existing_lines: List[OCRLineBlock],
    image_id: str,
    side: PackageSide,
    unenhanced_bgr: Optional[np.ndarray] = None,
) -> Tuple[List[OCRLineBlock], set[str]]:
    """
    Crop & upscale (2.5x) compact statutory value panels (Net Weight / MRP / Unit Price / Batch / Date)
    to recover stamped or tight dot-matrix tokens (e.g. '0.79/G', '02/06/23', split 'RS. 199/-')
    without inflating OCR confidence scores.
    """
    import re
    if side not in (PackageSide.BACK, PackageSide.SIDE) or not existing_lines:
        return [], set()

    bh, bw = best_img.shape[:2]
    if bh < 300 or bw < 300 or max(bh, bw) > 2800:
        return [], set()

    anchor_re = re.compile(
        r"(?:net\s*(?:wt|weight|qty|quantity)|mrp|incl\.?\s*of\s*all\s*tax|(?:unit|umit)\s*sale\s*price|"
        r"batch\s*no|lot\s*no|date\s*of\s*mfg|mfg\.?\s*date|pkd|best\s*before)",
        re.I,
    )
    existing_joined = "\n".join(ln.text for ln in existing_lines)
    has_mashed_party = bool(re.search(r"[A-Za-z]{14,}", existing_joined))
    party_anchor_re = re.compile(r"(?:mfg|mkt|mfd|manufactured|packed).{0,8}by", re.I)
    anchor_lines = [
        ln for ln in existing_lines
        if anchor_re.search(ln.text) or (has_mashed_party and party_anchor_re.search(ln.text))
    ]
    if not anchor_lines:
        return [], set()

    # Group contiguous anchor lines into up to 2 compact label-panel bounding regions
    anchor_lines.sort(key=lambda ln: ln.bbox[1])
    clusters: List[List[OCRLineBlock]] = []
    for ln in anchor_lines:
        if not clusters or ln.bbox[1] - clusters[-1][-1].bbox[3] > min(110, max(55, int(bh * 0.06))):
            clusters.append([ln])
        else:
            clusters[-1].append(ln)

    rescued: List[OCRLineBlock] = []
    replaced_ids: set[str] = set()
    def read_panel(cluster):
        y0 = max(0, min(ln.bbox[1] for ln in cluster) - min(170, max(70, int(bh * 0.10))))
        y1 = min(bh, max(ln.bbox[3] for ln in cluster) + 60)
        x_min = min(ln.bbox[0] for ln in cluster)
        x_max = max(ln.bbox[2] for ln in cluster)
        panel_w = max(200, x_max - x_min)
        x0 = max(0, x_min - min(140, max(70, int(bw * 0.09))))
        x1 = min(bw, max(x_max + max(160, int(panel_w * 0.85)), int(x0 + panel_w * 1.45)))
        crop = best_img[y0:y1, x0:x1]
        ch, cw = crop.shape[:2]
        if ch < 40 or cw < 80:
            return None
        zoom = min(2.4, 1850.0 / float(max(ch, cw))) if max(ch, cw) > 650 else 2.4
        zoom = max(1.6, zoom)
        up = cv2.resize(crop, (int(cw * zoom), int(ch * zoom)), interpolation=cv2.INTER_CUBIC)
        _, _, c_lines, _, _ = _run_ocr_engine(up, image_id, side, box_thresh=0.30, unclip_ratio=1.85, use_cls=False)
        return x0, y0, x1, y1, crop, zoom, c_lines

    # Independent ONNX passes share the bounded engine pool. Merge in reading
    # order so duplicate selection and EasyOCR fallback remain deterministic.
    if len(clusters) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            panels = list(pool.map(read_panel, clusters[:2]))
    else:
        panels = [read_panel(clusters[0])]
    for panel in panels:
        if panel is None:
            continue
        x0, y0, x1, y1, crop, zoom, c_lines = panel
        panel_local_lines = [
            ln.text
            for ln in existing_lines
            if not (ln.bbox[2] < x0 or ln.bbox[0] > x1 or ln.bbox[3] < y0 or ln.bbox[1] > y1)
        ]
        combined_panel_txt = "\n".join(panel_local_lines + [cl.text for cl in c_lines])
        has_panel_price = bool(
            re.search(
                r"(?:(?:\b(?:rs|r5|inr)\.?|₹)[ \t]*[0-9]+|\bmrp\b[ \t:.-]{0,6}[0-9]+)",
                combined_panel_txt,
                re.I,
            )
        )
        if not has_panel_price:
            if detect_ocr_engine_capabilities().get("easyocr_installed"):
                try:
                    src_for_easy = (
                        unenhanced_bgr[y0:y1, x0:x1]
                        if (unenhanced_bgr is not None and unenhanced_bgr.shape[:2] == best_img.shape[:2])
                        else crop
                    )
                    _, e_lines, _, _ = _run_easyocr_multilingual(src_for_easy, ("en",), image_id, side)
                    if e_lines:
                        for el in e_lines:
                            etxt = el.text.strip()
                            if len(etxt) < 2:
                                continue
                            mapped_bbox = [
                                max(0, min(bw - 1, x0 + el.bbox[0])),
                                max(0, min(bh - 1, y0 + el.bbox[1])),
                                max(1, min(bw, x0 + el.bbox[2])),
                                max(1, min(bh, y0 + el.bbox[3])),
                            ]
                            if not any(_box_overlap_ratio(mapped_bbox, ad.bbox) >= 0.55 and ad.text.lower() == etxt.lower() for ad in rescued):
                                rescued.append(
                                    OCRLineBlock(
                                        line_id=f"{image_id}-EC{len(rescued)+1:03d}",
                                        image_id=image_id,
                                        side=side,
                                        text=etxt,
                                        confidence=el.confidence,
                                        bbox=mapped_bbox,
                                        words=[
                                            OCRWordBox(
                                                text=w.text,
                                                confidence=w.confidence,
                                                bbox=[
                                                    max(0, min(bw - 1, x0 + w.bbox[0])),
                                                    max(0, min(bh - 1, y0 + w.bbox[1])),
                                                    max(1, min(bw, x0 + w.bbox[2])),
                                                    max(1, min(bh, y0 + w.bbox[3])),
                                                ],
                                            )
                                            for w in el.words
                                        ],
                                    )
                                )
                except Exception:
                    pass
        for cl in c_lines:
            txt_clean = cl.text.strip()
            if len(txt_clean) < 2:
                continue
            mapped_bbox = [
                max(0, min(bw - 1, x0 + int(round(cl.bbox[0] / zoom)))),
                max(0, min(bh - 1, y0 + int(round(cl.bbox[1] / zoom)))),
                max(1, min(bw, x0 + int(round(cl.bbox[2] / zoom)))),
                max(1, min(bh, y0 + int(round(cl.bbox[3] / zoom)))),
            ]
            mapped_words = [
                OCRWordBox(
                    text=w.text,
                    confidence=w.confidence,
                    bbox=[
                        max(0, min(bw - 1, x0 + int(round(w.bbox[0] / zoom)))),
                        max(0, min(bh - 1, y0 + int(round(w.bbox[1] / zoom)))),
                        max(1, min(bw, x0 + int(round(w.bbox[2] / zoom)))),
                        max(1, min(bh, y0 + int(round(w.bbox[3] / zoom)))),
                    ],
                )
                for w in cl.words
            ]

            overlaps = [(_box_overlap_ratio(mapped_bbox, ex.bbox), ex) for ex in existing_lines if ex.line_id not in replaced_ids]
            max_ov, max_ex = max(overlaps, key=lambda t: t[0], default=(0.0, None))
            # If zoomed ROI cleanly splits or adds trailing numeric/date/unit characters
            if max_ov >= 0.40 and max_ex is not None:
                ex_txt = max_ex.text.strip()
                if txt_clean.lower() == ex_txt.lower():
                    continue
                if not any(c.isdigit() for c in txt_clean) and not any(c.isdigit() for c in ex_txt):
                    continue
                is_better_slash_or_unit = (
                    ("/" in txt_clean and "/" not in ex_txt and bool(re.search(r"\d", txt_clean)))
                    or (bool(re.search(r"\d\s*/\s*[a-zA-Z]+", txt_clean)) and txt_clean.lower() != ex_txt.lower() and len(txt_clean) >= len(ex_txt))
                    or (len(txt_clean) >= len(ex_txt) + 3 and cl.confidence >= max(65.0, max_ex.confidence - 6.0))
                )
                # Keep split standalone price/code tokens alongside merged label lines without replacing clean text
                is_split_subtoken = (
                    len(txt_clean) + 6 <= len(ex_txt)
                    and txt_clean.rstrip("/-").lower() not in ("", "axes):", "price")
                    and bool(re.search(r"(?:₹|rs|r5|\d{2,}|/[a-z])", txt_clean, re.I))
                )
                if not (is_better_slash_or_unit or is_split_subtoken):
                    continue
                if is_better_slash_or_unit and not is_split_subtoken and "/" in txt_clean and len(txt_clean) <= len(ex_txt) + 2:
                    replaced_ids.add(max_ex.line_id)
            if any(_box_overlap_ratio(mapped_bbox, ad.bbox) >= 0.55 and ad.text.lower() == txt_clean.lower() for ad in rescued):
                continue
            rescued.append(
                OCRLineBlock(
                    line_id=cl.line_id,
                    image_id=image_id,
                    side=side,
                    text=txt_clean,
                    confidence=cl.confidence,
                    bbox=mapped_bbox,
                    words=mapped_words,
                )
            )
    return rescued, replaced_ids


def _map_crop_lines(
    crop_lines: List[OCRLineBlock],
    x0: int,
    y0: int,
    zoom: float,
    bw: int,
    bh: int,
    image_id: str,
    side: PackageSide,
    id_prefix: str,
) -> List[OCRLineBlock]:
    """Map crop-local OCR boxes back into full rotated-image coordinates."""
    mapped: List[OCRLineBlock] = []
    for idx, cl in enumerate(crop_lines, start=1):
        txt = cl.text.strip()
        if len(txt) < 2:
            continue
        bx = [
            max(0, min(bw - 1, x0 + int(round(cl.bbox[0] / zoom)))),
            max(0, min(bh - 1, y0 + int(round(cl.bbox[1] / zoom)))),
            max(1, min(bw, x0 + int(round(cl.bbox[2] / zoom)))),
            max(1, min(bh, y0 + int(round(cl.bbox[3] / zoom)))),
        ]
        m_words = [
            OCRWordBox(
                text=w.text,
                confidence=w.confidence,
                bbox=[
                    max(0, min(bw - 1, x0 + int(round(w.bbox[0] / zoom)))),
                    max(0, min(bh - 1, y0 + int(round(w.bbox[1] / zoom)))),
                    max(1, min(bw, x0 + int(round(w.bbox[2] / zoom)))),
                    max(1, min(bh, y0 + int(round(w.bbox[3] / zoom)))),
                ],
            )
            for w in cl.words
        ]
        mapped.append(
            OCRLineBlock(
                line_id=f"{image_id}-{id_prefix}{idx:03d}",
                image_id=image_id,
                side=side,
                text=txt,
                confidence=cl.confidence,
                bbox=bx,
                words=m_words,
            )
        )
    return mapped


def _rescue_dark_front_headline(
    src_img: np.ndarray,
    existing_lines: List[OCRLineBlock],
    image_id: str,
    side: PackageSide,
) -> Tuple[List[OCRLineBlock], set[str]]:
    """
    Recover white/light stylized display typography on dark-colored FRONT panels
    (e.g. curved red/maroon snack pouches) using polarity inversion and targeted EasyOCR.
    """
    import re
    if side != PackageSide.FRONT or not existing_lines:
        return [], set()
    bh, bw = src_img.shape[:2]
    if bh < 240 or bw < 240:
        return [], set()

    prominent = [ln for ln in existing_lines if (ln.bbox[3] - ln.bbox[1]) >= max(20, int(bh * 0.015))]
    if not prominent:
        return [], set()
    weak_prominent = [
        ln for ln in prominent
        if ln.confidence < 77.0 or bool(re.search(r"[A-Za-z]{10,}", ln.text))
    ]
    if not weak_prominent:
        return [], set()

    x0 = max(0, min(ln.bbox[0] for ln in prominent) - 60)
    y0 = max(0, min(ln.bbox[1] for ln in prominent) - 45)
    x1 = min(bw, max(ln.bbox[2] for ln in prominent) + 60)
    y1 = min(bh, max(ln.bbox[3] for ln in prominent) + 45)
    crop = src_img[y0:y1, x0:x1]
    if crop.shape[0] < 40 or crop.shape[1] < 80:
        return [], set()

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    med = float(np.median(gray))
    rescued: List[OCRLineBlock] = []
    replaced_ids: set[str] = set()

    if med < 145.0:
        inv = cv2.cvtColor(255 - gray, cv2.COLOR_GRAY2BGR)
        _, _, r_lines, _, _ = _run_ocr_engine(inv, image_id, side, box_thresh=0.28, unclip_ratio=1.85, use_cls=False)
        rescued.extend(_map_crop_lines(r_lines, x0, y0, 1.0, bw, bh, image_id, side, "FINV"))

    need_easy = any(ln.confidence < 76.5 for ln in weak_prominent)
    if need_easy and detect_ocr_engine_capabilities().get("easyocr_installed"):
        try:
            _, e_lines, _, _ = _run_easyocr_multilingual(crop, ("en",), image_id, side)
            mapped_e = _map_crop_lines(e_lines, x0, y0, 1.0, bw, bh, image_id, side, "FEZY")
            for me in mapped_e:
                if not any(_box_overlap_ratio(me.bbox, rl.bbox) >= 0.6 and rl.text.lower() == me.text.lower() for rl in rescued):
                    rescued.append(me)
        except Exception:
            pass

    if rescued:
        for wl in weak_prominent:
            for nl in rescued:
                ov = _box_overlap_ratio(wl.bbox, nl.bbox)
                y_ov = min(wl.bbox[3], nl.bbox[3]) - max(wl.bbox[1], nl.bbox[1])
                if ov >= 0.25 or (y_ov >= min(14, wl.bbox[3] - wl.bbox[1]) * 0.45 and len(nl.text) >= 4):
                    replaced_ids.add(wl.line_id)
                    break
    return rescued, replaced_ids


def _rescue_consumer_care_panel(
    src_img: np.ndarray,
    existing_lines: List[OCRLineBlock],
    image_id: str,
    side: PackageSide,
) -> Tuple[List[OCRLineBlock], set[str]]:
    """
    Recover phone numbers in dark/reverse-polarity Consumer Care bands when cue text was found
    without digits (e.g. white-on-teal/maroon customer care blocks).
    """
    import re
    if side not in (PackageSide.BACK, PackageSide.SIDE) or not existing_lines:
        return [], set()
    bh, bw = src_img.shape[:2]
    if bh < 300 or bw < 300:
        return [], set()

    cc_cues = [
        ln for ln in existing_lines
        if re.search(r"(?:consumer\s*care|customer\s*care|customercare|toll\s*free|wecare|complaints|feedback)", ln.text, re.I)
    ]
    if not cc_cues:
        return [], set()

    cc_cues.sort(key=lambda ln: ln.bbox[1])
    target = cc_cues[0]
    y0 = max(0, target.bbox[1] - 60)
    y1 = min(bh, target.bbox[3] + max(110, int(bh * 0.14)))
    x0 = max(0, target.bbox[0] - 40)
    x1 = min(bw, max(target.bbox[2] + 40, int(bw * 0.96)))
    crop = src_img[y0:y1, x0:x1]
    if crop.shape[0] < 40 or crop.shape[1] < 100:
        return [], set()

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    med = float(np.median(gray))
    inv_bgr = cv2.cvtColor(255 - gray, cv2.COLOR_GRAY2BGR) if med < 155.0 else crop
    _, _, r_lines, _, _ = _run_ocr_engine(inv_bgr, image_id, side, box_thresh=0.28, unclip_ratio=1.85, use_cls=False)
    rescued = _map_crop_lines(r_lines, x0, y0, 1.0, bw, bh, image_id, side, "CCINV")

    phone_digit_re = re.compile(
        r"\b(?:1[8O]00[\s\-]?[0-9IlOo]{2,4}[\s\-]?[0-9IlOo]{4}|1[8O]00[0-9IlOo]{6,7}|(?:\+?91[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5})\b"
    )
    joined_cc = "\n".join(l.text for l in rescued)
    if not phone_digit_re.search(joined_cc) and detect_ocr_engine_capabilities().get("easyocr_installed"):
        try:
            _, e_lines, _, _ = _run_easyocr_multilingual(inv_bgr, ("en",), image_id, side)
            mapped_e = _map_crop_lines(e_lines, x0, y0, 1.0, bw, bh, image_id, side, "CCEZ")
            full_cc_added = [me for me in mapped_e if phone_digit_re.search(me.text)]
            if full_cc_added:
                rescued = [
                    rl for rl in rescued
                    if not re.search(r"1[8O]00[\s\-]?[0-9IlOo]{2,4}[\s\-]?[0-9IlOo]{1,3}\b", rl.text)
                ]
            for me in mapped_e:
                if phone_digit_re.search(me.text) or "customer" in me.text.lower() or "care" in me.text.lower():
                    rescued.append(me)
        except Exception:
            pass
    return rescued, set()


def _rescue_small_print_bands(
    best_img: np.ndarray,
    existing_lines: List[OCRLineBlock],
    image_id: str,
    side: PackageSide,
) -> Tuple[List[OCRLineBlock], set[str]]:
    """Run targeted OCR on top/bottom bands (address/consumer care & MRP/NetQty/date) when statutory cues are missing."""
    bh, bw = best_img.shape[:2]
    if bh < 350 or bw < 350 or max(bh, bw) > 2600:
        return [], set()

    raw_joined = "\n".join(ln.text for ln in existing_lines)
    need_top = (not _has_party_or_pin(raw_joined)) or (not _has_consumer_care_cue(raw_joined))
    need_bot = (not _has_statutory_values(raw_joined)) or (not _has_consumer_care_phone(raw_joined))

    bands: List[Tuple[int, int]] = []
    if need_top:
        bands.append((0, int(bh * 0.50)))
    if need_bot:
        bands.append((int(bh * 0.45) if not _has_consumer_care_phone(raw_joined) else int(bh * 0.60), bh))
    if not bands:
        return [], set()

    zoom = 1.35 if max(bh, bw) < 1600 else 1.0
    rescued: List[OCRLineBlock] = []
    replaced_ids: set[str] = set()

    def _run_band(band: Tuple[int, int]):
        y0, y1 = band
        crop = best_img[y0:y1, 0:bw]
        ch, cw = crop.shape[:2]
        if ch < 100 or cw < 120:
            return y0, []
        up = cv2.resize(crop, (int(cw * zoom), int(ch * zoom)), interpolation=cv2.INTER_CUBIC) if zoom > 1.05 else crop
        _, _, b_lines, _, _ = _run_ocr_engine(up, image_id, side, box_thresh=0.28, unclip_ratio=1.85, use_cls=False)
        return y0, b_lines

    from concurrent.futures import ThreadPoolExecutor

    if len(bands) > 1:
        with ThreadPoolExecutor(max_workers=2) as pool:
            band_results = list(pool.map(_run_band, bands))
    else:
        band_results = [_run_band(bands[0])]

    for y0, b_lines in band_results:
        for bl in b_lines:
            txt_clean = bl.text.strip()
            if len(txt_clean) < 3:
                continue
            mapped_bbox = [
                max(0, min(bw - 1, int(round(bl.bbox[0] / zoom)))),
                max(0, min(bh - 1, y0 + int(round(bl.bbox[1] / zoom)))),
                max(1, min(bw, int(round(bl.bbox[2] / zoom)))),
                max(1, min(bh, y0 + int(round(bl.bbox[3] / zoom)))),
            ]
            mapped_words = [
                OCRWordBox(
                    text=w.text,
                    confidence=w.confidence,
                    bbox=[
                        max(0, min(bw - 1, int(round(w.bbox[0] / zoom)))),
                        max(0, min(bh - 1, y0 + int(round(w.bbox[1] / zoom)))),
                        max(1, min(bw, int(round(w.bbox[2] / zoom)))),
                        max(1, min(bh, y0 + int(round(w.bbox[3] / zoom)))),
                    ],
                )
                for w in bl.words
            ]
            overlaps = [(_box_overlap_ratio(mapped_bbox, ex.bbox), ex) for ex in existing_lines if ex.line_id not in replaced_ids]
            max_ov, max_ex = max(overlaps, key=lambda t: t[0], default=(0.0, None))
            if max_ov >= 0.40 and max_ex is not None:
                better_read = (
                    len(txt_clean) >= len(max_ex.text.strip()) + 4
                    and bl.confidence >= max(65.0, max_ex.confidence - 4.0)
                ) or (bl.confidence >= max_ex.confidence + 10.0 and len(txt_clean) >= len(max_ex.text.strip()))
                if not better_read:
                    continue
                replaced_ids.add(max_ex.line_id)
            if any(_box_overlap_ratio(mapped_bbox, ad.bbox) >= 0.45 for ad in rescued):
                continue
            rescued.append(
                OCRLineBlock(
                    line_id=bl.line_id,
                    image_id=image_id,
                    side=side,
                    text=txt_clean,
                    confidence=bl.confidence,
                    bbox=mapped_bbox,
                    words=mapped_words,
                )
            )
    return rescued, replaced_ids


def _finalize_image_ocr_result(
    image_rec: ScanImageRecord,
    best_img: np.ndarray,
    best_rot: int,
    engine_name: str,
    lines: List[OCRLineBlock],
    capabilities: Dict[str, Any],
    retry_variants_used: List[str],
    merged_ortho: bool,
    ocr_duration_ms: float,
) -> ImageOCRResult:
    lines = _sort_lines_visual_order(lines)
    for idx_re, ln in enumerate(lines, start=1):
        ln.line_id = f"{image_rec.image_id}-L{idx_re:03d}"
    raw_text = "\n".join(ln.text for ln in lines)
    word_count = sum(len(ln.text.split()) for ln in lines)
    total_wt = sum(max(1, len(ln.text)) for ln in lines) or 1
    mean_conf = round(sum(ln.confidence * max(1, len(ln.text)) for ln in lines) / total_wt, 2) if lines else 0.0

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
    if merged_ortho:
        warnings.append("Recovered additional vertical/rotated label text via orthogonal/targeted OCR pass.")
    if retry_variants_used:
        warnings.append(f"Applied OpenCV OCR enhancement retry variant(s): {', '.join(retry_variants_used)}.")

    script_summary = analyze_script_coverage(lines, capabilities)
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
        ocr_duration_ms=round(ocr_duration_ms, 1),
        script_summary=script_summary,
        ocr_engine_capabilities=capabilities,
        retry_variants_used=retry_variants_used,
    )


_RESCUE_PARTY_PIN_RE = re.compile(r"(?:pvt\.?\s*ltd|private\s*limited|indialtd|\bindia\s*ltd|\b[1-9]\d{5}\b)", re.I)


def _merge_rescued_lines(
    existing_lines: List[OCRLineBlock],
    new_lines: List[OCRLineBlock],
    replaced_ids: set[str],
) -> List[OCRLineBlock]:
    merged = [ln for ln in existing_lines if ln.line_id not in replaced_ids]
    for nl in new_lines:
        nl_txt = nl.text.strip()
        overlaps = [(_box_iou(nl.bbox, ex.bbox), _box_overlap_ratio(nl.bbox, ex.bbox), ex) for ex in merged]
        nl_has_phone = bool(
            re.search(
                r"\b(?:1[8O]00[\s\-]?[0-9IlOo]{2,4}[\s\-]?[0-9IlOo]{4}|1[8O]00[0-9IlOo]{6,7}|(?:\+?91[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5})\b",
                nl_txt,
            )
        )
        # Only treat two boxes as duplicates when true IoU >= 0.35 or high containment (skip subtoken fractions & split phone tokens)
        dup_cands = [
            (iou, ov, ex)
            for iou, ov, ex in overlaps
            if iou >= 0.35
            or (
                ov >= 0.72
                and not ("/" in nl_txt and "/" not in ex.text)
                and not (nl_has_phone and not re.search(r"1800[\s\-]?\d{3}[\s\-]?\d{4}|\b[6-9]\d{9}\b", ex.text))
            )
        ]
        if dup_cands:
            _, _, max_ex = max(dup_cands, key=lambda t: (t[0], t[1]))
            ex_txt = max_ex.text.strip()
            nl_has_reg = bool(_DEVANAGARI_RE.search(nl_txt) or _TELUGU_RE.search(nl_txt))
            ex_has_reg = bool(_DEVANAGARI_RE.search(ex_txt) or _TELUGU_RE.search(ex_txt))
            better = (
                len(nl_txt) >= len(ex_txt) + 3 and nl.confidence >= max(62.0, max_ex.confidence - 5.0)
            ) or (
                any(c.isdigit() for c in nl_txt) and not any(c.isdigit() for c in ex_txt) and nl.confidence >= 65.0
            ) or (
                "/" in nl_txt and "/" not in ex_txt and bool(re.search(r"\d", nl_txt)) and nl.confidence >= 62.0
            ) or (
                bool(_RESCUE_PARTY_PIN_RE.search(nl_txt)) and not _RESCUE_PARTY_PIN_RE.search(ex_txt) and nl.confidence >= 62.0
            ) or (
                nl_has_reg and not ex_has_reg and nl.confidence >= 30.0
            )
            if not better:
                continue
            merged = [m for m in merged if m.line_id != max_ex.line_id]
        merged.append(nl)
    return merged


_DEFAULT_RUN_OCR_ENGINE = _DEFAULT_RUN_OCR_ENGINE if "_DEFAULT_RUN_OCR_ENGINE" in globals() and _DEFAULT_RUN_OCR_ENGINE is not None else _run_ocr_engine


def get_pipeline_cache_version() -> str:
    return _PIPELINE_CACHE_VERSION


def get_ocr_cache_metrics() -> Dict[str, int]:
    return dict(_CACHE_METRICS)


def _build_ocr_cache_key(image_rec: ScanImageRecord, proc_path: Path, stage_tag: str) -> Optional[str]:
    try:
        if not proc_path.exists():
            return None
        proc_hash = hashlib.sha256(proc_path.read_bytes()).hexdigest()[:24]
        geom = image_rec.geometry
        geom_sig = (
            f"{geom.crop_x},{geom.crop_y},{geom.scale_x:.4f},{geom.scale_y:.4f},{geom.skew_angle_deg}"
            if geom
            else "nogeom"
        )
        scope = ""
        if image_rec.image_id.startswith("SHK-"):
            scope = str(proc_path.resolve().parent.parent) + "|"
        key_raw = scope + (
            f"{_PIPELINE_CACHE_VERSION}|{image_rec.sha256}|{stage_tag}|{image_rec.side.value}|"
            f"{image_rec.quality.original_width_px}x{image_rec.quality.original_height_px}|{geom_sig}|{proc_hash}"
        )
        return hashlib.sha256(key_raw.encode("utf-8")).hexdigest()[:32]
    except Exception:
        return None


def _rehydrate_cached_ocr(
    cached_payload: Dict[str, Any],
    image_rec: ScanImageRecord,
    lookup_elapsed_ms: float,
) -> ImageOCRResult:
    copied = json.loads(json.dumps(cached_payload))
    copied["image_id"] = image_rec.image_id
    copied["side"] = image_rec.side.value
    copied["ocr_duration_ms"] = round(max(0.5, lookup_elapsed_ms), 1)
    for idx_re, ln in enumerate(copied.get("lines") or [], start=1):
        ln["line_id"] = f"{image_rec.image_id}-L{idx_re:03d}"
        ln["image_id"] = image_rec.image_id
        ln["side"] = image_rec.side.value
    return ImageOCRResult.model_validate(copied)


def _load_ocr_cache(cache_key: Optional[str], image_rec: ScanImageRecord, t_start: float) -> Optional[ImageOCRResult]:
    if not cache_key or _run_ocr_engine is not _DEFAULT_RUN_OCR_ENGINE:
        return None
    with _MEM_CACHE_LOCK:
        mem_hit = _MEM_OCR_CACHE.get(cache_key)
    if (
        isinstance(mem_hit, dict)
        and mem_hit.get("cache_version") == _PIPELINE_CACHE_VERSION
        and isinstance(mem_hit.get("result"), dict)
    ):
        _CACHE_METRICS["hits"] += 1
        return _rehydrate_cached_ocr(mem_hit["result"], image_rec, (time.perf_counter() - t_start) * 1000.0)
    cache_file = (settings.STORAGE_ROOT / "ocr_cache" / f"{cache_key}.json").resolve()
    if cache_file.exists():
        try:
            payload = json.loads(cache_file.read_text(encoding="utf-8"))
            if payload.get("cache_version") == _PIPELINE_CACHE_VERSION and isinstance(payload.get("result"), dict):
                with _MEM_CACHE_LOCK:
                    if len(_MEM_OCR_CACHE) > 256:
                        _MEM_OCR_CACHE.clear()
                    _MEM_OCR_CACHE[cache_key] = payload
                _CACHE_METRICS["hits"] += 1
                return _rehydrate_cached_ocr(payload["result"], image_rec, (time.perf_counter() - t_start) * 1000.0)
        except Exception:
            pass
    _CACHE_METRICS["misses"] += 1
    return None


def _save_ocr_cache(cache_key: Optional[str], result: ImageOCRResult) -> None:
    if not cache_key or _run_ocr_engine is not _DEFAULT_RUN_OCR_ENGINE:
        return
    try:
        res_dict = result.model_dump(mode="json")
        envelope = {"cache_version": _PIPELINE_CACHE_VERSION, "result": res_dict}
        with _MEM_CACHE_LOCK:
            if len(_MEM_OCR_CACHE) > 256:
                _MEM_OCR_CACHE.clear()
            _MEM_OCR_CACHE[cache_key] = envelope
        cache_dir = (settings.STORAGE_ROOT / "ocr_cache").resolve()
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{cache_key}.json"
        cache_file.write_text(
            json.dumps(envelope, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass


# Keep a single full-resolution decode for the synchronous A/B request only.
# Context isolation prevents a retry or concurrent inspection seeing stale pixels.
_request_frames = ContextVar("ocr_frames", default=None)


def _read_processed(path):
    frames = _request_frames.get()
    if frames is None:
        return cv2.imread(str(path))
    if path not in frames:
        frames[path] = cv2.imread(str(path))
    return frames[path]


_IMAGE_LOCKS = [threading.Lock() for _ in range(64)]


def extract_ocr_stage_a(image_rec: ScanImageRecord, use_cache: bool = True) -> ImageOCRResult:
    with _IMAGE_LOCKS[hash(image_rec.sha256) % len(_IMAGE_LOCKS)]:
        return _initial_ocr(image_rec, use_cache)


def _initial_ocr(image_rec: ScanImageRecord, use_cache: bool = True) -> ImageOCRResult:
    """
    Stage A — Fast Initial OCR Pass (~4-12s/image cold; ~2ms cached when hash & pipeline match).
    Runs single upright PP-OCRv4 inference with orientation check only when sideways/inverted cues appear.
    """
    if image_rec.quality.retake_required:
        from app.services.quality_gate import failure
        from fastapi import HTTPException
        raise HTTPException(422, detail=failure(image_rec))
    t_start = time.perf_counter()
    img_path = storage_service.resolve_stored_path(image_rec.preprocessed_rel_path)
    cache_key = _build_ocr_cache_key(image_rec, img_path, "stage_a") if use_cache else None
    cached_res = _load_ocr_cache(cache_key, image_rec, t_start) if use_cache else None
    if cached_res is not None:
        return cached_res

    bgr = _read_processed(img_path)
    if bgr is None:
        raise RuntimeError(f"Failed to load preprocessed image at {img_path}")

    if _run_ocr_engine is _DEFAULT_RUN_OCR_ENGINE and _CACHED_CAPABILITIES is None:
        paddle_bridge.warmup()
    capabilities = detect_ocr_engine_capabilities()
    retry_variants_used: List[str] = []
    best_rot = 0
    best_img = bgr

    native = paddle_bridge.predict(img_path) if _run_ocr_engine is _DEFAULT_RUN_OCR_ENGINE else None
    if native:
        engine_name = "PaddleOCR 3.8 (PP-OCRv5 mobile)"
        raw_text, lines, mean_conf, word_count = _structure_rows(native["rows"], image_rec.image_id, image_rec.side)
        capabilities = {**capabilities, "detection_ms": native["detection_ms"], "recognition_ms": native["recognition_ms"]}
        if mean_conf < 88 or word_count < 10 or (image_rec.side != PackageSide.FRONT and not _has_consumer_care_phone(raw_text)):
            _, _, support, _, _ = _run_ocr_engine(bgr, image_rec.image_id, image_rec.side, box_thresh=.33, unclip_ratio=1.75)
            lines = _merge_rescued_lines([ln for ln in lines if ln.confidence >= 50], support, set())
            raw_text = "\n".join(line.text for line in lines)
            word_count = len(raw_text.split())
            engine_name += " + RapidOCR"
    else:
        engine_name, raw_text, lines, mean_conf, word_count = _run_ocr_engine(
            bgr, image_rec.image_id, image_rec.side, box_thresh=.33, unclip_ratio=1.75
        )

    horiz_count_0 = sum(1 for ln in lines if (ln.bbox[2] - ln.bbox[0]) >= (ln.bbox[3] - ln.bbox[1]))
    vert_count_0 = sum(1 for ln in lines if (ln.bbox[3] - ln.bbox[1]) > 1.2 * max(1, ln.bbox[2] - ln.bbox[0]))
    need_orient_probe = (
        word_count < 8
        or mean_conf < 60.0
        or vert_count_0 > max(2, int(horiz_count_0 * 1.25))
        or (
            image_rec.side in (PackageSide.BACK, PackageSide.SIDE)
            and not _has_party_or_pin(raw_text)
            and vert_count_0 >= max(2, int(horiz_count_0 * 0.45))
        )
    )
    rotation_start = time.perf_counter()
    if need_orient_probe:
        bh0, bw0 = bgr.shape[:2]
        probe_scale = min(1.0, 960.0 / float(max(bh0, bw0)))
        probe_0 = (
            cv2.resize(bgr, (int(bw0 * probe_scale), int(bh0 * probe_scale)), interpolation=cv2.INTER_AREA)
            if probe_scale < 0.90
            else bgr
        )
        if probe_scale < 0.90:
            _, p_raw0, p_lines0, p_conf0, p_cnt0 = _run_ocr_engine(probe_0, image_rec.image_id, image_rec.side, use_cls=False)
            best_score = _score_orientation_candidate(p_raw0, p_lines0, p_conf0, p_cnt0)
        else:
            best_score = _score_orientation_candidate(raw_text, lines, mean_conf, word_count)
            p_raw0, p_cnt0 = raw_text, word_count

        cand_winner_deg = 0
        cand_winner_code = None
        # Independent orientation probes share the existing bounded ONNX pool.
        # Score in the original order so the tie-breaking policy is unchanged.
        rotations = [(90, cv2.ROTATE_90_CLOCKWISE), (180, cv2.ROTATE_180),
                     (270, cv2.ROTATE_90_COUNTERCLOCKWISE)]

        def probe(rotation):
            image = cv2.rotate(probe_0, rotation[1])
            return _run_ocr_engine(image, image_rec.image_id, image_rec.side, use_cls=False)

        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as workers:
            readings = list(workers.map(probe, rotations))
        for (rot_deg, rot_code), (_, c_raw, c_lines, c_conf, c_count) in zip(rotations, readings):
            cand_score = _score_orientation_candidate(c_raw, c_lines, c_conf, c_count)
            cand_has_party = (_has_party_or_pin(c_raw) or bool(_RESCUE_PARTY_PIN_RE.search(c_raw))) and not _has_party_or_pin(p_raw0)
            if (
                (cand_score > best_score + 6.0 and c_count >= max(2, int(p_cnt0 * 0.6)))
                or (cand_has_party and c_count >= int(p_cnt0 * 0.75) and c_conf >= 72.0)
            ):
                best_score = cand_score
                cand_winner_deg = rot_deg
                cand_winner_code = rot_code

        if cand_winner_deg != 0 and cand_winner_code is not None:
            best_rot = cand_winner_deg
            best_img = cv2.rotate(bgr, cand_winner_code)
            _, raw_text, lines, mean_conf, word_count = _run_ocr_engine(best_img, image_rec.image_id, image_rec.side)

    elapsed_ms = (time.perf_counter() - t_start) * 1000.0
    capabilities["rotation_ms"] = round((time.perf_counter()-rotation_start)*1000,1)
    capabilities["script_ms"] = native.get("script_ms") if native else None
    res_a = _finalize_image_ocr_result(
        image_rec=image_rec,
        best_img=best_img,
        best_rot=best_rot,
        engine_name=engine_name,
        lines=lines,
        capabilities=capabilities,
        retry_variants_used=retry_variants_used,
        merged_ortho=False,
        ocr_duration_ms=elapsed_ms,
    )
    if native:
        res_a.native_text = "\n".join(str(r[1]) for r in native["rows"])
    if use_cache and (native or not paddle_bridge.available()):
        _save_ocr_cache(cache_key, res_a)
    return res_a


_REFINE_LOCKS = [threading.Lock() for _ in range(64)]


def extract_ocr_stage_b_refine(image_rec: ScanImageRecord, stage_a_res: ImageOCRResult,
                               missing_fields: Optional[set[str]] = None, use_cache: bool = True) -> ImageOCRResult:
    with _REFINE_LOCKS[hash(image_rec.sha256) % len(_REFINE_LOCKS)]:
        return _refine(image_rec, stage_a_res, missing_fields, use_cache)


def _refine(
    image_rec: ScanImageRecord,
    stage_a_res: ImageOCRResult,
    missing_fields: Optional[set[str]] = None,
    use_cache: bool = True,
) -> ImageOCRResult:
    """
    Stage B — Selective Background Refinement.
    Runs ONLY targeted orthogonal / contrast / ROI rescues for fields still missing or <85% after Stage A.
    """
    t_start = time.perf_counter()
    img_path = storage_service.resolve_stored_path(image_rec.preprocessed_rel_path)
    if missing_fields is not None and not missing_fields:
        return stage_a_res
    missing_sig = ",".join(sorted(missing_fields)) if missing_fields else "all"
    stage_b_tag = f"stage_b:{stage_a_res.ocr_engine}:{stage_a_res.applied_rotation_deg}:{len(stage_a_res.lines)}:{missing_sig}"
    cache_key = _build_ocr_cache_key(image_rec, img_path, stage_b_tag) if use_cache else None
    cached_res = _load_ocr_cache(cache_key, image_rec, t_start) if use_cache else None
    if cached_res is not None:
        return cached_res

    bgr = _read_processed(img_path)
    if bgr is None:
        return stage_a_res

    best_rot = stage_a_res.applied_rotation_deg
    if best_rot == 90:
        best_img = cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)
    elif best_rot == 180:
        best_img = cv2.rotate(bgr, cv2.ROTATE_180)
    elif best_rot == 270:
        best_img = cv2.rotate(bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
    else:
        best_img = bgr

    resolved = stage_a_res
    if image_rec.side in (PackageSide.BACK, PackageSide.SIDE):
        # A tiny contact row is cheaper and more precise than another full band pass.
        from app.services.declaration_service import _retry_contact_number
        resolved = _retry_contact_number(stage_a_res, image_rec)
    lines = list(resolved.lines)
    raw_text = "\n".join(line.text for line in lines)
    word_count = stage_a_res.word_count
    mean_conf = stage_a_res.mean_confidence
    retry_variants_used = list(stage_a_res.retry_variants_used)
    if resolved is not stage_a_res:
        retry_variants_used.append("contact_row")
    merged_ortho = False

    # 1. Very low yield / glared / translucent bottle -> run compact contrast variants (max 2)
    if word_count < 8 or (mean_conf < 65.0 and word_count < 25):
        for var_name, var_bgr in build_ocr_retry_variants(best_img)[:2]:
            _, v_raw, v_lines, v_conf, v_cnt = _run_ocr_engine(
                var_bgr, image_rec.image_id, image_rec.side, box_thresh=0.28, unclip_ratio=1.85
            )
            if (v_cnt > word_count + 2 or len(v_raw) > len(raw_text) + 12) and v_conf >= max(50.0, mean_conf - 6.0):
                lines = _merge_rescued_lines(lines, v_lines, set())
                raw_text = "\n".join(ln.text for ln in lines)
                word_count = sum(len(ln.text.split()) for ln in lines)
                retry_variants_used.append(var_name)
                if word_count >= 14 and v_conf >= 75.0:
                    break

    # 2. Front corner/badge price & net-qty rescue when missing on FRONT
    if image_rec.side == PackageSide.FRONT and (missing_fields is None or ("mrp" in missing_fields or "net_quantity" in missing_fields)):
        bh, bw = best_img.shape[:2]
        if bh >= 240 and bw >= 240:
            # Top 34% green-channel pass recovers colored promo price badges (e.g. red ₹10 on yellow)
            top_strip = best_img[: int(bh * 0.36), :]
            g_strip = cv2.cvtColor(cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(top_strip[:, :, 1]), cv2.COLOR_GRAY2BGR)
            _, _, t_lines, _, _ = _run_ocr_engine(g_strip, image_rec.image_id, image_rec.side, box_thresh=0.28, unclip_ratio=1.90, use_cls=False)
            if t_lines:
                lines = _merge_rescued_lines(lines, t_lines, set())
                retry_variants_used.append("front_badge_green_clahe")

        front_src = best_img
        if image_rec.cropped_rel_path:
            try:
                cp = storage_service.resolve_stored_path(image_rec.cropped_rel_path)
                cb = cv2.imread(str(cp)) if cp.exists() else None
                if cb is not None and cb.shape[:2] == bgr.shape[:2]:
                    front_src = (
                        cv2.rotate(cb, cv2.ROTATE_90_CLOCKWISE)
                        if best_rot == 90
                        else (cv2.rotate(cb, cv2.ROTATE_180) if best_rot == 180 else (cv2.rotate(cb, cv2.ROTATE_90_COUNTERCLOCKWISE) if best_rot == 270 else cb))
                    )
            except Exception:
                front_src = best_img
        fh_lines, fh_replaced = _rescue_dark_front_headline(front_src, lines, image_rec.image_id, image_rec.side)
        if fh_lines:
            lines = _merge_rescued_lines(lines, fh_lines, fh_replaced)
            raw_text = "\n".join(ln.text for ln in lines)
            retry_variants_used.append("front_dark_headline_rescue")

    # 3. Selective orthogonal (90° only unless vertical-heavy) & ROI/band rescue ONLY on BACK/SIDE when fields missing
    if image_rec.side in (PackageSide.BACK, PackageSide.SIDE):
        vertical_boxes = sum(1 for ln in lines if (ln.bbox[3] - ln.bbox[1]) > 1.3 * max(1, ln.bbox[2] - ln.bbox[0]))
        need_ortho = (vertical_boxes >= 2 and best_rot == 0) or (
            best_rot == 0 and word_count < 16 and (not _has_statutory_values(raw_text) or not _has_party_or_pin(raw_text))
        )
        if need_ortho:
            rot_img = cv2.rotate(best_img, cv2.ROTATE_90_CLOCKWISE)
            rh, rw = rot_img.shape[:2]
            _, _, r_lines, _, _ = _run_ocr_engine(rot_img, image_rec.image_id, image_rec.side, box_thresh=0.32, unclip_ratio=1.80)
            added: List[OCRLineBlock] = []
            for rl in r_lines:
                if len(rl.text.strip()) < 2:
                    continue
                mapped_bbox = _rotate_bbox_back_to_zero(rl.bbox, rw, rh, 90)
                mapped_words = [
                    OCRWordBox(text=w.text, confidence=w.confidence, bbox=_rotate_bbox_back_to_zero(w.bbox, rw, rh, 90))
                    for w in rl.words
                ]
                added.append(
                    OCRLineBlock(
                        line_id=rl.line_id,
                        image_id=image_rec.image_id,
                        side=image_rec.side,
                        text=rl.text,
                        confidence=rl.confidence,
                        bbox=mapped_bbox,
                        words=mapped_words,
                    )
                )
            if added:
                lines = _merge_rescued_lines(lines, added, set())
                raw_text = "\n".join(ln.text for ln in lines)
                merged_ortho = True

        # Load unenhanced cropped image once for rare fallback passes on shiny/curved pouches
        unenhanced_bgr: Optional[np.ndarray] = None
        if image_rec.cropped_rel_path:
            try:
                crop_path = storage_service.resolve_stored_path(image_rec.cropped_rel_path)
                crop_bgr_raw = cv2.imread(str(crop_path)) if crop_path.exists() else None
                if crop_bgr_raw is not None:
                    if crop_bgr_raw.shape[:2] != bgr.shape[:2]:
                        crop_bgr_raw = cv2.resize(crop_bgr_raw, (bgr.shape[1], bgr.shape[0]), interpolation=cv2.INTER_AREA)
                    if best_rot == 90:
                        crop_bgr_raw = cv2.rotate(crop_bgr_raw, cv2.ROTATE_90_CLOCKWISE)
                    elif best_rot == 180:
                        crop_bgr_raw = cv2.rotate(crop_bgr_raw, cv2.ROTATE_180)
                    elif best_rot == 270:
                        crop_bgr_raw = cv2.rotate(crop_bgr_raw, cv2.ROTATE_90_COUNTERCLOCKWISE)
                    unenhanced_bgr = crop_bgr_raw
            except Exception:
                unenhanced_bgr = None

        # Statutory panel crops when stamped values exist alongside anchors
        panel_lines, panel_replaced = _rescue_statutory_panel_crops(
            best_img, lines, image_rec.image_id, image_rec.side, unenhanced_bgr=unenhanced_bgr
        )
        if panel_lines:
            lines = _merge_rescued_lines(lines, panel_lines, panel_replaced)
            raw_text = "\n".join(ln.text for ln in lines)

        if resolved is stage_a_res and _has_consumer_care_cue(raw_text) and not _has_consumer_care_phone(raw_text):
            cc_src = unenhanced_bgr if unenhanced_bgr is not None and unenhanced_bgr.shape[:2] == best_img.shape[:2] else best_img
            cc_lines, cc_rep = _rescue_consumer_care_panel(cc_src, lines, image_rec.image_id, image_rec.side)
            if cc_lines:
                lines = _merge_rescued_lines(lines, cc_lines, cc_rep)
                raw_text = "\n".join(ln.text for ln in lines)
                retry_variants_used.append("consumer_care_polarity_rescue")

        # Targeted top/bottom band rescue ONLY if party/PIN, consumer care/phone, or statutory values are still incomplete
        if (
            (not _has_party_or_pin(raw_text))
            or (not _has_consumer_care_cue(raw_text))
            or (not _has_consumer_care_phone(raw_text))
            or (not _has_statutory_values(raw_text))
        ):
            band_lines, band_replaced = _rescue_small_print_bands(best_img, lines, image_rec.image_id, image_rec.side)
            if band_lines:
                lines = _merge_rescued_lines(lines, band_lines, band_replaced)
                raw_text = "\n".join(ln.text for ln in lines)
                merged_ortho = True

        # Un-CLAHE'd cropped pass on BACK ONLY when party entity is still missing (recovers white-on-color badges like Dabur)
        already_has_mfg_entity = bool(
            re.search(
                r"(?:mfg|mfd|manufactured|mkt).{0,18}(?:pvt\.?\s*ltd|private\s*limited|holdings|india\s*ltd|products|foods)",
                raw_text,
                re.I,
            )
        )
        if (
            image_rec.side == PackageSide.BACK
            and not _has_party_or_pin(raw_text)
            and not already_has_mfg_entity
            and image_rec.cropped_rel_path
        ):
            try:
                # Reuse the full-resolution, orientation-aligned crop loaded for contact rescue.
                crop_bgr = unenhanced_bgr
                if crop_bgr is not None:
                    _, _, c_lines, _, _ = _run_ocr_engine(
                        crop_bgr, image_rec.image_id, image_rec.side, box_thresh=0.32, unclip_ratio=1.75, use_cls=False
                    )
                    if c_lines:
                        lines = _merge_rescued_lines(lines, c_lines, set())
                        raw_text = "\n".join(ln.text for ln in lines)
                        retry_variants_used.append("unenhanced_crop_party_rescue")
            except Exception:
                pass

    stage_b_ms = (time.perf_counter() - t_start) * 1000.0
    total_ms = float(stage_a_res.ocr_duration_ms or 0.0) + stage_b_ms
    res_b = _finalize_image_ocr_result(
        image_rec=image_rec,
        best_img=best_img,
        best_rot=best_rot,
        engine_name=stage_a_res.ocr_engine,
        lines=lines,
        capabilities=stage_a_res.ocr_engine_capabilities,
        retry_variants_used=list(dict.fromkeys(retry_variants_used)),
        merged_ortho=merged_ortho,
        ocr_duration_ms=total_ms,
    )
    res_b.ocr_engine_capabilities["refinement_ms"] = round(stage_b_ms,1)
    res_b.native_text = stage_a_res.native_text
    if settings.R1_GEMINI_ENABLED and not image_rec.image_id.startswith(("R1-", "PROBE-", "SHK-")):
        review_start = time.perf_counter()
        res_b.warnings.extend(visual_review.review(best_img, res_b.lines))
        res_b.ocr_engine_capabilities["gemini_review_ms"] = round((time.perf_counter()-review_start)*1000,1)
    if use_cache and not settings.R1_GEMINI_ENABLED:
        _save_ocr_cache(cache_key, res_b)
    return res_b


def extract_ocr_multilingual(
    image_rec: ScanImageRecord,
    languages: Tuple[str, ...] = ("hi", "te"),
    use_cache: bool = True,
) -> ImageOCRResult:
    """Run local multilingual OCR combining RapidOCR (Latin/digits) with EasyOCR Hindi Devanagari & Telugu."""
    if image_rec.quality.retake_required:
        from app.services.quality_gate import failure
        from fastapi import HTTPException
        raise HTTPException(422, detail=failure(image_rec))
    t_start = time.perf_counter()
    img_path = storage_service.resolve_stored_path(image_rec.preprocessed_rel_path)
    ml_tag = f"ml:{','.join(languages)}"
    cache_key = _build_ocr_cache_key(image_rec, img_path, ml_tag) if use_cache else None
    cached_res = _load_ocr_cache(cache_key, image_rec, t_start) if use_cache else None
    if cached_res is not None:
        return cached_res

    base = extract_ocr_stage_a(image_rec, use_cache=use_cache)
    bgr = cv2.imread(str(img_path))
    if bgr is None:
        return base

    best_rot = base.applied_rotation_deg
    if best_rot == 90:
        best_img = cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)
    elif best_rot == 180:
        best_img = cv2.rotate(bgr, cv2.ROTATE_180)
    elif best_rot == 270:
        best_img = cv2.rotate(bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
    else:
        best_img = bgr

    lines = list(base.lines)
    variants = list(base.retry_variants_used)
    caps = detect_ocr_engine_capabilities()
    if not best_rot and paddle_bridge.available() and not (base.script_summary and base.script_summary.non_latin_detected):
        native = paddle_bridge.predict(img_path, languages)
        if native:
            _, regional, _, _ = _structure_rows(native["rows"], image_rec.image_id, image_rec.side)
            lines = _merge_rescued_lines(lines, [ln for ln in regional if _DEVANAGARI_RE.search(ln.text) or _TELUGU_RE.search(ln.text)], set())
            variants.append("paddle_regional")
    if caps.get("easyocr_installed"):
        reader_pairs: List[Tuple[str, ...]] = []
        if "hi" in languages:
            reader_pairs.append(("hi", "en"))
        if "te" in languages:
            reader_pairs.append(("te", "en"))
        for pair in reader_pairs:
            _, ml_lines, _, _ = _run_easyocr_multilingual(best_img, pair, image_rec.image_id, image_rec.side)
            if ml_lines:
                lines = _merge_rescued_lines(lines, ml_lines, set())
                variants.append(f"easyocr_{'_'.join(pair)}")

    elapsed_ms = float(base.ocr_duration_ms or 0.0) + (time.perf_counter() - t_start) * 1000.0
    res_ml = _finalize_image_ocr_result(
        image_rec=image_rec,
        best_img=best_img,
        best_rot=best_rot,
        engine_name=f"{base.ocr_engine} + EasyOCR ({','.join(languages)}+en)",
        lines=lines,
        capabilities=caps,
        retry_variants_used=list(dict.fromkeys(variants)),
        merged_ortho=False,
        ocr_duration_ms=elapsed_ms,
    )
    # Preserve a full Latin price anchor when a regional recognizer loses the digits.
    for source in base.lines:
        if re.search(r"\bMRP\s*[:.-]?\s*\d+\.\d{2}\b", source.text, re.I) and not any(
                re.search(r"\d+\.\d{2}", line.text) for line in res_ml.lines):
            res_ml.lines.append(source.model_copy(update={"line_id":f"{image_rec.image_id}-L{len(res_ml.lines)+1:03d}"}))
            res_ml.raw_full_text += "\n" + source.text
            res_ml.word_count += len(source.text.split())
    if use_cache:
        _save_ocr_cache(cache_key, res_ml)
    return res_ml


def extract_ocr_for_image(image_rec: ScanImageRecord, use_cache: bool = True) -> ImageOCRResult:
    """Run full local Stage A + Stage B OCR for a single preprocessed image."""
    token = _request_frames.set({})
    try:
        stage_a = extract_ocr_stage_a(image_rec, use_cache=use_cache)
        return extract_ocr_stage_b_refine(image_rec, stage_a, use_cache=use_cache)
    finally:
        _request_frames.reset(token)


_DEFAULT_EXTRACT_OCR = extract_ocr_for_image
