"""Uncached price verification on top of immutable OCR outputs."""
import re
from decimal import Decimal

import cv2
import numpy as np
from fastapi import HTTPException

from app.schemas.ocr import FieldExtractionStatus, R1DeclarationStatus
from app.services import storage_service
from app.services.declaration_service import consolidate_declarations_across_sides as extract
from app.services.ocr_service import _run_rapid_paddle_ocr


def _read_currency(record, row):
    # A rupee glyph can resemble a leading numeral. Re-read the original row.
    x, y, r, b = row.original_bbox
    pad = max(4, (b-y)//10)
    try:
        data = storage_service.resolve_stored_path(record.raw_rel_path).read_bytes()
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            return None
        crop = frame[max(0,y-pad):b+pad, max(0,x-pad):r+pad]
        if crop.size:
            _, rows, _, _ = _run_rapid_paddle_ocr(crop,record.image_id,record.side,use_cls=False)
            hits = [l for l in rows if re.fullmatch(r"(?:R[s.]?|INR|\u20b9)\s*\d+(?:\.\d{1,2})?",l.text,re.I)]
            if len(hits)==1:
                return hits[0]
    except (HTTPException,OSError,RuntimeError,cv2.error):
        return None


def consolidate_declarations_across_sides(per_image_ocr, image_records):
    fields = extract(per_image_ocr, image_records)
    price = fields["mrp"]
    if price.has_conflict:
        return fields
    records = {r.image_id:r for r in image_records}
    for result in per_image_ocr:
        rec = records.get(result.image_id)
        if not rec or rec.quality.retake_required:
            continue
        for line in result.lines:
            if not re.search(r"\bMRP\b", line.text, re.I):
                continue
            x,y,r,b = line.bbox
            if not price.normalized_value and b-y > 2*(r-x) and re.search(r"\bRs\b",line.text,re.I):
                # Vertical print can be many rows apart in page reading order.
                aligned = [v for v in result.lines if re.fullmatch(r"[1-9]\d{0,4}(?:\.\d{1,2})?",v.text)
                           and 0 <= v.bbox[1]-b <= max(12,r-x)
                           and x <= (v.bbox[0]+v.bbox[2])/2 <= r]
                if len(aligned)!=1:
                    continue
                candidate = aligned[0]
                # Keep the actual OCR line IDs and let the parser union their boxes.
                lines = [v for v in result.lines if v is not candidate]
                lines.insert(lines.index(line)+1,candidate)
                revised = extract([result.model_copy(update={"lines":lines})],[rec])["mrp"]
                if revised.normalized_value == f"INR {Decimal(candidate.text):.2f}":
                    fields["mrp"] = revised
                    return fields
            if not (price.primary_image_id==result.image_id and line.original_bbox and
                    re.search(r"MRP[.:\s]+\d{3,}\s*/-",line.text,re.I)):
                continue
            unit = re.fullmatch(r"INR ([\d.]+) per (g|ml|kg|l)",fields["unit_sale_price"].normalized_value or "",re.I)
            qty = re.fullmatch(r"([\d.]+) (g|ml|kg|l)",fields["net_quantity"].normalized_value or "",re.I)
            if not unit or not qty or unit[2].lower()!=qty[2].lower():
                continue
            total = Decimal(unit[1])*Decimal(qty[1])
            if price.normalized_value == f"INR {total:.2f}":
                continue
            # Arithmetic only corroborates an independent reading. Never synthesize an amount.
            alt = _read_currency(rec,line)
            if alt and Decimal(re.search(r"\d+(?:\.\d+)?",alt.text)[0])==total:
                replacement = line.model_copy(update={"text":f"MRP: {alt.text}", "confidence":min(alt.confidence,line.confidence)})
                rows = [replacement if l is line else l for l in result.lines]
                revised = extract([result.model_copy(update={"lines":rows})],[rec])["mrp"]
                if revised.normalized_value == f"INR {total:.2f}":
                    revised.meta["original_price_row"] = line.text
                    revised.meta["currency_crop"] = alt.text
                    fields["mrp"] = price = revised
            price.status = FieldExtractionStatus.NEEDS_MANUAL_REVIEW
            price.r1_status = R1DeclarationStatus.MANUAL_CHECK
            price.review_reason = "Check the currency glyph and amount against the printed price row."
            return fields
    return fields
