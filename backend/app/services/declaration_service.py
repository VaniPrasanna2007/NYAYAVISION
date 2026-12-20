from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional, Tuple

from rapidfuzz import fuzz

from app.core.config import settings
from app.schemas.inspection import ReadabilityStatus, ScanImageRecord
from app.schemas.ocr import (
    DeclarationOccurrence,
    ExtractedDeclaration,
    FieldExtractionStatus,
    ImageOCRResult,
    OCRLineBlock,
    R1DeclarationStatus,
)

FIELD_CATALOG: List[Tuple[str, str]] = [
    ("product_name", "Product / Generic Name"),
    ("manufacturer_name", "Manufacturer Name"),
    ("manufacturer_address", "Manufacturer Address"),
    ("marketed_by", "Marketed By"),
    ("packer_details", "Packer Details"),
    ("importer_details", "Importer Details"),
    ("net_quantity", "Net Quantity"),
    ("mrp", "Maximum Retail Price (MRP)"),
    ("unit_sale_price", "Unit Sale Price"),
    ("mfg_pack_date", "Month & Year of Manufacture / Packing"),
    ("best_before_expiry", "Best Before / Use By / Expiry"),
    ("batch_lot_number", "Batch / Lot Number"),
    ("import_details", "Import Details"),
    ("consumer_care", "Consumer Care Details"),
    ("country_of_origin", "Country of Origin"),
    ("other_declarations", "Other Mandatory / Statutory Declarations"),
]

_WORD_NUMBER_MAP: Dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fifteen": 15, "eighteen": 18, "twenty": 20, "twenty-four": 24, "twenty four": 24, "thirty-six": 36,
}

_CAMERA_WATERMARK_RE = re.compile(
    r"^\s*\d{4}[.\-/]\d{2}[.\-/]\d{2}(?:[.\sT]+\d{2}[:.]\d{2}(?:[:.]\d{2})?)?\s*$"
)

STOP_ANCHOR_RE = re.compile(
    r"(?:best\s*before|use\s*by|\bexp(?:iry)?\b|country\s*of\s*origin|\bmade\s*in\b|\bmadein\b|"
    r"\b(?:mrp|max\.?\s*retail|net\s*(?:wt|weight|qty|quantity|vol|volume)|"
    r"mfd|pkd|mfg\.?\s*(?:lic|date|on|by)|manufactured\s*by|packed\s*by|imported\s*by|marketed\s*by|mkt\.?\s*by|"
    r"consumer\s*care|customer\s*care|unit\s*sale\s*price|toilet\s*soap|proprietary\s*food|"
    r"pwm\s*reg|lic\.?\s*no|batch|lot|[ij]?ssai|ingredients?|ngredients|nutrition(?:al)?|visit\s*us\s*at|"
    r"for\s*(?:any\s*)?(?:questions|comments|complaints|feedback)|customercare|"
    r"trademark|under\s*licence|under\s*license|prohibited|"
    r"research\s*by|kantar|valid\s*in\s*states|claim\s*details|compared\s*to\s*previous|as\s*flavouring|keep\s*city\s*clean)\b|"
    r"toiletsoap|foranyquestions|claimdetails|visithttps)",
    re.I,
)

NON_PRODUCT_HEADER_RE = re.compile(
    r"(nutrition(?:al)?\s*info(?:rmation)?|nutrition\s*facts|ingredients|"
    r"allergen|serving\s*size|servings\s*per\s*pack|energy\s*\(?kcal|"
    r"macronutrients|storage\s*instructions|directions?\s*for\s*use|"
    r"family\s*pack|super\s*saver|save\s*pack|ziplock|\bpack\b|new\b|since\s*\d+|"
    r"extra\b|dispose|litter|crush\s*the|recyclable|toll\s*free|"
    r"for\s*(?:any\s*)?questions|foranyquestions|commentsorcomplaints|complaints?|"
    r"customer\s*care|customercare|consumer\s*care|consumercare|pleasecall|writetous|cavities|"
    r"fragrance|keep[s]?\s*your|transfer\s*contents|store\s*in\s*a|"
    r"crafted\s*with\s*care|how\s*to\s*prepare|enjoy\s*the|only\s*soap|"
    r"paraben|triclosan|fluoride|clinically\s*proven|make\s*it\s*yourself|"
    r"regd\.?\s*off|pwm\s*reg|lic\.?\s*no|\bclinically\b|\bproven\b|\bformula\b|\boral\s*care\b|\boralcare\b)",
    re.I,
)

COMMODITY_DESCRIPTOR_RE = re.compile(
    r"\b(proprietary\s*food\s*[:\-]?|"
    r"packaged\s*drinking\s*water|mineral\s*water|"
    r"gluco\s*biscuits|marie\s*biscuits|biscuits|rusks|cookies|"
    r"potato\s*chips|namkeen|aloo\s*bhujia|bhujia\s*sev|"
    r"instant\s*noodles|noodles|pasta|"
    r"ayurvedic\s*medicine|toothpaste|tooth\s*paste|"
    r"toilet\s*soap|bath\s*soap|sandal\s*soap|"
    r"breakfast\s*cereal|multigrain\s*cereal|rolled\s*oats|popcorn\s*kernels)\b",
    re.I,
)

PIN_CODE_RE = re.compile(r"(?<!\d)([1-9]\d{2}\s?\d{3})(?!\d)")

MONTH_MAP = {
    "jan": "01", "january": "01",
    "feb": "02", "february": "02",
    "mar": "03", "march": "03",
    "apr": "04", "april": "04",
    "may": "05",
    "jun": "06", "june": "06",
    "jul": "07", "july": "07",
    "aug": "08", "august": "08",
    "sep": "09", "sept": "09", "september": "09",
    "oct": "10", "october": "10",
    "nov": "11", "november": "11",
    "dec": "12", "december": "12",
}


def _union_bbox(lines: List[OCRLineBlock]) -> List[int]:
    return [
        min(l.bbox[0] for l in lines),
        min(l.bbox[1] for l in lines),
        max(l.bbox[2] for l in lines),
        max(l.bbox[3] for l in lines),
    ]


def _union_original_bbox(lines: List[OCRLineBlock]) -> Optional[List[int]]:
    orig_boxes = [l.original_bbox for l in lines if l.original_bbox]
    if not orig_boxes:
        return None
    return [
        min(b[0] for b in orig_boxes),
        min(b[1] for b in orig_boxes),
        max(b[2] for b in orig_boxes),
        max(b[3] for b in orig_boxes),
    ]


def _avg_conf(lines: List[OCRLineBlock]) -> float:
    if not lines:
        return 0.0
    weights = [max(1, len(l.text.strip())) for l in lines]
    total_w = sum(weights) or len(lines)
    return round(sum(l.confidence * w for l, w in zip(lines, weights)) / total_w, 2)


def _split_company_and_address(val: str) -> Tuple[str, str]:
    """Separate legal entity name cleanly from street/floor/PIN address."""
    cleaned = re.sub(r"\s+", " ", val).strip(" ,;:-")
    if not cleaned:
        return "", ""
    # Prefer stopping right after legal corporate suffix even when punctuation/city follows without spaces (e.g. PVT.LTD.MUMBAL)
    m_corp = re.search(
        r"^(.{3,90}?(?:PVT\.?\s*LTD\.?|PRIVATE\s+LIMITED|LIMITED|LTD\.?|LLP|CORPORATION|UNDERTAKING))(?:\s*[,;.\-]\s*|\s+)(.+)$",
        cleaned,
        re.I,
    )
    if m_corp:
        comp = m_corp.group(1).strip(" ,;:-")
        addr_rest = m_corp.group(2).strip(" ,;.:-")
        comp = re.sub(r"^[A-Z]{1,3}\)\s*", "", comp).strip()
        if len(re.sub(r"[^A-Za-z0-9]", "", addr_rest)) >= 5:
            return comp, addr_rest
        return comp, cleaned
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    first = re.sub(r"^[A-Z]{1,3}\)\s*", "", parts[0]).strip() if parts else cleaned
    return first, cleaned


def _looks_like_ocr_garble(text: str) -> bool:
    """Reject random consonant/symbol OCR noise strings before accepting them as names."""
    alpha_only = re.sub(r"[^A-Za-z]", "", text or "")
    if len(alpha_only) <= 2 and text.strip().upper() in {"OL", "0L", "OI", "TM", "CO", "NA"}:
        return True
    if len(alpha_only) >= 10:
        vowels = sum(1 for c in alpha_only.lower() if c in "aeiou")
        ratio = vowels / float(len(alpha_only))
        if ratio < 0.16 or ratio > 0.78:
            return True
    return False


def _space_legal_tokens(text: str) -> str:
    """Restore missing spaces around standard statutory/legal suffixes without altering brand words."""
    # Protect emails and URLs from word-spacing heuristics
    protected: List[str] = []

    def _stash(m: re.Match) -> str:
        protected.append(m.group(0))
        return f"__PROT{len(protected) - 1}__"

    s = re.sub(r"(?:https?://\S+|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})", _stash, text)
    for pat, repl in [
        (r"(?i)\bBESTBEFORE(\d+)", r"BEST BEFORE \1"),
        (r"(?i)(\d+)(MONTHS?|DAYS?|YEARS?)", r"\1 \2"),
        (r"(?i)\bFROMMANUFACTURE\b", "FROM MANUFACTURE"),
        (r"(?i)\bFROMPACKING\b", "FROM PACKING"),
        (r"(?i)\bAPRODUCTOFINDIA\b", "A PRODUCT OF INDIA"),
        (r"(?i)\bPRODUCTOFINDIA\b", "PRODUCT OF INDIA"),
        (r"(?i)\bstoreinacoolanddryplace\b", "STORE IN A COOL AND DRY PLACE"),
        (r"(?i)\bORCALLUSAT\b", "OR CALL US AT "),
        (r"(?i)\bORMAILUSAT\b", "OR MAIL US AT "),
        (r"(?i)\bCALLUSAT\b", "CALL US AT "),
        (r"(?i)\bMAILUSAT\b", "MAIL US AT "),
        (r"(?i)\bCONSUMERCARECELL\b", "CONSUMER CARE CELL"),
        (r"(?i)\bMFGMKT\b", "MFG MKT"),
        (r"(?i)\bFOOOS\b", "FOODS"),
        (r"(?i)\bFOOS\b", "FOODS"),
        (r"(?i)\bLIVITED\b", "LIMITED"),
        (r"(?i)\bPRIMATE\b(?=\s+LIMITED\b)", "PRIVATE"),
        (r"(?i)(?:-\s*|,\s*|\bHYDERABAD[\s\-]*)([S$])(\d{5})\b", r"- 5\2"),
        (r"(?i)(PVT\.?\s*LTD\.?|PRIVATE\s+LIMITED|INDIALTD)(?=[A-Za-z])", r"\1 "),
        (r"(?i)([A-Z]{3,}LTD\.?)(?=[A-Za-z])", r"\1 "),
        (r"(?<=[A-Za-z0-9])(?=(?:PVT\.?|PRIVATE|LIMITED|LTD\.?|LLP|HOLDINGS|FOODS|PRODUCTS|CONSUMER|INDIA|GURUGRAM|HYDERABAD|HARYANA|TELANGANA))", " "),
        (r"(?i)\b(PEPSICO|DESINUTRI|HOLDINGS|PRIVATE|FOODS)(?=[A-Z0-9])", r"\1 "),
    ]:
        s = re.sub(pat, repl, s)
    for idx_p, val_p in enumerate(protected):
        s = s.replace(f"__PROT{idx_p}__", val_p)
    return re.sub(r"\s+", " ", s).strip()


_ENTITY_FALLBACK_RE = re.compile(
    r"(?:PVT\.?\s*LTD\.?|PRIVATE\s+LIMITED|LIMITED\b|\bLTD\.?\b|INDIALTD|INDIA\s+LTD\.?|PRODUCTSPVT\.?LTD|DETERGENTS\s*LTD|FOODS\s+INTERNATIONAL|HOLDINGS|PEPSICO)",
    re.I,
)


def _clean_after_colon(text: str, anchor_patterns: List[str]) -> str:
    cleaned = text
    for pat in anchor_patterns:
        cleaned = re.sub(pat, "", cleaned, flags=re.I)
    cleaned = re.sub(r"^[\s:\-\–\—\|.]+", "", cleaned).strip()
    return cleaned


def _collect_multiline_after_anchor(
    lines: List[OCRLineBlock],
    start_idx: int,
    max_extra_lines: int = 2,
    stop_on_pin: bool = True,
    canvas_width: int = 1200,
) -> Tuple[List[OCRLineBlock], str]:
    anchor = lines[start_idx]
    ax1, ay1, ax2, ay2 = anchor.bbox
    col_x1 = ax1
    # Narrow column gate: lines starting >26% canvas width right of left column margin belong to a separate column
    col_x2 = ax1 + max(220, int(canvas_width * 0.28))
    collected = [anchor]
    last_y2 = ay2
    line_h = max(14, ay2 - ay1)

    extra_added = 0
    for idx in range(start_idx + 1, min(len(lines), start_idx + max_extra_lines + 10)):
        cand = lines[idx]
        nxt = cand.text.strip()
        if not nxt:
            continue
        nx1, ny1, nx2, ny2 = cand.bbox
        # Skip unrelated parallel columns BEFORE checking STOP_ANCHOR_RE so right-side panels never break left-column blocks
        is_far_other_col = nx1 > col_x2 or nx2 < col_x1 - 35
        if is_far_other_col:
            continue
        if ny1 - last_y2 > max(70, int(line_h * 3.2)):
            break
        if STOP_ANCHOR_RE.search(nxt) and extra_added >= 0:
            if not (re.search(r"complaints|feedback|queries", anchor.text, re.I) and re.search(r"customer\s*care|consumer\s*care|email|mob", nxt, re.I)):
                break
        collected.append(cand)
        extra_added += 1
        col_x1 = min(col_x1, nx1)
        last_y2 = max(last_y2, ny2)
        if stop_on_pin and PIN_CODE_RE.search(nxt):
            break
        if extra_added >= max_extra_lines:
            break
    return collected, " ".join(l.text.strip() for l in collected)


_REGIONAL_DIGIT_TRANS = str.maketrans("०१२३४५६७८९౦౧౨౩౪౫౬౭౮౯", "01234567890123456789")


def _normalize_regional_digits(text: str) -> str:
    return (text or "").translate(_REGIONAL_DIGIT_TRANS)


def _normalize_mrp(raw: str, allow_ocr_r5: bool = False) -> Optional[Tuple[str, bool]]:
    # Currency glyphs on bilingual price rows can become an isolated native digit.
    # Require an adjacent complete decimal amount and colon before that glyph.
    raw = re.sub(r"(:\s*)[\u0966-\u096f\u0c66-\u0c6f]\s+(?=[0-9]+\.[0-9]{2}\b)", r"\1", raw)
    raw = _normalize_regional_digits(raw)
    # Note: PP-OCRv4 often renders ₹ as R, Re, Ra, Rs, and dot-matrix Rs as R5
    m = re.search(
        r"(?:m\.?\s*r\.?\s*p\.?|max\.?\s*retail\s*price|retail\s*sale\s*price|अध[िी]?कत[मं]\s*खुदरा\s*मूल्य|खुदरा\s*मूल्य|గరిష్ట\s*చిల్లర\s*ధర|చిల్లర\s*ధర)\s*(?:\([^\)]{1,35}\))?\s*[:.\-\s\u0903]*"
        r"(?:rs\.?|r5\.?|inr|₹|रु\.?|రూ\.?|र\s*|[=#]|re\.?|ra\.?|r\.?)?\s*([0-9]+(?:\.[0-9]{1,2})?)",
        raw,
        re.I,
    )
    if not m:
        rs_pat = r"(?:₹|रु\.?|రూ\.?|rs\.?|r5\.?|re\.?|ra\.?|inr)" if allow_ocr_r5 else r"(?:₹|रु\.?|రూ\.?|rs\.?|inr)"
        m = re.search(rs_pat + r"\s*([0-9]+(?:\.[0-9]{1,2})?)\s*(?:/\s*-)?", raw, re.I)
    if not m:
        m = re.search(r"\bR[ae]?\s*([0-9]{2,5}(?:\.[0-9]{1,2})?)\s*/\s*-", raw)
    if not m and not re.search(r"/\s*(?:g|kg|ml|l|pc|unit|per)\b", raw, re.I):
        m = re.search(r"(?:^|[\s@:])([1-9]\d{0,4}(?:\.[0-9]{1,2})?)\s*/\s*-(?:\s|$|[,.])", raw)
    if not m:
        return None
    val_f = float(m.group(1))
    if val_f <= 0 or val_f > 500000:
        return None
    val = f"{val_f:.2f}"
    has_tax_clause = bool(re.search(r"incl(?:usive)?[.,\s]*of[.,\s]*all[.,\s]*tax", raw, re.I))
    return f"INR {val}", has_tax_clause


def _normalize_net_qty(raw: str) -> Optional[str]:
    cleaned = _normalize_regional_digits(raw)
    cleaned = re.sub(r"(?i)(net\s*(?:wt|weight|qty|quantity|vol|volume)|weight)\s*([0-9])", r"\1 \2", cleaned)
    # Normalize regional Devanagari/Telugu unit tokens (including OCR variants) to standard SI units
    for pat_u, rep_u in [
        (r"किलो(?:ग्राम)?|कि\.?\s*ग्रा\.?|కిలో(?:గ్రాములు)?|కి\.?\s*గ్రా\.?", " kg "),
        (r"ग्राम|गराम|ग्रा\.?|గ్రాములు|గ్రా\.?|గొర|గరా", " g "),
        (r"मिली(?:लीटर)?|मि\.?\s*ली\.?|మిల్లీలీటర్లు|మి\.?\s*లీ\.?", " ml "),
        (r"लीटर|ली\.?|లీటర్లు|లీ\.?", " l "),
    ]:
        cleaned = re.sub(pat_u, rep_u, cleaned)
    m = re.search(
        r"(?:^|[^a-zA-Z])([0-9]+(?:\.[0-9]+)?)\s*(kg|g|gm|gms|grms|grams?|mg|ml|l|ltr|litres?|liters?|cm|m|pcs|nos|units?|pairs?|sets?)\b",
        cleaned,
        re.I,
    )
    if not m:
        return None
    num = m.group(1)
    unit = m.group(2).lower()
    unit_map = {
        "gm": "g", "gms": "g", "grms": "g", "gram": "g", "grams": "g",
        "ltr": "l", "litre": "l", "litres": "l", "liter": "l", "liters": "l",
        "pcs": "units", "nos": "units", "unit": "units",
        "pair": "pairs", "set": "sets",
    }
    norm_unit = unit_map.get(unit, unit)
    val_nq = float(num)
    if val_nq <= 0:
        return None
    return f"{val_nq:g} {norm_unit}"


def _normalize_date_value(raw: str) -> Optional[Tuple[str, Optional[str], bool]]:
    """
    Parse both MM/YYYY / Month-YYYY and DD/MM/YY / DD:MM-YY dot-matrix dates.
    Returns (normalized_display, iso_yyyy_mm_dd_or_mm, stamped_punct_uncertain).
    """
    if _CAMERA_WATERMARK_RE.match(raw):
        return None
    m_dmy = re.search(r"\b(0?[1-9]|[12]\d|3[01])\s*([/:\-.])\s*(0?[1-9]|1[0-2])\s*([/:\-.])\s*((?:20)?\d{2})\b", raw)
    if m_dmy:
        d, sep1, mon, sep2, yr = m_dmy.groups()
        yr_num = int(yr) + 2000 if len(yr) == 2 else int(yr)
        if 2000 <= yr_num <= 2099:
            iso_full = f"{yr_num:04d}-{int(mon):02d}-{int(d):02d}"
            uncertain = sep1 != "/" or sep2 != "/"
            return f"{int(d):02d}/{int(mon):02d}/{yr_num:04d}", iso_full, uncertain
    m_my = re.search(r"\b(0?[1-9]|1[0-2])\s*[/\-]\s*(20\d{2})\b", raw)
    if m_my:
        iso_ym = f"{int(m_my.group(2)):04d}-{int(m_my.group(1)):02d}"
        return iso_ym, iso_ym, False
    m_my_slash1 = re.search(r"\b(0[1-9]|1[0-2])1(20[2-4]\d)(?=$|\D)", raw)
    if m_my_slash1:
        iso_ym = f"{int(m_my_slash1.group(2)):04d}-{int(m_my_slash1.group(1)):02d}"
        return iso_ym, iso_ym, True
    m_ym = re.search(r"\b(20\d{2})\s*[/\-]\s*(0?[1-9]|1[0-2])\b", raw)
    if m_ym:
        iso_ym = f"{int(m_ym.group(1)):04d}-{int(m_ym.group(2)):02d}"
        return iso_ym, iso_ym, False
    m_txt = re.search(
        r"\b(jan(?:uary)?|feb(?:[\.\s]*r?uary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
        r"aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*[\-,/\s']*(20\d{2})\b",
        raw,
        re.I,
    )
    if m_txt:
        tok = re.sub(r"[^a-z]", "", m_txt.group(1).lower())
        mon = MONTH_MAP.get(tok) or MONTH_MAP.get(tok[:3])
        if mon:
            iso_ym = f"{m_txt.group(2)}-{mon}"
            return iso_ym, iso_ym, False
    return None


def _normalize_month_year(raw: str) -> Optional[str]:
    parsed = _normalize_date_value(raw)
    return parsed[0] if parsed else None


def _add_months_to_iso(iso_date: str, months: int) -> Optional[str]:
    import calendar
    parts = [int(p) for p in iso_date.split("-") if p.isdigit()]
    if len(parts) < 2:
        return None
    y, m = parts[0], parts[1]
    d = parts[2] if len(parts) >= 3 else None
    total_m = (y * 12 + (m - 1)) + months
    ny, nm = divmod(total_m, 12)
    nm += 1
    if d is None:
        return f"{ny:04d}-{nm:02d}"
    nd = min(d, calendar.monthrange(ny, nm)[1])
    return f"{ny:04d}-{nm:02d}-{nd:02d}"


def _normalize_country(raw: str) -> Optional[str]:
    cleaned = _clean_after_colon(raw, [r"\ba\s+product\s*of\b", r"country\s*of\s*origin", r"made\s*in", r"madein", r"product\s*of"])
    cleaned = re.sub(r"[^A-Za-z\s]", " ", cleaned).strip()
    cleaned = re.sub(r"^(?:a|of)\s+", "", cleaned, flags=re.I).strip()
    if not cleaned:
        return None
    words = cleaned.split()[:3]
    return " ".join(words).upper()


def _is_in_panel_band(anchor: OCRLineBlock, cand: OCRLineBlock, canvas_width: int, max_dy_up: int = 25, max_dy_down: int = 70) -> bool:
    ax1, ay1, ax2, ay2 = anchor.bbox
    cx1, cy1, cx2, cy2 = cand.bbox
    # Column-aligned vertical statutory labels (e.g. rotated box 'NET WEIGHT:' above '350g', or 'MRP' above '75')
    if (ay2 - ay1) > max(20, ax2 - ax1):
        axc = 0.5 * (ax1 + ax2)
        cxc = 0.5 * (cx1 + cx2)
        x_overlap = min(ax2, cx2) - max(ax1, cx1)
        if (x_overlap >= -12 or abs(axc - cxc) <= max(45, ax2 - ax1)) and -25 <= (cy1 - ay2) <= max_dy_down:
            return True
    ayc = 0.5 * (ay1 + ay2)
    cyc = 0.5 * (cy1 + cy2)
    if cyc < ayc - max_dy_up or cyc > ayc + max_dy_down:
        return False
    # If horizontally adjacent on the exact same label row (e.g. 'Net Wt. :  [450g]'), allow slightly wider horizontal jump
    same_row = abs(cyc - ayc) <= max(20, int(0.9 * max(12, ay2 - ay1)))
    panel_limit = max(ax2 + (360 if same_row else 280), ax1 + int(canvas_width * (0.55 if same_row else 0.45)))
    return cx1 >= max(0, ax1 - 30) and cx1 <= panel_limit


def _extract_candidates_from_image(
    ocr_res: ImageOCRResult,
) -> Tuple[Dict[str, List[DeclarationOccurrence]], Dict[str, Dict[str, str]]]:
    candidates: Dict[str, List[DeclarationOccurrence]] = {k: [] for k, _ in FIELD_CATALOG}
    field_meta: Dict[str, Dict[str, str]] = {}
    lines = ocr_res.lines
    canvas_w = ocr_res.canvas_width_px or 1200

    front_fallback_lines: List[OCRLineBlock] = []
    back_header_lines: List[OCRLineBlock] = []
    seen_non_header_on_back = False
    consumer_care_per_image: List[OCRLineBlock] = []
    has_explicit_product_on_image = False

    for idx, line in enumerate(lines):
        txt = line.text.strip()
        if not txt or _CAMERA_WATERMARK_RE.match(txt):
            continue

        if ocr_res.side.value == "back":
            if line.bbox[0] < int(canvas_w * 0.48) and re.search(r"\b(ingredients?|net\s*(?:wt|weight|qty)|mrp|manufactured\s*by)\b", txt, re.I):
                seen_non_header_on_back = True
            elif (
                not seen_non_header_on_back
                and line.bbox[0] < int(canvas_w * 0.45)
                and not STOP_ANCHOR_RE.search(txt)
                and not NON_PRODUCT_HEADER_RE.search(txt)
                and not re.fullmatch(r"(?:TM|CO\.?|[\d\W]+)", txt, re.I)
                and len(re.sub(r"[^A-Za-z]", "", txt)) >= 3
            ):
                back_header_lines.append(line)

        # 1. Product / Generic Name (explicit anchor or clear commodity descriptor)
        is_explicit_prod_label = bool(
            re.search(r"\b(product\s*name|generic\s*name|common\s*name|commodity|description\s*of\s*commodity)\b", txt, re.I)
        )
        is_proprietary_food = bool(re.search(r"\bproprietary\s*food\b", txt, re.I))
        is_commodity_desc = (
            bool(COMMODITY_DESCRIPTOR_RE.search(txt))
            and not NON_PRODUCT_HEADER_RE.search(txt)
            and (is_proprietary_food or not STOP_ANCHOR_RE.search(txt))
        )
        if is_explicit_prod_label or is_commodity_desc:
            val = _clean_after_colon(
                txt,
                [r"product\s*name", r"generic\s*name", r"common\s*name", r"description\s*of\s*commodity", r"commodity", r"proprietary\s*food"],
            )
            val = re.sub(r"\(\s*\d+(?:\.\d+)*\s*\)$", "", val).strip(" -:")
            if len(val) >= 3 and not NON_PRODUCT_HEADER_RE.search(val) and not _looks_like_ocr_garble(val):
                if is_explicit_prod_label:
                    has_explicit_product_on_image = True
                    field_meta.setdefault("product_name", {})["explicit_label_sides"] = (
                        field_meta.get("product_name", {}).get("explicit_label_sides", "") + f",{ocr_res.side.value}"
                    ).strip(",")
                candidates["product_name"].append(
                    DeclarationOccurrence(
                        image_id=ocr_res.image_id,
                        side=ocr_res.side,
                        bbox=line.bbox,
                        raw_text=txt,
                        normalized_value=re.sub(r"\s+", " ", val).upper(),
                        confidence=line.confidence,
                        line_ids=[line.line_id],
                    )
                )
        if (
            not is_explicit_prod_label
            and ocr_res.side.value == "front"
            and len(txt) >= 3
            and not _looks_like_ocr_garble(txt)
            and not STOP_ANCHOR_RE.search(txt)
            and not NON_PRODUCT_HEADER_RE.search(txt)
            and not re.match(r"^(?:[\d\W]+|%\d+|\d+%|tm|co\.?|ol|0l|oi)$", txt, re.I)
            and not re.match(r"^\d+(?:\.\d+)?\s*(?:%|kg|g|ml|l|kcal|vitamins?|minerals?)\b", txt, re.I)
            and not re.search(
                r"(?:vegan|preservative|gluten|cholesterol|ragi\s*\+|pulses|net\s*weight|"
                r"no\s+artificial|colours?\s*&?\s*flavours?|best\s*ever|per\s*serve|adult'?s?\s*rda|"
                r"our\s+bold|spice\s+blend|favourite|nostalgia\s+in\s+every)",
                txt,
                re.I,
            )
        ):
            front_fallback_lines.append(line)

        # 2 & 3. Manufacturer / Marketer Name & Address (kept strictly separate; handles combined Mfg. & Mkt. by & Hindi/Telugu)
        is_mfg_and_mkt = bool(
            re.search(r"\b(?:mfgd?|mfd|manufactured)\.?\s*(?:&|and)?\s*(?:mktd?|mkd|marketed)\.?\s*by\b|\bmfgmkt\.?\s*by\b", txt, re.I)
        )
        is_mfg_direct = is_mfg_and_mkt or bool(
            re.search(
                r"\b(manufactured\s*by|mfgd\.?\s*by|mfd\.?\s*by|mfg\.?\s*by|manufacturer|regd\.?\s*off(?:ice)?)\b|"
                r"(?:निर्माता|द्वारा\s*निर्मित|తయారీదారు)",
                txt,
                re.I,
            )
        )
        is_mkt_party = is_mfg_and_mkt or bool(
            re.search(
                r"\b(mktd?\.?\s*by|mkd\.?\s*by|mar[il]?keted\s*by|mar(?:ke|k)?d\s*b?y|n[ik]t\s*[yb]?|m[kf]t\.?\s*by)\b|"
                r"(?:विपणनकर्ता|మార్కెటింగ్)",
                txt,
                re.I,
            )
        )
        is_entity_pin_cue = (
            not is_mfg_direct
            and not is_mkt_party
            and not re.search(r"(?:nutrition(?:al)?|ingredients?|storage|directions?|crush\s*the|dispose)", txt, re.I)
            and not re.search(r"trade\s*mark\s*of", txt, re.I)
            and (bool(_ENTITY_FALLBACK_RE.search(_space_legal_tokens(txt))) or bool(re.search(r"\bp\.?\s*o\.?\s*box\b", txt, re.I)))
            and (
                bool(PIN_CODE_RE.search(txt))
                or any(PIN_CODE_RE.search(lines[idx + k].text) for k in range(1, min(4, len(lines) - idx)))
                or bool(re.search(r"\b(mumbai|mumbal|bengaluru|bangalore|delhi|kolkata|chennai|pune|hyderabad|gurugram|gurgaon|assam|uttarakhand|maharashtra|karnataka|tamil\s*nadu|haryana|telangana|jaipur|rajasthan|mohali|punjab)\b", txt, re.I))
            )
        )
        # A complete, expressly labelled company outranks incidental web addresses.
        if is_mfg_and_mkt:
            company = re.fullmatch(r".*?\bby\s*[:.-]*\s*([A-Za-z& .]+(?:PVT\.?\s*LTD|PRIVATE\s*LIMITED)\.?)",txt,re.I)
            if company:
                candidates["manufacturer_name"].append(DeclarationOccurrence(
                    image_id=ocr_res.image_id, side=ocr_res.side, bbox=line.bbox,
                    raw_text=line.text, normalized_value=_space_legal_tokens(company[1]).strip(" ."),
                    confidence=line.confidence, line_ids=[line.line_id]))
        if is_mfg_direct or is_mkt_party or is_entity_pin_cue:
            grp, joined = _collect_multiline_after_anchor(
                lines, idx, max_extra_lines=7, stop_on_pin=False, canvas_width=canvas_w
            )
            anchor_pats = [
                r"(?:mfgd?|mfd|manufactured)\.?\s*(?:&|and)?\s*(?:mktd?|mkd|marketed)\.?\s*by",
                r"\bmfgmkt\.?\s*by",
                r"manufactured\s*by", r"mfgd\.?\s*by", r"mfd\.?\s*by", r"mfg\.?\s*by",
                r"manufacturer", r"regd\.?\s*off(?:ice)?",
                r"mktd?\.?\s*by", r"mkd\.?\s*by", r"mar[il]?keted\s*by", r"mar(?:ke|k)?d\s*b?y", r"n[ik]t\s*(?:b?y)?", r"m[kf]t\.?\s*by",
                r"निर्माता", r"द्वारा\s*निर्मित", r"विपणनकर्ता", r"తయారీదారు", r"మార్కెటింగ్",
            ]
            # Join clean address lines after corporate header; stop cleanly at PIN OR non-address statutory/trademark boundary
            trimmed_grp: List[OCRLineBlock] = []
            seen_pin = False
            for gi, gl in enumerate(grp):
                gl_txt = gl.text.strip()
                if gi >= 1 and (
                    STOP_ANCHOR_RE.search(gl_txt)
                    or re.search(r"(?:trademark|under\s*licen[cs]e|prohibited|parle-g|biscuits|sohibited)", gl_txt, re.I)
                ):
                    break
                if gi >= 1 and trimmed_grp and re.search(r"(?:PVT\.?\s*LTD\.?|PRIVATE\s+LIMITED|LIMITED|LTD\.?)", trimmed_grp[-1].text, re.I) and len(gl_txt) <= 8 and not PIN_CODE_RE.search(gl_txt):
                    if re.search(r"(?:aictly|tm|co\.?)", gl_txt, re.I):
                        break
                trimmed_grp.append(gl)
                if gi >= 1 and PIN_CODE_RE.search(_space_legal_tokens(gl_txt)):
                    seen_pin = True
                    break
                if gi >= 2 and seen_pin:
                    break
            grp = trimmed_grp
            joined = " ".join(l.text.strip() for l in grp)

            val = _clean_after_colon(joined, anchor_pats)
            if val and len(re.sub(r"[^A-Za-z]", "", val)) >= 4:
                name_lines: List[OCRLineBlock] = [line]
                first_line_cleaned = _clean_after_colon(txt, anchor_pats)
                start_body_idx = 0
                if len(re.sub(r"[^A-Za-z]", "", first_line_cleaned)) < 4 and len(grp) > 1:
                    name_lines = [grp[1]]
                    first_line_cleaned = _clean_after_colon(grp[1].text.strip(), anchor_pats)
                    start_body_idx = 1
                # Handle wrapped corporate suffix on the next line (e.g. WHOLESOUL CONSUMER PRODUCTS + PRIVATE LIMITED)
                if start_body_idx + 1 < len(grp):
                    next_after = grp[start_body_idx + 1].text.strip()
                    if re.fullmatch(r"(?:PVT\.?\s*LTD\.?|PRIVATE\s*LIMITED|PRIVATELIMITED|LIMITED|LTD\.?|LLP)\.?", next_after, re.I):
                        name_lines.append(grp[start_body_idx + 1])
                        first_line_cleaned = f"{first_line_cleaned} {next_after}".strip()

                comp_name, full_addr = _split_company_and_address(_space_legal_tokens(val))
                if len(re.sub(r"[^A-Za-z]", "", comp_name)) < 4 or re.match(r"^(?:PVT|LTD|PRIVATE|LIMITED)\b", comp_name.strip(), re.I):
                    comp_name = _space_legal_tokens(_split_company_and_address(first_line_cleaned)[0])

                if is_mkt_party:
                    candidates["marketed_by"].append(
                        DeclarationOccurrence(
                            image_id=ocr_res.image_id,
                            side=ocr_res.side,
                            bbox=_union_bbox(grp),
                            raw_text=joined,
                            normalized_value=_space_legal_tokens(val).upper(),
                            confidence=_avg_conf(grp),
                            line_ids=[l.line_id for l in grp],
                        )
                    )
                    # Skip populating manufacturer fields from Marketed By if Manufactured By is present or separate
                    has_later_mfg = any(
                        re.search(r"\b(manufactured\s*by|mfgd\.?\s*by|mfd\.?\s*by|mfg\.?\s*by)\b", ol.text, re.I)
                        for ol in lines
                    )
                    if (is_mkt_party and not is_mfg_direct) and (has_later_mfg or candidates["manufacturer_address"]):
                        continue

                if is_mfg_direct or (not candidates["manufacturer_address"] and not is_mkt_party) or (is_mkt_party and not candidates["manufacturer_address"]):
                    if is_mfg_direct:
                        candidates["manufacturer_name"] = [o for o in candidates["manufacturer_name"] if o.side != ocr_res.side]
                        candidates["manufacturer_address"] = [o for o in candidates["manufacturer_address"] if o.side != ocr_res.side]
                    if (
                        comp_name
                        and not re.search(r"www\.|https?://|find us on", comp_name, re.I)
                        and not _looks_like_ocr_garble(comp_name)
                        and len(re.sub(r"[^A-Za-z]", "", comp_name)) >= 4
                        and not re.fullmatch(r"(?:PRIVATE\s+LIMITED|PVT\.?\s*LTD\.?|LIMITED|LTD\.?)", comp_name.strip(), re.I)
                    ):
                        candidates["manufacturer_name"].append(
                            DeclarationOccurrence(
                                image_id=ocr_res.image_id,
                                side=ocr_res.side,
                                bbox=_union_bbox(name_lines),
                                raw_text=" ".join(l.text.strip() for l in name_lines),
                                normalized_value=comp_name.upper(),
                                confidence=_avg_conf(name_lines),
                                line_ids=[l.line_id for l in name_lines],
                            )
                        )
                    has_real_addr = bool(PIN_CODE_RE.search(full_addr)) or (
                        full_addr.strip(" .").upper() != comp_name.strip(" .").upper()
                        and bool(re.search(r"(?:p\.?\s*o\.?\s*box|road|street|floor|plot|sector|phase|enclave|nagar|dist|,)", full_addr, re.I))
                    )
                    if has_real_addr:
                        addr_lines = [l for l in grp[1:] if l not in name_lines] if (not _clean_after_colon(txt, anchor_pats) and len(grp) > 2) else grp
                        if not addr_lines:
                            addr_lines = grp
                        candidates["manufacturer_address"].append(
                            DeclarationOccurrence(
                                image_id=ocr_res.image_id,
                                side=ocr_res.side,
                                bbox=_union_bbox(addr_lines),
                                raw_text=" ".join(l.text.strip() for l in addr_lines),
                                normalized_value=full_addr.upper(),
                                confidence=_avg_conf(addr_lines),
                                line_ids=[l.line_id for l in addr_lines],
                            )
                        )
                        pin_match = PIN_CODE_RE.search(joined)
                        if pin_match:
                            field_meta.setdefault("manufacturer_address", {})["pin_detected"] = re.sub(r"\s+", "", pin_match.group(1))
                        elif "pin_detected" not in field_meta.get("manufacturer_address", {}):
                            field_meta.setdefault("manufacturer_address", {})["pin_detected"] = "NO"

        # 4. Packer Details (split Packer Name vs Packer Address cleanly)
        if re.search(r"\b(packed\s*by|pkd\.?\s*by|packer)\b", txt, re.I):
            grp, joined = _collect_multiline_after_anchor(lines, idx, max_extra_lines=3, stop_on_pin=True)
            val = _clean_after_colon(joined, [r"\bpacked\s*by\b", r"\bpkd\.?\s*by\b", r"\bpacker\b"])
            if val:
                spaced_pk = _space_legal_tokens(val)
                pk_name, pk_addr = _split_company_and_address(spaced_pk)
                pk_meta = field_meta.setdefault("packer_details", {})
                if pk_name and len(re.sub(r"[^A-Za-z]", "", pk_name)) >= 4:
                    pk_meta["packer_name"] = pk_name.upper()
                if pk_addr and pk_addr.upper() != (pk_name or "").upper():
                    pk_meta["packer_address"] = pk_addr.upper()
                pk_pin = PIN_CODE_RE.search(spaced_pk)
                if pk_pin:
                    pk_meta["pin_detected"] = re.sub(r"\s+", "", pk_pin.group(1))
                candidates["packer_details"].append(
                    DeclarationOccurrence(
                        image_id=ocr_res.image_id,
                        side=ocr_res.side,
                        bbox=_union_bbox(grp),
                        raw_text=joined,
                        normalized_value=re.sub(r"\s+", " ", spaced_pk).upper(),
                        confidence=_avg_conf(grp),
                        line_ids=[l.line_id for l in grp],
                    )
                )

        # 5 & 11. Importer Details & Import Details
        if re.search(r"\b(imported\s*by|importer)\b", txt, re.I):
            grp, joined = _collect_multiline_after_anchor(lines, idx, max_extra_lines=3, stop_on_pin=True)
            val = _clean_after_colon(joined, [r"imported\s*by", r"importer"])
            if val:
                candidates["importer_details"].append(
                    DeclarationOccurrence(
                        image_id=ocr_res.image_id,
                        side=ocr_res.side,
                        bbox=_union_bbox(grp),
                        raw_text=joined,
                        normalized_value=re.sub(r"\s+", " ", val).upper(),
                        confidence=_avg_conf(grp),
                        line_ids=[l.line_id for l in grp],
                    )
                )
        if re.search(r"\b(date\s*of\s*import|month\s*&?\s*year\s*of\s*import|imported\s*on|import\s*lic)\b", txt, re.I):
            candidates["import_details"].append(
                DeclarationOccurrence(
                    image_id=ocr_res.image_id,
                    side=ocr_res.side,
                    bbox=line.bbox,
                    raw_text=txt,
                    normalized_value=txt.upper(),
                    confidence=line.confidence,
                    line_ids=[line.line_id],
                )
            )

        # 6. Net Quantity (explicit label first, including Hindi/Telugu + OCR variants; guard against Gross Wt confusion)
        if (
            re.search(
                r"(?:\bnet\s*(?:wt|weight|qty|quantity|vol|volume|contents?)\b|\bn\.?\s*qty\.?\b|\bcontents?\b|net\s*weight|netweight|"
                r"शु[दध\u094d]{1,3}\s*(?:मा(?:त्?र|तर)ा|वजन|भार)|నికర\s*(?:బరు[వుము]|పరిమాణం))",
                txt,
                re.I,
            )
            and not re.search(r"\btransfer\s*contents\b", txt, re.I)
            and not (re.search(r"\bgross\s*(?:wt|weight)\b", txt, re.I) and not re.search(r"\bnet\b", txt, re.I))
        ):
            grp = [line]
            joined_nq = txt
            nq = _normalize_net_qty(txt)
            if not nq:
                for cand_ln in lines[max(0, idx - 2): min(len(lines), idx + 8)]:
                    if cand_ln.line_id == line.line_id:
                        continue
                    if not _is_in_panel_band(line, cand_ln, canvas_w, max_dy_up=22, max_dy_down=36):
                        continue
                    cand_nq = _normalize_net_qty(cand_ln.text.strip())
                    if cand_nq:
                        nq = cand_nq
                        grp = [line, cand_ln]
                        joined_nq = f"{txt} {cand_ln.text.strip()}"
                        break
            if not nq and idx + 1 < len(lines) and not STOP_ANCHOR_RE.search(lines[idx + 1].text):
                cand_next = f"{txt} {lines[idx + 1].text.strip()}"
                nq = _normalize_net_qty(cand_next)
                if nq:
                    grp = [line, lines[idx + 1]]
                    joined_nq = cand_next
            if nq:
                candidates["net_quantity"].append(
                    DeclarationOccurrence(
                        image_id=ocr_res.image_id,
                        side=ocr_res.side,
                        bbox=_union_bbox(grp),
                        raw_text=joined_nq,
                        normalized_value=nq,
                        confidence=_avg_conf(grp),
                        line_ids=[l.line_id for l in grp],
                    )
                )
                if re.search(r"\b(when\s*packed|approx\.?)\b", joined_nq, re.I):
                    field_meta.setdefault("net_quantity", {})["prohibited_qualifier"] = "YES"

        # 7. MRP (handles stamped MRP aligned slightly below onto next label row, Hindi/Telugu, 'MRPRS', and standalone '10/-')
        is_mrp_anchor = bool(
            re.search(
                r"\b(m\.?\s*r\.?\s*p\.?(?:\s*rs?)?|max\.?\s*retail\s*price|retail\s*sale\s*price)|"
                r"(?:अध[िी]?कत[मं]\s*खुदरा\s*मूल्य|खुदरा\s*मूल्य|గరిష్ట\s*చిల్లర\s*ధర|చిల్లర\s*ధర)",
                txt,
                re.I,
            )
        )
        has_currency_token = (
            "₹" in txt
            or "रु" in txt
            or "రూ" in txt
            or bool(re.search(r"\bR[ae]?\s*[0-9]{1,5}(?:\.[0-9]{1,2})?\s*/\s*-", _normalize_regional_digits(txt)))
            or bool(re.search(r"\bR[ae]\s*[0-9]{1,4}\.[0-9]{2}\b", _normalize_regional_digits(txt)))
            or bool(re.search(r"\b(?:rs\.?|inr)\s*[0-9]+", _normalize_regional_digits(txt), re.I))
            or bool(re.search(r"(?:^|[\s@:])[1-9]\d{0,4}(?:\.[0-9]{1,2})?\s*/\s*-(?:\s|$|[,.])", _normalize_regional_digits(txt)))
        )
        if (is_mrp_anchor or has_currency_token) and (
            is_mrp_anchor or not re.search(r"(?:unit\s*sale\s*price|unitsaleprice|\bper\s*(?:g|kg|ml|l|unit|pc)\b|/\s*(?:g|kg|ml|l)\b)", txt, re.I)
        ):
            grp, joined = _collect_multiline_after_anchor(lines, idx, max_extra_lines=1, stop_on_pin=False, canvas_width=canvas_w)
            allow_r5_line = bool(re.search(r"\bR[ae]\s*[0-9]{1,4}\.[0-9]{2}\b", txt))
            mrp_res = _normalize_mrp(txt, allow_ocr_r5=allow_r5_line) or _normalize_mrp(joined)
            if not mrp_res and is_mrp_anchor:
                for cand_ln in lines[max(0, idx - 5): min(len(lines), idx + 6)]:
                    if cand_ln.line_id == line.line_id:
                        continue
                    if not _is_in_panel_band(line, cand_ln, canvas_w, max_dy_up=110, max_dy_down=75):
                        continue
                    ctxt = cand_ln.text.strip()
                    if re.search(r"/\s*(?:g|kg|ml|l|pc|unit)\b|per\s*(?:g|kg|ml|l)\b", ctxt, re.I) and not re.search(r"(?:rs\.?|r5\.?|inr|₹)\s*\d+", ctxt, re.I):
                        continue
                    cand_mrp = _normalize_mrp(ctxt, allow_ocr_r5=True)
                    if not cand_mrp and re.fullmatch(r"[1-9]\d{0,4}(?:\.\d{1,2})?", ctxt):
                        cand_mrp = _normalize_mrp(f"MRP {ctxt}", allow_ocr_r5=True)
                    if cand_mrp:
                        mrp_res = cand_mrp
                        grp = [line, cand_ln]
                        joined = f"{txt} {ctxt}"
                        break
            if mrp_res:
                norm_mrp, has_tax = mrp_res
                if not has_tax and re.search(r"incl(?:usive)?[.,\s]*of[.,\s]*all[.,\s]*tax", txt, re.I):
                    has_tax = True
                candidates["mrp"].append(
                    DeclarationOccurrence(
                        image_id=ocr_res.image_id,
                        side=ocr_res.side,
                        bbox=_union_bbox(grp if len(grp) > 1 else [line]),
                        raw_text=joined if len(grp) > 1 else txt,
                        normalized_value=norm_mrp,
                        confidence=_avg_conf(grp if len(grp) > 1 else [line]),
                        line_ids=[l.line_id for l in (grp if len(grp) > 1 else [line])],
                    )
                )
                if has_tax or "inclusive_of_all_taxes" not in field_meta.get("mrp", {}):
                    field_meta.setdefault("mrp", {})["inclusive_of_all_taxes"] = "YES" if has_tax else "NO"

        # 8. Unit Sale Price (explicit per-unit rate, never confusing standalone Rs.199/- MRP)
        is_usp_anchor = bool(re.search(r"(?:unit\s*sale\s*price|\busp\b)", txt, re.I))
        usp_pat = re.compile(
            r"(?:₹|rs\.?|inr|r\.?)?\s*([0-9]+(?:\.[0-9]{1,2})?)\s*(?:/|per\s*)\s*(g|kg|ml|l|cm|m|unit|pc|number)\b",
            re.I,
        )
        m_usp = usp_pat.search(txt)
        if not m_usp and re.search(r"\bR[s56]\.\s*[0-9]+\.[0-9]{2}\s*/\s*9\b", txt, re.I):
            fixed_usp = re.sub(r"/\s*9\b", "/g", re.sub(r"\bR[s56]\.", "Rs.", txt, flags=re.I))
            m_usp = usp_pat.search(fixed_usp)
        usp_grp = [line]
        usp_raw = txt
        if not m_usp and is_usp_anchor:
            for cand_ln in lines[max(0, idx - 1): min(len(lines), idx + 5)]:
                if cand_ln.line_id == line.line_id:
                    continue
                if not _is_in_panel_band(line, cand_ln, canvas_w, max_dy_up=18, max_dy_down=65):
                    continue
                m_c = usp_pat.search(cand_ln.text.strip())
                if m_c:
                    m_usp = m_c
                    usp_grp = [cand_ln]
                    usp_raw = f"{re.sub(r'(?:rs\.?|r5\.?|₹).*$', '', txt, flags=re.I).strip()} {cand_ln.text.strip()}".strip()
                    break
        if m_usp:
            norm_usp = f"INR {float(m_usp.group(1)):.2f} per {m_usp.group(2).lower()}"
            candidates["unit_sale_price"].append(
                DeclarationOccurrence(
                    image_id=ocr_res.image_id,
                    side=ocr_res.side,
                    bbox=_union_bbox(usp_grp),
                    raw_text=usp_raw,
                    normalized_value=norm_usp,
                    confidence=_avg_conf(usp_grp),
                    line_ids=[l.line_id for l in usp_grp],
                )
            )

        # 9. Mfg / Pack Date (exclude party-by lines and exclude 'Best before ... from MFD')
        is_best_before_line = bool(re.search(r"\b(best\s*before|use\s*by|exp(?:iry)?)\b|\bfrom\s*(?:mfd|manufacture|packing|pkd)\b", txt, re.I))
        is_party_by_line = bool(re.search(r"\b(mfd|pkd|mfgd|manufactured|packed)\.?\s*by\b", txt, re.I))
        is_batch_mfd_combo = bool(re.search(r"\bbatch\s*no\.?.*(?:mfd|mio|exp)", txt, re.I))
        if (
            not is_best_before_line
            and (re.search(r"\b(mfd|pkd|mfg\.?\s*date|date\s*of\s*mfg|manufactured\s*on|packed\s*on)\b", txt, re.I) or is_batch_mfd_combo)
            and (not is_party_by_line or _normalize_date_value(txt) is not None)
        ):
            parsed_d = _normalize_date_value(txt)
            grp = [line]
            raw_d = txt
            if not parsed_d:
                for cand_ln in lines[max(0, idx - 2): min(len(lines), idx + 4)]:
                    if cand_ln.line_id == line.line_id:
                        continue
                    if not _is_in_panel_band(line, cand_ln, canvas_w, max_dy_up=30, max_dy_down=36):
                        continue
                    nxt_p = _normalize_date_value(cand_ln.text.strip())
                    if nxt_p:
                        parsed_d = nxt_p
                        grp = [line, cand_ln]
                        raw_d = f"{txt} {cand_ln.text.strip()}"
                        break
            if not parsed_d and idx + 1 < len(lines):
                nxt_p = _normalize_date_value(lines[idx + 1].text)
                if nxt_p:
                    parsed_d = nxt_p
                    grp = [line, lines[idx + 1]]
                    raw_d = f"{txt} {lines[idx + 1].text.strip()}"
            if not parsed_d:
                for cand_ln in lines:
                    if cand_ln.line_id == line.line_id:
                        continue
                    ch, cw_c = cand_ln.bbox[3] - cand_ln.bbox[1], cand_ln.bbox[2] - cand_ln.bbox[0]
                    if ch > 1.4 * max(1, cw_c) and abs(0.5 * (cand_ln.bbox[1] + cand_ln.bbox[3]) - 0.5 * (line.bbox[1] + line.bbox[3])) <= 220:
                        nxt_p = _normalize_date_value(cand_ln.text.strip())
                        if nxt_p:
                            parsed_d = nxt_p
                            grp = [line, cand_ln]
                            raw_d = f"{txt} {cand_ln.text.strip()}"
                            break
            if parsed_d:
                d_norm, d_iso, is_uncertain_punct = parsed_d
                if d_iso:
                    field_meta.setdefault("mfg_pack_date", {})["iso_date"] = d_iso
                if is_uncertain_punct:
                    field_meta.setdefault("mfg_pack_date", {})["stamped_punctuation_uncertain"] = "YES"
                # Use value line confidence when stamped separately from label so printed label never inflates stamped date score
                mfg_conf = grp[-1].confidence if len(grp) > 1 else line.confidence
                candidates["mfg_pack_date"].append(
                    DeclarationOccurrence(
                        image_id=ocr_res.image_id,
                        side=ocr_res.side,
                        bbox=_union_bbox(grp),
                        raw_text=raw_d,
                        normalized_value=d_norm,
                        confidence=mfg_conf,
                        line_ids=[l.line_id for l in grp],
                    )
                )

        # 10. Best Before / Use By / Expiry (supports glued BESTBEFORE9MONTHS + structured duration meta)
        if re.search(r"(?:best\s*before|bestbefore|use\s*by|\bexp(?:iry)?\.?\s*date|\bexp\b)", txt, re.I):
            d_norm = _normalize_month_year(txt)
            grp = [line]
            joined_txt = txt
            if not d_norm:
                for cand_ln in lines[idx + 1: min(len(lines), idx + 5)]:
                    if cand_ln.bbox[0] > max(line.bbox[2] + 80, line.bbox[0] + int(canvas_w * 0.42)) or cand_ln.bbox[2] < line.bbox[0] - 80:
                        continue
                    nxt_txt = cand_ln.text.strip()
                    nxt_date = _normalize_month_year(nxt_txt)
                    if nxt_date:
                        d_norm = nxt_date
                        grp = [line, cand_ln]
                        joined_txt = f"{txt} {nxt_txt}"
                        break
                    if nxt_txt and not STOP_ANCHOR_RE.search(nxt_txt) and re.search(
                        r"(from\s*(?:manufacture|mfg|packing|pkd|date)|frommanufacture|months?|days?|years?)",
                        nxt_txt,
                        re.I,
                    ):
                        grp = [line, cand_ln]
                        joined_txt = f"{txt} {nxt_txt}"
                        break
            spaced_bb = _space_legal_tokens(joined_txt)
            m_dur = re.search(
                r"\b(best\s*before|use\s*by|exp(?:iry)?)\s*(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|eighteen|twenty[\s\-]?four|thirty[\s\-]?six)\s*(months?|days?|years?)(?:\s*from\s*(manufacture|mfd|packing|pkd|date))?",
                spaced_bb,
                re.I,
            )
            if m_dur:
                bb_type = "Use By" if "use" in m_dur.group(1).lower() else ("Expiry Date" if "exp" in m_dur.group(1).lower() else "Best Before")
                raw_n = m_dur.group(2).lower().strip()
                dur_num = int(raw_n) if raw_n.isdigit() else _WORD_NUMBER_MAP.get(raw_n.replace("-", " "), 0)
                dur_unit = m_dur.group(3).lower().rstrip("s") + "s"
                ref_raw = (m_dur.group(4) or "").lower()
                ref_ev = "Date of Packing" if ref_raw in ("packing", "pkd") else ("Date of Manufacture" if ref_raw else "Not specified")
                bb_meta = field_meta.setdefault("best_before_expiry", {})
                bb_meta["declaration_type"] = bb_type
                if dur_num > 0:
                    bb_meta["duration_value"] = str(dur_num)
                bb_meta["duration_unit"] = dur_unit
                bb_meta["reference_event"] = ref_ev

            candidates["best_before_expiry"].append(
                DeclarationOccurrence(
                    image_id=ocr_res.image_id,
                    side=ocr_res.side,
                    bbox=_union_bbox(grp),
                    raw_text=joined_txt,
                    normalized_value=d_norm or spaced_bb.upper(),
                    confidence=_avg_conf(grp),
                    line_ids=[l.line_id for l in grp],
                )
            )

        # 11b. Batch / Lot Number (dedicated structured field, separated from Other Declarations)
        if re.search(r"\b(batch\s*no|lot\s*no|b\.?\s*no)\b", txt, re.I):
            cleaned_b = _clean_after_colon(txt, [r"batch\s*no\.?", r"lot\s*no\.?", r"b\.?\s*no\.?"])
            b_match = re.search(r"\b([A-Z]{2,6}[-/]?\d{2,}[A-Z0-9\-]*|[A-Z]\d[A-Z0-9\-]{2,14})\b", cleaned_b, re.I)
            b_grp = [line]
            b_raw = txt
            if (not b_match or not any(c.isdigit() for c in b_match.group(1))) or _normalize_date_value(b_match.group(1)):
                b_match = None
                ayc = 0.5 * (line.bbox[1] + line.bbox[3])
                # Order same-row / downward candidates first so upper Unit Sale Price never collides
                row_cands = [
                    cl for cl in lines[max(0, idx - 2): min(len(lines), idx + 4)]
                    if cl.line_id != line.line_id and _is_in_panel_band(line, cl, canvas_w, max_dy_up=18, max_dy_down=36)
                ]
                row_cands.sort(key=lambda cl: abs(0.5 * (cl.bbox[1] + cl.bbox[3]) - ayc))
                for cand_ln in row_cands:
                    ctxt = cand_ln.text.strip()
                    if (
                        _normalize_date_value(ctxt)
                        or re.fullmatch(r"\d{12,14}", re.sub(r"\s+", "", ctxt))
                        or re.search(r"(?:\.\d+|/(?:g|kg|ml|l)\b|rs\.?|₹)", ctxt, re.I)
                    ):
                        continue
                    m_c = re.search(r"\b([A-Z0-9][A-Z0-9\-]{3,16})\b", ctxt, re.I)
                    if m_c and any(c.isdigit() for c in m_c.group(1)) and any(c.isalpha() for c in m_c.group(1)):
                        b_match = m_c
                        b_grp = [line, cand_ln]
                        b_raw = f"{txt} {ctxt}"
                        break
            if b_match:
                code = b_match.group(1).upper()
                batch_conf = b_grp[-1].confidence if len(b_grp) > 1 else line.confidence
                candidates["batch_lot_number"].append(
                    DeclarationOccurrence(
                        image_id=ocr_res.image_id,
                        side=ocr_res.side,
                        bbox=_union_bbox(b_grp),
                        raw_text=b_raw,
                        normalized_value=code,
                        confidence=batch_conf,
                        line_ids=[l.line_id for l in b_grp],
                    )
                )

        # 12. Consumer Care (column-aware collection, clean phone & email without ingredients/barcode, plus Hindi/Telugu)
        if (
            re.search(
                r"(?:consumer\s*care(?:\s*cell)?|customer\s*care|customercare|consumercarecell|t[o0]ll\s*free|"
                r"for\s*complaints?|complaints?[.,]|feedback(?:\s*or\s*queries)?|queries\s*(?:,|contact)|"
                r"(?:or\s*)?call\s*us\s*(?:at|on)|(?:or\s*)?mail\s*us\s*(?:at|on)|write\s*to|"
                r"daburcares|w[ei]care|foranyquestions|commentsorcomplaints|"
                r"ग्राहक\s*(?:सेवा|संपर्क|शिकायत)|వినియోగదారుల\s*(?:సేవ|సంప్రదింపు))",
                _space_legal_tokens(txt),
                re.I,
            )
            or re.search(r"[\w.\-]+@[\w.\-]+\.\w+", txt)
            or re.search(r"\b1800[\s\-]?\d{2,4}(?:[\s\-]?\d{2,4})?\b", txt)
            or re.search(r"(?:\+?91[\s\-]?[6-9]\d{4}[\s\-]?\d{5}|\bmob(?:ile)?\s*[:.\-]?\s*[+\-]?\d{8,13})", txt, re.I)
        ):
            grp, _ = _collect_multiline_after_anchor(lines, idx, max_extra_lines=5, stop_on_pin=False, canvas_width=canvas_w)
            # Also include immediately preceding corporate/address/PIN lines when call/mail lines sit directly below address
            if re.search(r"(?:call\s*us|mail\s*us|@|1800|\+?91)", txt, re.I):
                for back_k in range(1, min(4, idx + 1)):
                    prev_ln = lines[idx - back_k]
                    if prev_ln.bbox[3] < line.bbox[1] - 120:
                        break
                    ptxt = prev_ln.text.strip()
                    if PIN_CODE_RE.search(ptxt) or _ENTITY_FALLBACK_RE.search(ptxt) or re.search(r"\b(p\.?\s*o\.?\s*box|feedback|queries|write\s*to|consumer\s*care)\b", ptxt, re.I):
                        grp.append(prev_ln)
            consumer_care_per_image.extend(grp)

        # 13. Country of Origin (handles "MADEIN INDIA" and "APRODUCTOFINDIA" spacing quirks)
        spaced_txt = _space_legal_tokens(txt)
        if re.search(r"(?:country\s*of\s*origin|\bmade\s*in\b|\bmadein\b|\bproduct\s*of\b)", spaced_txt, re.I):
            coo = _normalize_country(spaced_txt)
            if coo:
                candidates["country_of_origin"].append(
                    DeclarationOccurrence(
                        image_id=ocr_res.image_id,
                        side=ocr_res.side,
                        bbox=line.bbox,
                        raw_text=txt,
                        normalized_value=coo,
                        confidence=line.confidence,
                        line_ids=[line.line_id],
                    )
                )

        # 14. Other Statutory Declarations (FSSAI, licenses, PWM reg — excluding Batch & Marketed By)
        if re.search(r"\b(fssai|lic\.?\s*no|pwm\s*reg|l\.?l\.?\s*no)\b", txt, re.I) or re.fullmatch(r"\d{14}", re.sub(r"\s+", "", txt)):
            norm_other = re.sub(r"(?i)^(?:[ij]?ssai)\s+", "FSSAI ", txt).strip().upper()
            candidates["other_declarations"].append(
                DeclarationOccurrence(
                    image_id=ocr_res.image_id,
                    side=ocr_res.side,
                    bbox=line.bbox,
                    raw_text=txt,
                    normalized_value=norm_other,
                    confidence=line.confidence,
                    line_ids=[line.line_id],
                )
            )

    # Front PDP fallback for Product Name ONLY when no explicit product declaration was extracted on this image
    if not has_explicit_product_on_image and front_fallback_lines:
        # Do not let lower preparation or nutrition claims join the title stack.
        claims = [l.bbox[1] for l in lines if re.search(r"\b(?:ready\s*to|source\s*of|goodness|homestyle)\b",l.text,re.I)]
        if claims:
            front_fallback_lines = [l for l in front_fallback_lines if l.bbox[1] < min(claims)] or front_fallback_lines
        front_fallback_lines = [l for l in front_fallback_lines if not re.search(
            r"\b(?:goodness|homestyle|ready\s*to|source\s*of|serving suggestion|new look|extra free)\b",
            l.text, re.I)] or front_fallback_lines
        clean_front_pool = [l for l in front_fallback_lines if l.confidence >= 40.0] or front_fallback_lines
        focal = max(clean_front_pool, key=lambda ln: (ln.bbox[3] - ln.bbox[1], ln.confidence))
        focal_h = max(16, focal.bbox[3] - focal.bbox[1])
        focal_w = max(40, focal.bbox[2] - focal.bbox[0])
        focal_xc = 0.5 * (focal.bbox[0] + focal.bbox[2])

        headline_stack: List[OCRLineBlock] = [focal]
        changed = True
        while changed:
            changed = False
            stack_y1 = min(l.bbox[1] for l in headline_stack)
            stack_y2 = max(l.bbox[3] for l in headline_stack)
            for cand_ln in clean_front_pool:
                if cand_ln in headline_stack:
                    continue
                cx1, cy1, cx2, cy2 = cand_ln.bbox
                ch = max(8, cy2 - cy1)
                cxc = 0.5 * (cx1 + cx2)
                aligned_x = abs(cxc - focal_xc) <= max(165, int(focal_w * 0.48))
                vert_near = (cy2 >= stack_y1 - max(60, int(focal_h * 0.7)) and cy1 <= stack_y2 + max(28, int(focal_h * 0.35)))
                not_lower_callout = cy1 <= focal.bbox[3] + max(45, int(focal_h * 0.65))
                is_large_or_modifier = ch >= int(focal_h * 0.35) or (len(cand_ln.text.strip()) <= 8 and cx1 >= focal_xc and cy1 >= stack_y1)
                if aligned_x and vert_near and not_lower_callout and is_large_or_modifier:
                    headline_stack.append(cand_ln)
                    changed = True

        headline_stack.sort(key=lambda ln: (ln.bbox[1], ln.bbox[0]))
        reordered: List[OCRLineBlock] = []
        deferred_modifiers: List[OCRLineBlock] = []
        for idx_h, hline in enumerate(headline_stack):
            h_height = max(8, hline.bbox[3] - hline.bbox[1])
            txt_h = hline.text.strip()
            has_larger_below = any(
                (other.bbox[3] - other.bbox[1]) >= h_height * 1.8 and other.bbox[1] > hline.bbox[1] - 10
                for other in headline_stack[idx_h + 1:]
            )
            if has_larger_below and h_height < focal_h * 0.45 and len(txt_h) <= 8 and hline.bbox[0] >= focal_xc:
                deferred_modifiers.append(hline)
            else:
                reordered.append(hline)
        reordered.extend(deferred_modifiers)

        if len(reordered) == 1 and len(front_fallback_lines) >= 2:
            scored = sorted(front_fallback_lines, key=lambda ln: (ln.bbox[3] - ln.bbox[1], ln.confidence), reverse=True)
            reordered = sorted(scored[:2], key=lambda ln: (ln.bbox[1], ln.bbox[0]))

        # A standalone flavour caption directly below a central variant line
        # distinguishes the variant from surrounding promotional style callouts.
        for label in lines:
            if not re.fullmatch(r"flavou?r", label.text.strip(), re.I):
                continue
            center = (label.bbox[0] + label.bbox[2]) / 2
            variants = [v for v in lines if v.bbox[0] < center < v.bbox[2]
                        and v.bbox[1] < label.bbox[1] and abs(v.bbox[3]-label.bbox[1]) < 30
                        and len(v.text.split()) >= 2 and v.confidence >= 65]
            if len(variants) == 1 and focal.confidence >= 80 and focal.bbox[3] < variants[0].bbox[1] and focal.bbox[0] < center < focal.bbox[2]:
                reordered = [focal, variants[0]]
                break
        # Adjacent brand and generic title can have different orientations.
        for title in lines:
            if not re.fullmatch(r"[A-Za-z]+(?: [A-Za-z]+){2,5}", title.text.strip()) or title.confidence < 85:
                continue
            x,y,r,b = title.bbox
            for brand in lines:
                if brand.confidence < 85 or not re.fullmatch(r"[A-Z][a-z]{2,}(?:-[A-Z])?", brand.text.strip()):
                    continue
                left,top,right,bottom = brand.bbox
                vertical = b-y > 3*(r-x) and abs(right-x) < (right-left)*.15 and y <= bottom <= b
                stacked = "-" in brand.text and left <= (x+r)/2 <= right and abs(bottom-y) <= b-y
                if (vertical or stacked) and right-left > 2*min(r-x,b-y):
                    candidates["product_name"] = [
                        occ for occ in candidates["product_name"]
                        if occ.line_ids != [title.line_id] or occ.raw_text.strip() != title.text.strip()
                    ]
                    reordered = [brand, title]
                    break
        # Exclude small claim badges under an otherwise complete headline.
        if any(re.fullmatch(r"(?:ready to|source of)", row.text.strip(), re.I) for row in lines):
            reordered = [row for row in reordered if not (
                row.bbox[1] >= focal.bbox[3] and row.bbox[3]-row.bbox[1] < .4*focal_h
                and re.fullmatch(r"cook|protein|high|fiber|fibre",row.text.strip(),re.I))]
        # Keep logo text as OCR evidence, separate from an independently
        # typeset multi-line title. Never strip a contiguous brand/variant.
        if len(reordered) >= 3:
            logo, second, third = reordered[:3]
            height = max(1, logo.bbox[3] - logo.bbox[1])
            gap = second.bbox[1] - logo.bbox[3]
            suffix = any(re.fullmatch(r"(?:co|ltd|inc)\.?", line.text.strip(), re.I)
                         and logo.bbox[0] <= line.bbox[0] <= logo.bbox[2]
                         and abs(line.bbox[1]-logo.bbox[3]) < height for line in lines)
            separated = (logo.text.isupper() and logo.text.isalpha()
                         and gap > .65*height and second.confidence >= 90 and third.confidence >= 85
                         and second.bbox[3]-second.bbox[1] > height
                         and abs(third.bbox[1]-second.bbox[3]) < height*.5)
            if gap > 0 and (suffix or separated):
                field_meta.setdefault("product_name", {})["separate_logo"] = logo.text
                reordered = reordered[1:]
        if len(reordered) == 2:
            heading, subtitle = reordered
            if (heading.confidence >= 90 and subtitle.confidence < 60
                    and subtitle.bbox[1] > heading.bbox[3] and len(subtitle.text.split()) >= 2):
                field_meta.setdefault("product_name", {})["uncertain_subtitle"] = subtitle.text
                reordered = [heading]
        joined_name = re.sub(r"\s+", " ", " ".join(l.text.strip() for l in reordered)).strip()
        if len(joined_name) >= 3:
            if back_header_lines:
                field_meta.setdefault("product_name", {})["back_header_candidate"] = " ".join(
                    l.text.strip() for l in back_header_lines
                )
            candidates["product_name"].append(
                DeclarationOccurrence(
                    image_id=ocr_res.image_id,
                    side=ocr_res.side,
                    bbox=_union_bbox(reordered),
                    raw_text=joined_name,
                    normalized_value=re.sub(r"(?<=\w)[\u2019\x27](?=\w)", "", joined_name.upper()),
                    confidence=_avg_conf(reordered),
                    line_ids=[l.line_id for l in reordered],
                )
            )
    elif ocr_res.side.value == "back" and back_header_lines:
        field_meta.setdefault("product_name", {})["back_header_candidate"] = " ".join(
            l.text.strip() for l in back_header_lines
        )

    # Standalone PDP / Side Net Quantity fallback if explicit 'Net Wt.' label was missing
    if not candidates["net_quantity"] and ocr_res.side.value in ("front", "side"):
        in_nutrition_block = False
        for idx, line in enumerate(lines):
            txt = line.text.strip()
            if re.search(r"nutrition(?:al)?\s*(?:info|facts)", txt, re.I):
                in_nutrition_block = True
                continue
            if re.search(r"(net\s*(?:wt|qty|quantity|weight)|unit\s*sale\s*price|mrp|best\s*before)", txt, re.I):
                in_nutrition_block = False
            if in_nutrition_block or re.search(r"(serving|serve\s*size|per\s*100|kcal|rda|vitamin|mineral|protein|fat|sugar|sodium|carbohydrate|fibre|pack\s*<|%)", txt, re.I):
                continue
            neighbor_txt = " ".join(
                lines[j].text.strip()
                for j in range(max(0, idx - 2), min(len(lines), idx + 3))
            )
            if re.search(r"(trans\s*fat|saturated\s*fat|total\s*fat|added\s*sugar|carbohydrate|protein|sodium|cholesterol)", neighbor_txt, re.I):
                continue
            cand_txt = txt
            grp = [line]
            if re.fullmatch(r"\d+(?:\.\d+)?", txt) and idx + 1 < len(lines) and re.fullmatch(r"(?:g|gm|kg|ml|l)", lines[idx + 1].text.strip(), re.I):
                cand_txt = f"{txt} {lines[idx + 1].text.strip()}"
                grp = [line, lines[idx + 1]]
            m_pdp_nq = re.search(r"(?:^|[\s(])(\d+(?:\.\d+)?)\s*(kg|g|gm|gms|ml|l|pcs|units?)(?:$|[\s)@/,])", cand_txt, re.I)
            if m_pdp_nq:
                nq = _normalize_net_qty(f"{m_pdp_nq.group(1)} {m_pdp_nq.group(2)}")
                if nq and float(m_pdp_nq.group(1)) >= 1.0:
                    candidates["net_quantity"].append(
                        DeclarationOccurrence(
                            image_id=ocr_res.image_id,
                            side=ocr_res.side,
                            bbox=_union_bbox(grp),
                            raw_text=cand_txt,
                            normalized_value=nq,
                            confidence=_avg_conf(grp),
                            line_ids=[l.line_id for l in grp],
                        )
                    )
                    field_meta.setdefault("net_quantity", {})["unlabeled_pdp_only"] = "YES"
                    break

    # Deduplicate and combine all Consumer Care lines on the same image into ONE clean occurrence
    if consumer_care_per_image:
        seen_ids = set()
        uniq_cc: List[OCRLineBlock] = []
        for ln in sorted(consumer_care_per_image, key=lambda l: (l.bbox[1], l.bbox[0])):
            if ln.line_id not in seen_ids:
                seen_ids.add(ln.line_id)
                uniq_cc.append(ln)
        # Keep Consumer Care concise: exclude trailing marketing claims, URLs, ingredients & trademarks
        clean_cc_lines: List[OCRLineBlock] = []
        for ln in uniq_cc:
            ltxt = ln.text.strip()
            if re.search(r"(?:trade\s*mark\s*of|claimdetails|visit\s*https?|kantar|research\s*by|compared|as\s*flavouring|ingredients|nutritional|keep\s*city\s*clean)", ltxt, re.I):
                continue
            clean_cc_lines.append(ln)
        if not clean_cc_lines:
            clean_cc_lines = uniq_cc
        joined_cc = " ".join(l.text.strip() for l in clean_cc_lines)
        cleaned_cc = re.sub(r"(?i)\bmob\s*[:.\-]?\s*-91(\d{5})(\d{5})", r"Mob: +91 \1 \2", joined_cc)
        cleaned_cc = re.sub(r"(?i)\bmob\s*[:.\-]?\s*\+?91(\d{5})(\d{5})", r"Mob: +91 \1 \2", cleaned_cc)
        cleaned_cc = re.sub(
            r"\b(1[8O]00[\s\-]?[0-9IlOo|]{2,4}(?:[\s\-]?[0-9IlOo|]{3,6})?)\b",
            lambda mp: mp.group(1).translate(str.maketrans("Il|O", "1110")),
            cleaned_cc,
        )
        val_cc = _clean_after_colon(cleaned_cc, [
            r"for\s*complaints?[.,\s]*feedback\s*and\s*queries\s*contact\s*:?",
            r"consumer\s*care(?:\s*(?:cell|details))?",
            r"customer\s*care(?:\s*(?:executive\s*number|details))?[.,:]?",
        ])
        m_phone = re.search(r"(?<!\d)(?:(?:\+?91[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5}|1800[\s\-]?\d{2,3}[\s\-]?\d{4})(?!\d)", cleaned_cc)
        m_email = re.search(r"(?:e-?mail(?:\s*id)?[\s:\-]*)?([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})", cleaned_cc, re.I)
        cc_meta = field_meta.setdefault("consumer_care", {})
        if m_phone:
            cc_meta["phone"] = m_phone.group(0).strip()
        if m_email:
            cc_meta["email"] = m_email.group(1).strip()

        cc_addr_source = re.sub(r"(?i)\b(?:ingredients?|nutrition(?:al)?\s*info|visit\s*https?|claim\s*details).*$", "", val_cc or cleaned_cc).strip()
        cc_text_no_contact = cc_addr_source
        if m_phone:
            cc_text_no_contact = cc_text_no_contact.replace(m_phone.group(0), " ")
        if m_email:
            cc_text_no_contact = cc_text_no_contact.replace(m_email.group(0), " ")
        cc_text_no_contact = re.sub(
            r"(?i)\b(?:toll\s*free\s*no\.?|tel\.?|phone|cell|mob(?:ile)?|e-?mail(?:\s*id)?|(?:or\s*)?call\s*us\s*(?:at|on)|(?:or\s*)?mail\s*us\s*(?:at|on)|write\s*to\s*(?:us\s*at)?)\b\s*[:.\-]*",
            " ",
            cc_text_no_contact,
        )
        cc_text_no_contact = re.sub(r"\s{2,}", " ", cc_text_no_contact).strip(" ,;:-")
        if cc_text_no_contact and not _looks_like_ocr_garble(cc_text_no_contact):
            cc_name, cc_addr = _split_company_and_address(_space_legal_tokens(cc_text_no_contact))
            if (
                cc_name
                and not _looks_like_ocr_garble(cc_name)
                and "@" not in cc_name
                and not re.search(r"(?:gmail|yahoo|outlook|hotmail|cell:|mail\s*us|call\s*us)", cc_name, re.I)
                and len(re.sub(r"[^A-Za-z]", "", cc_name)) >= 4
            ):
                cc_meta["consumer_care_name"] = cc_name
            if cc_addr and cc_addr != cc_name and len(re.sub(r"[^A-Za-z0-9]", "", cc_addr)) >= 6:
                cc_meta["consumer_care_address"] = cc_addr
            elif PIN_CODE_RE.search(cc_text_no_contact):
                cc_meta["consumer_care_address"] = cc_text_no_contact
        candidates["consumer_care"].append(
            DeclarationOccurrence(
                image_id=ocr_res.image_id,
                side=ocr_res.side,
                bbox=_union_bbox(clean_cc_lines),
                raw_text=joined_cc,
                normalized_value=re.sub(r"\s+", " ", val_cc or cleaned_cc).strip(),
                confidence=_avg_conf(clean_cc_lines),
                line_ids=[l.line_id for l in clean_cc_lines],
            )
        )

    return candidates, field_meta


def _values_are_compatible(field_key: str, v1: str, v2: str, explicit_sides_csv: str = "") -> bool:
    if v1 == v2:
        return True
    s1 = re.sub(r"[^A-Z0-9]", "", v1)
    s2 = re.sub(r"[^A-Z0-9]", "", v2)
    if s1 and s1 == s2:
        return True
    if field_key == "product_name":
        # Only flag cross-side product_name conflict when 2+ sides have explicit Product/Generic/Commodity labels
        explicit_sides = {s for s in explicit_sides_csv.split(",") if s}
        if len(explicit_sides) < 2:
            return True
        return fuzz.token_set_ratio(v1, v2) >= 55 or s1 in s2 or s2 in s1
    if field_key in {"manufacturer_name", "manufacturer_address", "marketed_by", "packer_details", "importer_details", "consumer_care"}:
        if fuzz.token_set_ratio(v1, v2) >= 62 or (s1 and s2 and (s1 in s2 or s2 in s1)):
            return True
        # Two sides are compatible if they share an entity token (>=5 letters) or same 6-digit PIN/phone
        pins1 = set(PIN_CODE_RE.findall(v1))
        pins2 = set(PIN_CODE_RE.findall(v2))
        if pins1 and pins2 and (pins1 & pins2):
            return True
        return False
    if field_key == "batch_lot_number":
        return s1 == s2
    if field_key == "other_declarations":
        return True
    return False


def _refine_product_name_with_back_header(
    prod_decl: ExtractedDeclaration,
    back_header_candidate: str,
) -> ExtractedDeclaration:
    """
    If a FRONT stylized headline has small decorative OCR artifacts (e.g., extra trailing 's'/'F'
    on large script typography) and the BACK plain-text header agrees on >=2 words, cleanly refine
    matching stylized tokens without fabricating unrelated text.
    """
    raw_front = (prod_decl.extracted_value or "").strip()
    if not raw_front or not back_header_candidate:
        return prod_decl
    front_tokens = raw_front.split()
    back_tokens = [re.sub(r"[^A-Za-z0-9]", "", t) for t in back_header_candidate.split() if len(t) >= 3]
    if len(front_tokens) == 1 and len(front_tokens[0]) >= 4:
        ft0 = re.sub(r"[^A-Za-z0-9]", "", front_tokens[0]).lower()
        for bi, bt in enumerate(back_tokens):
            if bt.lower().startswith(ft0) and len(bt) > len(ft0) + 1:
                suffix_phrase = bt if bi + 1 >= len(back_tokens) else f"{bt} {back_tokens[bi + 1]}"
                prod_decl.normalized_value = suffix_phrase.upper()
                prod_decl.meta["cross_side_refined_title"] = suffix_phrase
                return prod_decl
    if len(front_tokens) < 2 or len(back_tokens) < 2:
        return prod_decl

    overlap_cnt = sum(
        1 for ft in front_tokens if any(fuzz.ratio(ft.lower(), bt.lower()) >= 75 for bt in back_tokens)
    )
    if overlap_cnt < 2:
        return prod_decl

    refined_tokens: List[str] = []
    changed = False
    for ft in front_tokens:
        ft_clean = re.sub(r"[^A-Za-z0-9]", "", ft)
        chosen = ft
        for bt in back_tokens:
            if bt.lower() == ft_clean.lower():
                chosen = bt
                break
            # Replace stylized decorative trailing 's'/'F' artifact (e.g. 'Cheelas' -> 'Cheela') or heavily distorted stylized script ('theelaF' -> 'Cheela')
            # NEVER overwrite higher-quality alphabetic tokens like 'Protein' with 'Protcin'
            is_trailing_decor = len(ft_clean) == len(bt) + 1 and ft_clean.lower().startswith(bt.lower()) and ft_clean.lower().endswith(("s", "f"))
            is_script_garble = len(ft_clean) >= 5 and fuzz.ratio(ft_clean.lower(), bt.lower()) >= 78 and ft_clean[-1].isupper() and not bt[-1].isupper()
            if is_trailing_decor or is_script_garble:
                chosen = bt
                changed = True
                break
        if chosen.lower() == "mix":
            chosen = "Mix"
            changed = True
        refined_tokens.append(chosen)

    if changed:
        refined = " ".join(refined_tokens)
        prod_decl.normalized_value = refined.upper()
        prod_decl.meta["cross_side_refined_title"] = refined
    else:
        # Clean capitalization for normalized title display
        prod_decl.normalized_value = raw_front.upper()
    return prod_decl


def infer_product_context_from_ocr(
    per_image_ocr: List[ImageOCRResult],
    current_context: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Classify packaged commodity type (Food vs Cosmetics vs Imported vs Non-Food) directly from
    extracted OCR text. Only auto-updates when context is untouched default ('retail_non_food',
    is_food=False) or flags ambiguity cleanly for review.
    """
    updated = dict(current_context or {})
    full_text = "\n".join(o.raw_full_text or "" for o in per_image_ocr)
    low = full_text.lower()

    food_score = 0
    food_reasons: List[str] = []
    if re.search(r"\b(?:f?ssai|1[0-4]\d{12}|12\d{12})\b", low):
        food_score += 3
        food_reasons.append("FSSAI license identifier")
    if re.search(r"nutrition(?:al)?\s*(?:info(?:rmation)?|facts)|as\s*per\s*100\s*g", low):
        food_score += 3
        food_reasons.append("Nutritional Information table")
    if re.search(r"\bingredients?\b", low):
        food_score += 2
        food_reasons.append("Ingredients list")
    if re.search(r"(?:energy\s*\(?kcal|total\s*carbohydrate|dietary\s*fiber|protein\s*\(?g|saturated\s*fat)", low):
        food_score += 2
        food_reasons.append("Food nutrition macro lines")
    if re.search(r"(?:best\s*before\s*\d+|bestbefore|100%\s*vegan|\bveg(?:etarian)?\b|\borganic\s*ingredients\b)", low):
        food_score += 1
        food_reasons.append("Food/edible shelf-life or dietary cue")
    if re.search(r"\b(?:biscuits?|chips|namkeen|cheela|ragi|atta|noodles|oats|masala|flour|snack|bakery|cereal|rice|pulses)\b", low):
        food_score += 1
        food_reasons.append("Food commodity keywords")

    cosmetic_score = 0
    if re.search(r"\b(?:toilet\s*soap|bath\s*soap|shampoo|toothpaste|hair\s*oil|moisturizer|face\s*wash|deodorant|cosmetic)\b", low):
        cosmetic_score += 3

    cur_cat = str(updated.get("category") or "retail_non_food").lower()
    cur_is_food = bool(updated.get("is_food"))
    cat_meta: Dict[str, Any] = {
        "food_score": food_score,
        "cosmetic_score": cosmetic_score,
        "reasons": food_reasons,
        "category_review_required": False,
        "category_inferred": False,
    }

    if cur_cat in ("retail_non_food", "") or cur_cat not in (
        "biscuits_bakery",
        "chips_snacks",
        "cereals_grains",
        "packaged_drinking_water",
        "edible_oils",
    ):
        if re.search(r"\b(?:packaged\s+drinking\s+water|mineral\s+water|drinking\s+water)\b", low):
            updated["category"] = "packaged_drinking_water"
            updated["is_food"] = True
            cat_meta["category_inferred"] = True
        elif re.search(r"\b(?:edible\s+oil|cooking\s+oil|sunflower\s+oil|mustard\s+oil|groundnut\s+oil|soyabean\s+oil|palm\s+oil|rice\s+bran\s+oil)\b", low):
            updated["category"] = "edible_oils"
            updated["is_food"] = True
            cat_meta["category_inferred"] = True
        elif re.search(r"\b(?:biscuits?|cookies?|rusk|bakery|wafer|marie\s*gold|parle)\b", low):
            updated["category"] = "biscuits_bakery"
            updated["is_food"] = True
            cat_meta["category_inferred"] = True
        elif re.search(r"\b(?:potato\s+chips|chips|namkeen|bhujia|sev|popcorn|extruded\s+snack|kurkure|lays)\b", low):
            updated["category"] = "chips_snacks"
            updated["is_food"] = True
            cat_meta["category_inferred"] = True
        elif re.search(r"\b(?:atta|flour|ragi|cheela|oats|cereal|rice|wheat|grains?|pulses?|dal|suji|besan)\b", low):
            updated["category"] = "cereals_grains"
            updated["is_food"] = True
            cat_meta["category_inferred"] = True
        elif food_score >= 3:
            updated["category"] = "biscuits_bakery"
            updated["is_food"] = True
            cat_meta["category_inferred"] = True
        elif food_score in (1, 2):
            cat_meta["category_review_required"] = True

    return updated, cat_meta


def _retry_contact_number(result: ImageOCRResult, record: ScanImageRecord) -> ImageOCRResult:
    """Re-read compressed digits at the end of a wide contact row, preserving raw OCR."""
    if "contact_row" in result.retry_variants_used or result.applied_rotation_deg or re.search(r"1800[ -]?\d{2,3}[ -]?\d{4}(?!\d)", result.raw_full_text):
        return result
    frame = None
    for index, line in enumerate(result.lines):
        if not line.original_bbox or not re.search(r"(?:customer|consumer)\s*care|call\s*us\s*(?:at|on)", line.text, re.I):
            continue
        x, y, right, bottom = line.original_bbox
        if bottom - y < 40 or right - x < 4 * (bottom - y):
            continue
        from fastapi import HTTPException
        import cv2
        import numpy as np
        from app.services.storage_service import resolve_stored_path
        from app.services.ocr_service import _run_rapid_paddle_ocr

        try:
            is_call = bool(re.search(r'call\s*us', line.text, re.I))
            crop_id = f"{record.sha256}:{x},{y},{right},{bottom}:{is_call}"
            previous = result.ocr_engine_capabilities.get("empty_contact_crops", [])
            if crop_id in previous:
                continue
            if frame is None:
                raw = resolve_stored_path(record.raw_rel_path).read_bytes()
                frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                return result
            w, h = right-x, bottom-y
            if re.search(r"call\s*us", line.text, re.I):
                regions = [(frame[max(y,0):bottom, max(0,x):right+int(w*.05)], 1.)]
            else:
                regions = [(frame[max(y,0):bottom, max(0,x+int(.70*w)):right], 1.65),
                           (frame[max(0,int(y-.6*h)):bottom+int(.2*h), max(0,x+int(.65*w)):right+int(.05*w)],1.65)]
            for strip, scale in regions:
                if not strip.size:
                    continue
                widened = cv2.resize(strip, None, fx=scale, fy=1)
                _, rows, _, _ = _run_rapid_paddle_ocr(widened, result.image_id, result.side, use_cls=False)
                hits = [r for r in rows if re.fullmatch(r"1800[ -]?\d{2,3}[ -]?\d{4}", r.text.strip())]
                if len(hits) == 1:
                    break
            else:
                # Both variants ran. Never suppress retries after execution errors.
                result.ocr_engine_capabilities["empty_contact_crops"] = [*previous, crop_id]
                continue
        except (HTTPException, OSError, RuntimeError, cv2.error):
            return result
        if len(hits) == 1:
            lines = list(result.lines)
            lines[index] = line.model_copy(update={
                "text": f"{line.text} {hits[0].text}",
                "confidence": min(line.confidence, hits[0].confidence),
            })
            return result.model_copy(update={"lines": lines})
        break
    return result


def consolidate_declarations_across_sides(
    per_image_ocr: List[ImageOCRResult],
    image_records: List[ScanImageRecord],
) -> Dict[str, ExtractedDeclaration]:
    """
    Combine extracted declarations from all uploaded packaging sides into ONE product record.
    Consolidates matching repeated declarations across sides and flags differing values as conflicts.
    """
    img_quality_map = {rec.image_id: rec.quality.readability_status for rec in image_records}
    merged_candidates: Dict[str, List[DeclarationOccurrence]] = {k: [] for k, _ in FIELD_CATALOG}
    merged_meta: Dict[str, Dict[str, str]] = {}

    records = {r.image_id: r for r in image_records}
    for ocr_res in per_image_ocr:
        if ocr_res.image_id in records:
            ocr_res = _retry_contact_number(ocr_res, records[ocr_res.image_id])
        cands, meta = _extract_candidates_from_image(ocr_res)
        for k, occ_list in cands.items():
            merged_candidates[k].extend(occ_list)
        for mk, mv in meta.items():
            merged_meta.setdefault(mk, {}).update(mv)

    consolidated: Dict[str, ExtractedDeclaration] = {}
    extracted_ts = datetime.now(timezone.utc)
    all_poor = bool(img_quality_map) and all(s == ReadabilityStatus.POOR for s in img_quality_map.values())
    any_poor = any(s == ReadabilityStatus.POOR for s in img_quality_map.values())
    all_empty_ocr = bool(per_image_ocr) and all((o.word_count or 0) == 0 for o in per_image_ocr)
    uploaded_sides_cnt = len({rec.side for rec in image_records})

    for field_key, label in FIELD_CATALOG:
        occs = merged_candidates[field_key]
        if not occs:
            missing_status = FieldExtractionStatus.UNREADABLE if (all_poor or all_empty_ocr) else FieldExtractionStatus.NOT_FOUND
            if all_poor or all_empty_ocr:
                missing_r1 = R1DeclarationStatus.UNREADABLE
            elif any_poor or uploaded_sides_cnt < 2:
                missing_r1 = R1DeclarationStatus.EVIDENCE_INSUFFICIENT
            else:
                missing_r1 = R1DeclarationStatus.NOT_DETECTED
            consolidated[field_key] = ExtractedDeclaration(
                field_key=field_key,
                label=label,
                status=missing_status,
                r1_status=missing_r1,
                extraction_method="local_ocr_quality_gated" if (all_poor or all_empty_ocr) else "local_ocr_rule_parser",
                extracted_at=extracted_ts,
                review_reason=(
                    "OCR extracted zero readable text lines across uploaded images; manual review required."
                    if all_empty_ocr
                    else (
                        "Field not extracted because all uploaded package images have POOR readability."
                        if all_poor
                        else (
                            "Not detected in available OCR; note that one or more surfaces have POOR readability."
                            if any_poor
                            else None
                        )
                    )
                ),
            )
            continue

        occs_sorted = sorted(
            occs,
            key=lambda o: (
                int(field_key == "manufacturer_name" and bool(re.search(
                    r"mfg.*mkt.*by.*(?:ltd|limited)\.?$", o.raw_text, re.I))),
                1 if (field_key == "manufacturer_address" and PIN_CODE_RE.search(o.normalized_value)) else 0,
                (
                    2
                    if (
                        field_key == "product_name"
                        and re.search(r"product\s*name|generic\s*name|common\s*name", o.raw_text, re.I)
                    )
                    else 0
                    if (
                        field_key == "product_name"
                        and re.fullmatch(r"(?:ayurvedic\s*medicine|multigrain\s*cereal|proprietary\s*food)", o.normalized_value.strip(), re.I)
                    )
                    else 1
                ),
                int(field_key == "product_name" and o.side.value == "front"
                    and len(o.line_ids) >= 2 and o.confidence >= 85
                    and any(other.side.value != "front" and
                            len(set(o.normalized_value.split()) & set(other.normalized_value.split())) >= 2
                            for other in occs)),
                o.confidence,
            ),
            reverse=True,
        )
        for occ in occs_sorted:
            if not occ.original_bbox:
                matching_lines = [
                    ln
                    for img_ocr in per_image_ocr
                    if img_ocr.image_id == occ.image_id
                    for ln in img_ocr.lines
                    if ln.line_id in occ.line_ids
                ]
                occ.original_bbox = _union_original_bbox(matching_lines) or occ.bbox

        primary = occs_sorted[0]

        distinct_groups: List[DeclarationOccurrence] = []
        explicit_csv = merged_meta.get(field_key, {}).get("explicit_label_sides", "")
        for occ in occs_sorted:
            if not any(_values_are_compatible(field_key, occ.normalized_value, g.normalized_value, explicit_csv) for g in distinct_groups):
                distinct_groups.append(occ)

        has_conflict = len(distinct_groups) > 1
        conflict_details = None
        if has_conflict:
            parts = [f"{g.side.value}: '{g.normalized_value}'" for g in distinct_groups]
            conflict_details = f"Conflicting values across package sides: {', '.join(parts)}"

        primary_quality = img_quality_map.get(primary.image_id, ReadabilityStatus.FAIR)
        is_uncertain_stamp = (
            field_key == "mfg_pack_date"
            and merged_meta.get("mfg_pack_date", {}).get("stamped_punctuation_uncertain") == "YES"
        )
        if has_conflict:
            status = FieldExtractionStatus.CONFLICT_DETECTED
            review_reason = conflict_details
        elif primary_quality == ReadabilityStatus.POOR and primary.confidence < 45.0:
            status = FieldExtractionStatus.UNREADABLE
            review_reason = f"Source image ({primary.side.value}) quality is POOR and OCR confidence is {primary.confidence:.1f}%."
        elif primary.confidence < settings.OCR_LOW_CONFIDENCE_THRESHOLD or primary_quality == ReadabilityStatus.POOR or is_uncertain_stamp:
            status = FieldExtractionStatus.NEEDS_MANUAL_REVIEW
            reason_bits = []
            if primary.confidence < settings.OCR_LOW_CONFIDENCE_THRESHOLD:
                reason_bits.append(f"OCR confidence {primary.confidence:.1f}% is below {settings.OCR_LOW_CONFIDENCE_THRESHOLD:.0f}% target")
            if is_uncertain_stamp:
                reason_bits.append("dot-matrix stamped date separators require visual confirmation")
            if primary_quality == ReadabilityStatus.POOR:
                reason_bits.append("source image quality is POOR")
            review_reason = f"REVIEW REQUIRED: {' and '.join(reason_bits)} ({primary.side.value} side)."
        else:
            status = FieldExtractionStatus.EXTRACTED
            review_reason = None

        extracted_display = (
            " | ".join(dict.fromkeys(o.raw_text for o in occs_sorted))
            if field_key == "other_declarations"
            else primary.raw_text
        )

        if has_conflict:
            r1_st = R1DeclarationStatus.CONFLICT
        elif status == FieldExtractionStatus.UNREADABLE:
            r1_st = R1DeclarationStatus.UNREADABLE
        elif status == FieldExtractionStatus.NEEDS_MANUAL_REVIEW:
            r1_st = R1DeclarationStatus.MANUAL_CHECK
        else:
            r1_st = R1DeclarationStatus.DETECTED

        f_meta = dict(merged_meta.get(field_key, {}))
        f_subfields: Dict[str, str] = {}
        if field_key == "packer_details":
            for sk in ("packer_name", "packer_address", "pin_detected"):
                if f_meta.get(sk):
                    f_subfields[sk] = f_meta[sk]
        elif field_key == "consumer_care":
            for sk, tk in (
                ("consumer_care_name", "consumer_care_name"),
                ("consumer_care_address", "consumer_care_address"),
                ("phone", "consumer_care_phone"),
                ("email", "consumer_care_email"),
            ):
                if f_meta.get(sk):
                    f_subfields[tk] = f_meta[sk]
        elif field_key == "manufacturer_address" and f_meta.get("pin_detected"):
            f_subfields["pin_code"] = f_meta["pin_detected"]
        elif field_key == "mrp" and f_meta.get("inclusive_of_all_taxes"):
            f_subfields["inclusive_of_all_taxes"] = f_meta["inclusive_of_all_taxes"]
        elif field_key == "best_before_expiry":
            for sk in ("declaration_type", "duration_value", "duration_unit", "reference_event", "derived_expiry_date"):
                if f_meta.get(sk):
                    f_subfields[sk] = f_meta[sk]

        consolidated[field_key] = ExtractedDeclaration(
            field_key=field_key,
            label=label,
            status=status,
            r1_status=r1_st,
            extraction_method="local_ocr_rule_parser",
            extracted_at=extracted_ts,
            extracted_value=extracted_display,
            normalized_value=primary.normalized_value,
            confidence=primary.confidence,
            primary_image_id=primary.image_id,
            primary_side=primary.side,
            primary_bbox=primary.bbox,
            primary_original_bbox=primary.original_bbox,
            has_conflict=has_conflict,
            conflict_details=conflict_details,
            review_reason=review_reason,
            occurrences=occs_sorted,
            meta=f_meta,
            subfields=f_subfields,
        )

    # Cross-side refinement: align stylized Front product title against clear Back title header when overlapping
    back_hdr = merged_meta.get("product_name", {}).get("back_header_candidate", "")
    if back_hdr and consolidated.get("product_name") and consolidated["product_name"].extracted_value:
        consolidated["product_name"] = _refine_product_name_with_back_header(consolidated["product_name"], back_hdr)

    # A clipped first letter at the company line may be corroborated by
    # a complete standalone word repeated on another side of the same pack.
    party = consolidated.get("manufacturer_name")
    if party and party.normalized_value and not party.has_conflict:
        marketer = consolidated.get("marketed_by")
        # Keep the legacy candidate visible, but never accept a marketer-only
        # row as independent proof of who manufactured the product.
        if marketer and any(
            m.image_id == party.primary_image_id and set(m.line_ids).intersection(party.occurrences[0].line_ids)
            and not re.search(r"\b(?:manufactured|mfgd?|mfd|manufacturer)\b", m.raw_text, re.I)
            for m in marketer.occurrences
        ):
            party.meta["role_evidence"] = "MARKETER_ONLY"
            party.status = FieldExtractionStatus.NEEDS_MANUAL_REVIEW
            party.r1_status = R1DeclarationStatus.MANUAL_CHECK
            party.review_reason = "Only a marketer is linked to this row. Verify the manufacturer separately."
        tokens = party.normalized_value.split()
        if (len(tokens) >= 3 and len(tokens[0]) >= 4 and
                re.search(r"\b(?:LTD|LIMITED)\b", party.normalized_value, re.I)):
            words = {line.text.strip().upper() for result in per_image_ocr
                     if result.image_id != party.primary_image_id for line in result.lines
                     if line.confidence >= 90 and line.text.strip().isalpha()}
            candidates = [w for w in words if w[1:] == tokens[0].upper()]
            if len(candidates) == 1 and tokens[0].upper() not in words:
                word = candidates[0]
                refs = [(res.image_id, line.line_id) for res in per_image_ocr for line in res.lines
                        if line.text.strip().upper().split("-")[0] == word and line.confidence >= 70]
                if len({i for i, _ in refs}) >= 2:
                    party.normalized_value = " ".join([word] + tokens[1:])
                    party.meta["cross_side_word_sources"] = str(refs)
                    party.status = FieldExtractionStatus.NEEDS_MANUAL_REVIEW
                    party.r1_status = R1DeclarationStatus.MANUAL_CHECK
                    party.review_reason = "Verify possible clipped initial against the company row and repeated word."
    # Structured Best Before derived expiry calculation (explicitly labeled as calculated, never fabricated as printed text)
    bb_decl = consolidated.get("best_before_expiry")
    mfg_decl = consolidated.get("mfg_pack_date")
    if bb_decl and mfg_decl:
        dur_str = bb_decl.meta.get("duration_value")
        dur_unit = bb_decl.meta.get("duration_unit", "")
        ref_iso = mfg_decl.meta.get("iso_date")
        if dur_str and dur_str.isdigit() and dur_unit.startswith("month") and ref_iso:
            derived = _add_months_to_iso(ref_iso, int(dur_str))
            if derived:
                bb_decl.meta["derived_expiry_date"] = derived
                bb_decl.meta["derived_expiry_note"] = (
                    f"Calculated Estimate: {derived} ({dur_str} {dur_unit} from declared Mfg Date {mfg_decl.normalized_value}; verify stamped date visually)"
                )

    return consolidated
