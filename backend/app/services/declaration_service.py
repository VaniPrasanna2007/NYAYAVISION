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
)

FIELD_CATALOG: List[Tuple[str, str]] = [
    ("product_name", "Product / Generic Name"),
    ("manufacturer_name", "Manufacturer Name"),
    ("manufacturer_address", "Manufacturer Address"),
    ("packer_details", "Packer Details"),
    ("importer_details", "Importer Details"),
    ("net_quantity", "Net Quantity"),
    ("mrp", "Maximum Retail Price (MRP)"),
    ("unit_sale_price", "Unit Sale Price"),
    ("mfg_pack_date", "Month & Year of Manufacture / Packing"),
    ("best_before_expiry", "Best Before / Use By / Expiry"),
    ("import_details", "Import Details"),
    ("consumer_care", "Consumer Care Details"),
    ("country_of_origin", "Country of Origin"),
    ("other_declarations", "Other Mandatory / Statutory Declarations"),
]

STOP_ANCHOR_RE = re.compile(
    r"\b(mrp|max\.?\s*retail|net\s*(wt|weight|qty|quantity|vol|volume)|"
    r"mfd|pkd|mfg|manufactured\s*by|packed\s*by|imported\s*by|marketed\s*by|"
    r"best\s*before|use\s*by|exp|expiry|country\s*of\s*origin|made\s*in|"
    r"consumer\s*care|customer\s*care|unit\s*sale\s*price|batch|lot|fssai)\b",
    re.I,
)

NON_PRODUCT_HEADER_RE = re.compile(
    r"(nutrition(?:al)?\s*info(?:rmation)?|nutrition\s*facts|ingredients|"
    r"allergen|serving\s*size|servings\s*per\s*pack|energy\s*\(?kcal|"
    r"macronutrients|storage\s*instructions|directions\s*for\s*use)",
    re.I,
)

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
    return round(sum(l.confidence for l in lines) / len(lines), 2) if lines else 0.0


def _clean_after_colon(text: str, anchor_patterns: List[str]) -> str:
    cleaned = text
    for pat in anchor_patterns:
        cleaned = re.sub(pat, "", cleaned, flags=re.I)
    cleaned = re.sub(r"^[\s:\-\–\—\|]+", "", cleaned).strip()
    return cleaned


def _collect_multiline_after_anchor(
    lines: List[OCRLineBlock],
    start_idx: int,
    max_extra_lines: int = 2,
    stop_on_pin: bool = True,
) -> Tuple[List[OCRLineBlock], str]:
    collected = [lines[start_idx]]
    for offset in range(1, max_extra_lines + 1):
        idx = start_idx + offset
        if idx >= len(lines):
            break
        nxt = lines[idx].text.strip()
        if not nxt:
            break
        if STOP_ANCHOR_RE.search(nxt) and offset >= 1:
            break
        collected.append(lines[idx])
        if stop_on_pin and re.search(r"\b[1-9]\d{5}\b", nxt):
            break
    return collected, " ".join(l.text.strip() for l in collected)


def _normalize_mrp(raw: str) -> Optional[Tuple[str, bool]]:
    m = re.search(
        r"(?:mrp|max\.?\s*retail\s*price)[^0-9₹r]*?(?:rs\.?|inr|₹)?\s*([0-9]+(?:\.[0-9]{1,2})?)",
        raw,
        re.I,
    )
    if not m:
        m = re.search(r"(?:₹|rs\.?|inr)\s*([0-9]+(?:\.[0-9]{1,2})?)", raw, re.I)
    if not m:
        return None
    val = f"{float(m.group(1)):.2f}"
    has_tax_clause = bool(re.search(r"incl(?:usive|\.)?\s*of\s*all\s*tax", raw, re.I))
    return f"INR {val}", has_tax_clause


def _normalize_net_qty(raw: str) -> Optional[str]:
    m = re.search(
        r"([0-9]+(?:\.[0-9]+)?)\s*(kg|g|gm|gms|grms|grams?|mg|ml|l|ltr|litres?|liters?|cm|m|pcs|nos|units?|pairs?|sets?|n)\b",
        raw,
        re.I,
    )
    if not m:
        return None
    num = m.group(1)
    unit = m.group(2).lower()
    unit_map = {
        "gm": "g", "gms": "g", "grms": "g", "gram": "g", "grams": "g",
        "ltr": "l", "litre": "l", "litres": "l", "liter": "l", "liters": "l",
        "pcs": "units", "nos": "units", "unit": "units", "n": "units",
        "pair": "pairs", "set": "sets",
    }
    norm_unit = unit_map.get(unit, unit)
    return f"{float(num):g} {norm_unit}"


def _normalize_month_year(raw: str) -> Optional[str]:
    # Numeric DD/MM/YYYY or MM/YYYY or MM-YY
    m_my = re.search(r"\b(0?[1-9]|1[0-2])\s*[/\-]\s*(20\d{2})\b", raw)
    if m_my:
        return f"{int(m_my.group(2)):04d}-{int(m_my.group(1)):02d}"
    m_ym = re.search(r"\b(20\d{2})\s*[/\-]\s*(0?[1-9]|1[0-2])\b", raw)
    if m_ym:
        return f"{int(m_ym.group(1)):04d}-{int(m_ym.group(2)):02d}"
    m_txt = re.search(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
        r"aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*[\-,/\s']*(20\d{2})\b",
        raw,
        re.I,
    )
    if m_txt:
        mon = MONTH_MAP[m_txt.group(1).lower()]
        return f"{m_txt.group(2)}-{mon}"
    return None


def _normalize_country(raw: str) -> Optional[str]:
    cleaned = _clean_after_colon(raw, [r"country\s*of\s*origin", r"made\s*in", r"product\s*of"])
    cleaned = re.sub(r"[^A-Za-z\s]", " ", cleaned).strip()
    if not cleaned:
        return None
    words = cleaned.split()[:3]
    return " ".join(words).upper()


def _extract_candidates_from_image(
    ocr_res: ImageOCRResult,
) -> Tuple[Dict[str, List[DeclarationOccurrence]], Dict[str, Dict[str, str]]]:
    candidates: Dict[str, List[DeclarationOccurrence]] = {k: [] for k, _ in FIELD_CATALOG}
    field_meta: Dict[str, Dict[str, str]] = {}
    lines = ocr_res.lines

    for idx, line in enumerate(lines):
        txt = line.text.strip()
        if not txt:
            continue

        # 1. Product / Generic Name
        if re.search(r"\b(product\s*name|generic\s*name|commodity)\b", txt, re.I) or (
            idx == 0
            and len(txt) >= 4
            and not STOP_ANCHOR_RE.search(txt)
            and not NON_PRODUCT_HEADER_RE.search(txt)
        ):
            val = _clean_after_colon(txt, [r"product\s*name", r"generic\s*name", r"commodity"])
            if len(val) >= 3:
                candidates["product_name"].append(
                    DeclarationOccurrence(
                        image_id=ocr_res.image_id,
                        side=ocr_res.side,
                        bbox=line.bbox,
                        raw_text=txt,
                        normalized_value=val.upper(),
                        confidence=line.confidence,
                        line_ids=[line.line_id],
                    )
                )

        # 2 & 3. Manufacturer Name & Address
        if re.search(r"\b(manufactured\s*by|mfgd\.?\s*by|mfd\.?\s*by|manufacturer)\b", txt, re.I) or (
            fuzz.partial_ratio("manufactured by", txt.lower()) >= 86
        ):
            grp, joined = _collect_multiline_after_anchor(lines, idx, max_extra_lines=3, stop_on_pin=True)
            val = _clean_after_colon(joined, [r"manufactured\s*by", r"mfgd\.?\s*by", r"mfd\.?\s*by", r"manufacturer"])
            if val:
                first_line_name = _clean_after_colon(
                    txt, [r"manufactured\s*by", r"mfgd\.?\s*by", r"mfd\.?\s*by", r"manufacturer"]
                ).split(",")[0].strip()
                if first_line_name:
                    candidates["manufacturer_name"].append(
                        DeclarationOccurrence(
                            image_id=ocr_res.image_id,
                            side=ocr_res.side,
                            bbox=line.bbox,
                            raw_text=txt,
                            normalized_value=first_line_name.upper(),
                            confidence=line.confidence,
                            line_ids=[line.line_id],
                        )
                    )
                candidates["manufacturer_address"].append(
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
                pin_match = re.search(r"\b([1-9]\d{5})\b", joined)
                field_meta.setdefault("manufacturer_address", {})["pin_detected"] = (
                    pin_match.group(1) if pin_match else "NO"
                )

        # 4. Packer Details
        if re.search(r"\b(packed\s*by|pkd\.?\s*by|packer)\b", txt, re.I):
            grp, joined = _collect_multiline_after_anchor(lines, idx, max_extra_lines=2)
            val = _clean_after_colon(joined, [r"packed\s*by", r"pkd\.?\s*by", r"packer"])
            if val:
                candidates["packer_details"].append(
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

        # 5 & 11. Importer Details & Import Details
        if re.search(r"\b(imported\s*by|importer)\b", txt, re.I):
            grp, joined = _collect_multiline_after_anchor(lines, idx, max_extra_lines=2)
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

        # 6. Net Quantity
        if re.search(r"\b(net\s*(?:wt|weight|qty|quantity|vol|volume|contents?)|contents?)\b", txt, re.I):
            nq = _normalize_net_qty(txt)
            if not nq and idx + 1 < len(lines):
                nq = _normalize_net_qty(txt + " " + lines[idx + 1].text)
            if nq:
                candidates["net_quantity"].append(
                    DeclarationOccurrence(
                        image_id=ocr_res.image_id,
                        side=ocr_res.side,
                        bbox=line.bbox,
                        raw_text=txt,
                        normalized_value=nq,
                        confidence=line.confidence,
                        line_ids=[line.line_id],
                    )
                )
                if re.search(r"\b(when\s*packed|approx\.?)\b", txt, re.I):
                    field_meta.setdefault("net_quantity", {})["prohibited_qualifier"] = "YES"

        # 7. MRP
        if re.search(r"\b(m\.?r\.?p\.?|max\.?\s*retail\s*price|retail\s*sale\s*price)\b", txt, re.I) or "₹" in txt:
            # Exclude unit sale price line from MRP
            if not re.search(r"\b(unit\s*sale\s*price|per\s*(?:g|kg|ml|l|unit|pc))\b", txt, re.I):
                grp, joined = _collect_multiline_after_anchor(lines, idx, max_extra_lines=1, stop_on_pin=False)
                mrp_res = _normalize_mrp(joined) or _normalize_mrp(txt)
                if mrp_res:
                    norm_mrp, has_tax = mrp_res
                    candidates["mrp"].append(
                        DeclarationOccurrence(
                            image_id=ocr_res.image_id,
                            side=ocr_res.side,
                            bbox=_union_bbox(grp if len(grp) > 1 and has_tax else [line]),
                            raw_text=joined if has_tax else txt,
                            normalized_value=norm_mrp,
                            confidence=line.confidence,
                            line_ids=[line.line_id],
                        )
                    )
                    field_meta.setdefault("mrp", {})["inclusive_of_all_taxes"] = "YES" if has_tax else "NO"

        # 8. Unit Sale Price
        if re.search(r"\b(unit\s*sale\s*price|usp)\b", txt, re.I) or re.search(
            r"(?:₹|rs\.?|inr)\s*[0-9]+(?:\.[0-9]{1,2})?\s*(?:/|per)\s*(?:g|kg|ml|l|cm|m|unit|pc|number)\b",
            txt,
            re.I,
        ):
            m_usp = re.search(
                r"(?:₹|rs\.?|inr)\s*([0-9]+(?:\.[0-9]{1,2})?)\s*(?:/|per)\s*(g|kg|ml|l|cm|m|unit|pc|number)",
                txt,
                re.I,
            )
            norm_usp = f"INR {float(m_usp.group(1)):.2f} per {m_usp.group(2).lower()}" if m_usp else txt.upper()
            candidates["unit_sale_price"].append(
                DeclarationOccurrence(
                    image_id=ocr_res.image_id,
                    side=ocr_res.side,
                    bbox=line.bbox,
                    raw_text=txt,
                    normalized_value=norm_usp,
                    confidence=line.confidence,
                    line_ids=[line.line_id],
                )
            )

        # 9. Mfg / Pack Date (ignore company prefix lines like "Mfd. By:" unless a date is on the same line)
        is_party_by_line = bool(re.search(r"\b(mfd|pkd|mfgd|manufactured|packed)\.?\s*by\b", txt, re.I))
        if re.search(r"\b(mfd|pkd|mfg\.?\s*date|date\s*of\s*mfg|manufactured\s*on|packed\s*on)\b", txt, re.I) and (
            not is_party_by_line or _normalize_month_year(txt) is not None
        ):
            d_norm = _normalize_month_year(txt)
            if not d_norm and idx + 1 < len(lines):
                d_norm = _normalize_month_year(lines[idx + 1].text)
            candidates["mfg_pack_date"].append(
                DeclarationOccurrence(
                    image_id=ocr_res.image_id,
                    side=ocr_res.side,
                    bbox=line.bbox,
                    raw_text=txt,
                    normalized_value=d_norm or txt.upper(),
                    confidence=line.confidence,
                    line_ids=[line.line_id],
                )
            )

        # 10. Best Before / Use By / Expiry (supports dates and shelf-life durations like "Best before 5 months from manufacture")
        if re.search(r"\b(best\s*before|use\s*by|exp(?:iry)?\.?\s*date|exp\.?)(?=\b|\d|$)", txt, re.I):
            d_norm = _normalize_month_year(txt)
            grp = [line]
            joined_txt = txt
            if not d_norm and idx + 1 < len(lines):
                nxt_txt = lines[idx + 1].text.strip()
                nxt_date = _normalize_month_year(nxt_txt)
                if nxt_date:
                    d_norm = nxt_date
                    grp = [line, lines[idx + 1]]
                    joined_txt = f"{txt} {nxt_txt}"
                elif nxt_txt and not STOP_ANCHOR_RE.search(nxt_txt) and re.search(
                    r"(from\s*(?:manufacture|mfg|packing|pkd|date)|months?|days?|years?)",
                    nxt_txt,
                    re.I,
                ):
                    grp = [line, lines[idx + 1]]
                    joined_txt = f"{txt} {nxt_txt}"
            candidates["best_before_expiry"].append(
                DeclarationOccurrence(
                    image_id=ocr_res.image_id,
                    side=ocr_res.side,
                    bbox=_union_bbox(grp),
                    raw_text=joined_txt,
                    normalized_value=d_norm or re.sub(r"\s+", " ", joined_txt).upper(),
                    confidence=_avg_conf(grp),
                    line_ids=[l.line_id for l in grp],
                )
            )

        # 12. Consumer Care
        if re.search(r"\b(consumer\s*care|customer\s*care|toll\s*free|complaints?)\b", txt, re.I) or re.search(
            r"[\w\.\-]+@[\w\.\-]+\.\w+", txt
        ):
            grp, joined = _collect_multiline_after_anchor(lines, idx, max_extra_lines=2, stop_on_pin=False)
            val = _clean_after_colon(joined, [r"consumer\s*care(?:\s*details)?", r"customer\s*care(?:\s*details)?"])
            if val:
                candidates["consumer_care"].append(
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

        # 13. Country of Origin
        if re.search(r"\b(country\s*of\s*origin|made\s*in|product\s*of)\b", txt, re.I):
            coo = _normalize_country(txt)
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

        # 14. Other Statutory / Batch / FSSAI Declarations
        if re.search(r"\b(batch\s*no|lot\s*no|fssai|lic\.?\s*no|marketed\s*by)\b", txt, re.I):
            candidates["other_declarations"].append(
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

    return candidates, field_meta


def _values_are_compatible(field_key: str, v1: str, v2: str) -> bool:
    if v1 == v2:
        return True
    if field_key in {"product_name", "manufacturer_name", "manufacturer_address", "packer_details", "importer_details", "consumer_care"}:
        return fuzz.token_set_ratio(v1, v2) >= 82
    if field_key == "other_declarations":
        return True  # multiple distinct supplementary declarations are complementary, not conflicts
    return False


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

    for ocr_res in per_image_ocr:
        cands, meta = _extract_candidates_from_image(ocr_res)
        for k, occ_list in cands.items():
            merged_candidates[k].extend(occ_list)
        for mk, mv in meta.items():
            merged_meta.setdefault(mk, {}).update(mv)

    consolidated: Dict[str, ExtractedDeclaration] = {}
    for field_key, label in FIELD_CATALOG:
        occs = merged_candidates[field_key]
        if not occs:
            # Check if any uploaded image was POOR quality -> uncertain rather than cleanly NOT_FOUND
            any_poor = any(s == ReadabilityStatus.POOR for s in img_quality_map.values())
            consolidated[field_key] = ExtractedDeclaration(
                field_key=field_key,
                label=label,
                status=FieldExtractionStatus.NEEDS_MANUAL_REVIEW if any_poor else FieldExtractionStatus.NOT_FOUND,
                review_reason=(
                    "Field not extracted and at least one package image has POOR readability."
                    if any_poor
                    else None
                ),
            )
            continue

        # Deduplicate identical occurrence texts on same image, preserve multi-side occurrences
        occs_sorted = sorted(occs, key=lambda o: o.confidence, reverse=True)
        for occ in occs_sorted:
            if not occ.original_bbox:
                # fallback lookup by line_ids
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
        for occ in occs_sorted:
            if not any(_values_are_compatible(field_key, occ.normalized_value, g.normalized_value) for g in distinct_groups):
                distinct_groups.append(occ)

        has_conflict = len(distinct_groups) > 1
        conflict_details = None
        if has_conflict:
            parts = [f"{g.side.value}: '{g.normalized_value}'" for g in distinct_groups]
            conflict_details = f"Conflicting values across package sides: {', '.join(parts)}"

        primary_quality = img_quality_map.get(primary.image_id, ReadabilityStatus.FAIR)
        if has_conflict:
            status = FieldExtractionStatus.CONFLICT_DETECTED
            review_reason = conflict_details
        elif primary_quality == ReadabilityStatus.POOR and primary.confidence < 45.0:
            status = FieldExtractionStatus.UNREADABLE
            review_reason = f"Source image ({primary.side.value}) quality is POOR and OCR confidence is {primary.confidence:.1f}%."
        elif primary.confidence < settings.OCR_LOW_CONFIDENCE_THRESHOLD or primary_quality == ReadabilityStatus.POOR:
            status = FieldExtractionStatus.NEEDS_MANUAL_REVIEW
            review_reason = (
                f"Low OCR confidence ({primary.confidence:.1f}%) or poor source image quality on {primary.side.value} side."
            )
        else:
            status = FieldExtractionStatus.EXTRACTED
            review_reason = None

        extracted_display = (
            " | ".join(dict.fromkeys(o.raw_text for o in occs_sorted))
            if field_key == "other_declarations"
            else primary.raw_text
        )

        consolidated[field_key] = ExtractedDeclaration(
            field_key=field_key,
            label=label,
            status=status,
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
            meta=merged_meta.get(field_key, {}),
        )

    return consolidated
