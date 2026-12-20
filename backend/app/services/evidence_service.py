from datetime import datetime, timezone
from decimal import Decimal
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.categories import is_food_category
from app.core.config import settings
from app.schemas.evidence import (
    ConfidenceAssessment,
    ConfidenceComponent,
    ConflictAnalysisItem,
    ConflictStatus,
    EvidenceFinding,
    EvidenceOccurrenceRef,
    EvidenceSummaryCounts,
    EvidenceWorkspaceResponse,
    FindingStatusUpdateRequest,
    InspectorComment,
    InspectorCommentCreateRequest,
    Level1DeclarationDetection,
    Level2LegalVerification,
    Level3EvidenceConflictVerification,
    PrioritizedDeclarationRow,
    ReviewActionHistoryItem,
    ThreeLevelVerificationMatrix,
    VisualIndicator,
)
from app.schemas.inspection import ProcessingStageStatus
from app.schemas.ocr import FieldExtractionStatus
from app.services import inspection_service, product_service, rule_kb_service
from app.services.declaration_service import FIELD_CATALOG


def _printed_price_conflict(field, images):
    """Require two explicit MRP rows on different readable package sides."""
    minimum = max(88, settings.OCR_LOW_CONFIDENCE_THRESHOLD)
    if (not minimum <= float(field.get("confidence") or 0) <= 100
            or field.get("r1_status") in {"MANUAL_CHECK", "UNREADABLE"}):
        return None
    primary = (field.get("primary_image_id"), field.get("primary_side"))
    sources = {(im.get("image_id"), im.get("side")): im for im in images}
    readings = {}
    for row in field.get("occurrences", []):
        key = (row.get("image_id"), row.get("side"))
        quality = (sources.get(key) or {}).get("quality") or {}
        box = row.get("original_bbox") or row.get("bbox") or []
        if (not all(key) or quality.get("readability_status") != "GOOD"
                or quality.get("retake_required") or len(box) != 4
                or not (0 <= box[0] < box[2] and 0 <= box[1] < box[3])
                or not minimum <= float(row.get("confidence") or 0) <= 100):
            continue
        match = re.fullmatch(
            r"\s*(?:m\.?\s*r\.?\s*p\.?|maximum retail price)\s*[:=-]?\s*"
            r"(?:INR|Rs\.?|\u20b9)\s*(\d{1,7}(?:\.\d{1,2})?)\s*(?:/-)?\s*",
            row.get("raw_text") or "", re.I)
        if match and Decimal(match[1]) > 0:
            if key == primary and (box != (field.get("primary_original_bbox") or field.get("primary_bbox"))
                                   or row["raw_text"] != field.get("extracted_value")):
                continue
            readings.setdefault(key, set()).add(Decimal(match[1]))
    if primary not in readings or any(len(values) != 1 for values in readings.values()):
        return None
    for key, values in readings.items():
        if key[0] != primary[0] and key[1] != primary[1] and values != readings[primary]:
            return (f"Printed MRP differs between {primary[1]} (INR {next(iter(readings[primary]))}) "
                    f"and {key[1]} (INR {next(iter(values))}). Verify both panels and pack context.")
    return None


def _effective_field_info(
    field_key: str,
    extracted: Dict[str, Any],
    corrected: Dict[str, Any],
) -> Tuple[Optional[str], Optional[str], Optional[float], Optional[str], Optional[str], Optional[List[int]], Optional[List[int]], str, Dict[str, str], List[EvidenceOccurrenceRef]]:
    ext = extracted.get(field_key) or {}
    corr = corrected.get(field_key)
    eff_val = corr["corrected_value"] if corr else ext.get("normalized_value") or ext.get("extracted_value")
    raw_ocr = ext.get("extracted_value")
    conf = ext.get("confidence")
    img_id = ext.get("primary_image_id")
    side = ext.get("primary_side")
    bbox_pre = ext.get("primary_bbox")
    bbox_orig = ext.get("primary_original_bbox") or bbox_pre
    ext_status = (
        FieldExtractionStatus.EXTRACTED.value
        if (corr and str(corr.get("corrected_value") or "").strip())
        else ext.get("status", FieldExtractionStatus.NOT_FOUND.value)
    )
    meta = ext.get("meta") or {}

    occ_refs = [
        EvidenceOccurrenceRef(
            image_id=o["image_id"],
            side=o["side"],
            bbox_original=o.get("original_bbox") or o["bbox"],
            bbox_preprocessed=o["bbox"],
            ocr_text=o["raw_text"],
            ocr_confidence=o["confidence"],
        )
        for o in ext.get("occurrences", [])
    ]
    return eff_val, raw_ocr, conf, img_id, side, bbox_orig, bbox_pre, ext_status, meta, occ_refs


def _parse_net_qty_g_or_ml(nq_text: Optional[str]) -> Optional[Tuple[float, str]]:
    """Parse standard mass (g) or volume (ml) from net quantity text for Rule 3/6(11)/26 checks."""
    if not nq_text:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g|gm|gms|grams?|l|lt|ltr|litres?|liters?|ml)\b", nq_text, re.I)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).lower()
    if unit == "kg":
        return val * 1000.0, "mass_g"
    if unit in ("g", "gm", "gms", "gram", "grams"):
        return val, "mass_g"
    if unit in ("l", "lt", "ltr", "litre", "litres", "liter", "liters"):
        return val * 1000.0, "vol_ml"
    if unit == "ml":
        return val, "vol_ml"
    return None


def _evaluate_single_rule(
    idx: int,
    rule_doc: Dict[str, Any],
    snapshot_id: str,
    scan_doc: Dict[str, Any],
) -> Optional[EvidenceFinding]:
    """Deterministically map a frozen Legal Metrology rule onto OCR & quality evidence."""
    if not rule_kb_service.is_rule_currently_effective(rule_doc):
        return None

    rule_id = rule_doc["rule_id"]
    src_ref = rule_kb_service.build_finding_source_reference(rule_doc, snapshot_id)
    extracted = scan_doc.get("extracted_declarations") or {}
    corrected = scan_doc.get("corrected_declarations") or {}
    pctx = scan_doc.get("product_context") or {}
    cal = scan_doc.get("calibration") or {}
    images = scan_doc.get("images") or []
    first_img = images[0] if images else None

    def _rule_group(rid: str) -> str:
        if rid in ("LM-PCR-R7-FONT", "LM-PCR-R9-LEGIBILITY"):
            return "special"
        if rid in ("LM-PCR-R6-11", "LM-PCR-R6-4A", "LM-PCR-R26-EXEMPT"):
            return "conditional"
        if rid == "LM-PCR-R6-1AA" and not pctx.get("is_imported"):
            return "conditional"
        if rid == "LM-PCR-R6-1DA" and not (pctx.get("is_food") or is_food_category(pctx.get("category")) or str(pctx.get("category") or "").lower() == "cosmetics_toiletries"):
            return "conditional"
        return "important"

    def make_finding(
        indicator: VisualIndicator,
        message: str,
        decl_key: Optional[str] = None,
        fallback_img: Optional[Dict[str, Any]] = None,
        issue_code: Optional[str] = None,
    ) -> EvidenceFinding:
        eff_val = raw_ocr = img_id = side = bbox_orig = bbox_pre = conf = None
        occ_refs: List[EvidenceOccurrenceRef] = []
        if decl_key:
            eff_val, raw_ocr, conf, img_id, side, bbox_orig, bbox_pre, _, _, occ_refs = _effective_field_info(
                decl_key, extracted, corrected
            )
            has_manual_corr = bool(corrected.get(decl_key) and str(corrected[decl_key].get("corrected_value") or "").strip())
            # These are review thresholds, not estimates of legal correctness.
            minimum = max(settings.OCR_LOW_CONFIDENCE_THRESHOLD,
                          88 if decl_key in {"mrp", "unit_sale_price", "mfg_pack_date"} else 85)
            field = extracted.get(decl_key) or {}
            uncertain = (conf is None or not minimum <= float(conf) <= 100
                         or field.get("status") in {"UNREADABLE", "NEEDS_MANUAL_REVIEW"}
                         or field.get("r1_status") in {"MANUAL_CHECK", "UNREADABLE"})
            if (indicator in (VisualIndicator.PASS, VisualIndicator.POTENTIAL_ISSUE)
                    and eff_val and not has_manual_corr and uncertain
                    and not (indicator == VisualIndicator.POTENTIAL_ISSUE and field.get("has_conflict"))):
                indicator = VisualIndicator.REVIEW_REQUIRED
                message = (f"Uncertain {decl_key} reading. Check the printed value and source "
                           f"before assessment (minimum OCR confidence {minimum:g}%).")
            if indicator == VisualIndicator.POTENTIAL_ISSUE:
                source = next((im for im in images if im.get("image_id") == img_id
                               and im.get("side") == side), None)
                if (not raw_ocr or (img_id and not source) or
                        (source and ((source.get("quality") or {}).get("retake_required") or
                         (source.get("quality") or {}).get("readability_status") == "POOR"))):
                    indicator = VisualIndicator.REVIEW_REQUIRED
                    message = "Evidence is missing or unreadable. Inspect the original declaration."
        # Only bind fallback image for package-level / quality / scope rules — never fabricate source evidence for missing declarations
        allow_pkg_fallback = rule_id in (
            "LM-PCR-R3-SCOPE",
            "LM-PCR-R26-EXEMPT",
            "LM-PCR-R7-FONT",
            "LM-PCR-R9-LEGIBILITY",
            "LM-PCR-R6-4A",
        )
        if not img_id and fallback_img and (allow_pkg_fallback or decl_key is None):
            img_id = fallback_img["image_id"]
            side = fallback_img["side"]

        return EvidenceFinding(
            finding_id=f"FND-{idx:02d}",
            rule_id=rule_id,
            rule_number_subrule=rule_doc["rule_number_subrule"],
            rule_title=rule_doc["rule_title"],
            legal_requirement=rule_doc.get("legal_requirement"),
            issue_code=issue_code if indicator == VisualIndicator.POTENTIAL_ISSUE else None,
            visual_indicator=indicator,
            automated_indicator=indicator,
            declaration_key=decl_key,
            effective_value=eff_val,
            ocr_text=raw_ocr,
            ocr_confidence=conf,
            evidence_image_id=img_id,
            evidence_side=side,
            evidence_bbox_original=bbox_orig,
            evidence_bbox_preprocessed=bbox_pre,
            additional_occurrences=occ_refs,
            message=message,
            source_reference=src_ref,
            applicability_group=_rule_group(rule_id),
        )

    # Small pack exemption check (Rule 26(a) except pan masala) & parsed net quantity check
    nq_eff_top, _, _, _, _, _, _, _, _, _ = _effective_field_info("net_quantity", extracted, corrected)
    qty = extracted.get("net_quantity") or {}
    trusted_qty = bool((corrected.get("net_quantity") or {}).get("corrected_value")) or (
        qty.get("status") == "EXTRACTED" and not qty.get("has_conflict")
        and qty.get("r1_status") not in ("MANUAL_CHECK", "UNREADABLE")
        and settings.OCR_LOW_CONFIDENCE_THRESHOLD <= float(qty.get("confidence") or 0) <= 100)
    parsed_qty = _parse_net_qty_g_or_ml(nq_eff_top) if trusted_qty else None
    is_bulk_over_25 = bool(parsed_qty and parsed_qty[0] > 25000.0)
    is_small_qty_le_10 = bool(parsed_qty and parsed_qty[0] <= 10.0)
    is_exact_unit_pack = bool(parsed_qty and abs(parsed_qty[0] - 1000.0) < 1e-6)
    is_small_exempt = (bool(pctx.get("is_small_pack")) or is_small_qty_le_10) and not bool(pctx.get("is_pan_masala"))
    is_food_ctx = bool(pctx.get("is_food")) or is_food_category(pctx.get("category"))
    cat_key = str(pctx.get("category") or "").strip().lower()

    if rule_id.startswith("LM-PCR-R6-") and rule_id != "LM-PCR-R6-4A" and (
        is_bulk_over_25 or is_small_exempt or pctx.get("is_industrial") or pctx.get("is_institutional")
    ):
        return make_finding(VisualIndicator.REVIEW_REQUIRED,
            "Confirm retail scope, commodity exceptions and any independent food obligations "
            "under Rules 3 and 26 before applying this declaration check.", "net_quantity", first_img)

    if rule_id == "LM-PCR-R3-SCOPE":
        nq_eff, _, _, _, _, _, _, nq_st, _, _ = _effective_field_info("net_quantity", extracted, corrected)
        pn_eff, _, _, _, _, _, _, pn_st, _, _ = _effective_field_info("product_name", extracted, corrected)
        cat_cls = scan_doc.get("category_classification") or {}
        if is_bulk_over_25:
            if pctx.get("is_agricultural_farm_produce") is False and is_food_ctx:
                return make_finding(VisualIndicator.NOT_APPLICABLE,
                    "Non-farm food package exceeds 25 kg or 25 L. Confirm Rule 3(a) scope and quantity physically.",
                    "net_quantity", first_img)
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                f"Quantity ({nq_eff}) exceeds 25 kg or L. Check Rule 3 commodity exceptions before excluding Chapter II.",
                decl_key="net_quantity",
                fallback_img=first_img,
            )
        if (
            not nq_eff
            or nq_st in (FieldExtractionStatus.NOT_FOUND.value, FieldExtractionStatus.UNREADABLE.value, FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value)
            or not pn_eff
            or pn_st in (FieldExtractionStatus.NOT_FOUND.value, FieldExtractionStatus.UNREADABLE.value, FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value)
            or cat_cls.get("category_review_required")
        ):
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Retail Chapter II scope screening requires verifying net quantity (<=25 kg/25 L), generic name, and commodity classification.",
                decl_key="net_quantity",
                fallback_img=first_img,
            )
        return make_finding(
            VisualIndicator.PASS,
            f"Retail Chapter II scope active ({pn_eff}, {nq_eff}); verify package is not industrial/institutional or >25 kg/25 L.",
            decl_key="net_quantity",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R26-EXEMPT":
        if pctx.get("is_pan_masala"):
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Pan Masala is excluded from Rule 26(a) small-pack exemption w.e.f. 01.02.2026 (G.S.R. 881(E)); full declarations apply.",
                decl_key="net_quantity",
                fallback_img=first_img,
            )
        if is_small_exempt:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Small-pack flag active (<=10g/10ml): general declarations may qualify for Rule 26(a) exemption; verify physical net quantity.",
                decl_key="net_quantity",
                fallback_img=first_img,
            )
        return make_finding(
            VisualIndicator.NOT_APPLICABLE,
            "Standard retail pack (Rule 26(a) small-pack exemption does not apply).",
            decl_key="net_quantity",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R6-1A":
        if is_food_ctx:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Food article: per Rule 6(1)(a) Explanation III, FSSAI Act 2006 labeling rules govern manufacturer/packer details (kept separate from Legal Metrology checks).",
                decl_key="manufacturer_address",
                fallback_img=first_img,
            )
        if is_small_exempt:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Small pack <=10g/10ml may qualify for Rule 26(a) exemption; verify physically.",
                decl_key="manufacturer_address",
                fallback_img=first_img,
            )
        party = extracted.get("manufacturer_name") or {}
        if ((party.get("meta") or {}).get("role_evidence") == "MARKETER_ONLY"
                and not str((corrected.get("manufacturer_name") or {}).get("corrected_value") or "").strip()):
            return make_finding(VisualIndicator.REVIEW_REQUIRED,
                                "The linked company is a marketer. Verify manufacturer or packer identity and address.",
                                "manufacturer_name", first_img)
        eff, _, _, _, _, _, _, st, meta, _ = _effective_field_info("manufacturer_address", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Manufacturer address region is unreadable; manual visual inspection required (not proof of violation).", "manufacturer_address", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting manufacturer address detected across package sides.", "manufacturer_address", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Manufacturer/Packer/Importer name & complete address not detected in OCR output.", "manufacturer_address", first_img)
        pin_ok = bool(re.search(r"\b[1-9]\d{2}\s?\d{3}\b", eff)) or meta.get("pin_detected") not in (None, "NO")
        if not pin_ok:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "OCR found an address but could not confirm a six-digit PIN. Inspect the complete address under Rule 10(1) Explanation 1.", "manufacturer_address", first_img, issue_code="ADDRESS_PIN")
        if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Manufacturer address & PIN detected with low OCR confidence; confirm accuracy.", "manufacturer_address", first_img)
        return make_finding(VisualIndicator.PASS, "Manufacturer/Packer/Importer name, address, and PIN code detected.", "manufacturer_address", first_img)

    if rule_id == "LM-PCR-R6-1AA":
        if not pctx.get("is_imported"):
            return make_finding(
                VisualIndicator.NOT_APPLICABLE,
                "Domestic product selected; Country of Origin under Rule 6(1)(aa) applies only to imported goods.",
                decl_key="country_of_origin",
                fallback_img=first_img,
            )
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("country_of_origin", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Country of Origin declaration unreadable on imported product; manual review required.", "country_of_origin", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting Country of Origin values across sides.", "country_of_origin", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Country of Origin not detected on imported package (Rule 6(1)(aa)).", "country_of_origin", first_img)
        if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, f"Country of Origin detected with low OCR confidence ({eff}); verify visually.", "country_of_origin", first_img)
        return make_finding(VisualIndicator.PASS, f"Country of Origin declared: {eff}.", "country_of_origin", first_img)

    if rule_id == "LM-PCR-R6-1B":
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("product_name", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Common/generic commodity name region unreadable; manual verification required.", "product_name", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting product/generic names detected across package sides; reconcile manually.", "product_name", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Common/generic commodity name not detected on package.", "product_name", first_img)
        if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Product/generic name detected with low OCR confidence; verify manually.", "product_name", first_img)
        return make_finding(VisualIndicator.PASS, f"Common/generic name declared: {eff}.", "product_name", first_img)

    if rule_id == "LM-PCR-R6-1C":
        eff, _, _, _, _, _, _, st, meta, _ = _effective_field_info("net_quantity", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Net quantity declaration is unreadable; manual visual inspection required.", "net_quantity", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting Net Quantity values detected across package sides.", "net_quantity", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Net quantity in standard SI/count units not detected.", "net_quantity", first_img)
        if meta.get("prohibited_qualifier") == "YES":
            name = _effective_field_info("product_name", extracted, corrected)[0] or ""
            identity = f"{pctx.get('product_name') or ''} {name}"
            raw_qty = (extracted.get("net_quantity") or {}).get("extracted_value") or eff
            # Rule 11(4) and Schedule III require a separate review of commodity
            # and material variation. Do not infer the exception from OCR alone.
            if re.search(r"when\s*packed", raw_qty, re.I) and (
                cat_key in {"cosmetics_toiletries","soap","lotions"} or
                re.search(r"\b(?:soaps?|lotions?|creams?)\b", identity, re.I)
            ):
                return make_finding(VisualIndicator.REVIEW_REQUIRED,
                    "Check Rule 11(4) and Third Schedule eligibility, including significant variation "
                    "and the exclusion for milk cream. Inspect the printed qualification.",
                    "net_quantity", first_img)
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Check the net quantity qualifier against Rule 11 and its exceptions.", "net_quantity", first_img, issue_code="QUANTITY_QUALIFIER")
        if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Net quantity extracted with low OCR confidence; verify digits & unit.", "net_quantity", first_img)
        return make_finding(VisualIndicator.PASS, f"Net quantity declared in standard unit: {eff}.", "net_quantity", first_img)

    if rule_id == "LM-PCR-R6-1D":
        if cat_key in {"cosmetics_toiletries","seeds","electronics"}:
            return make_finding(VisualIndicator.REVIEW_REQUIRED,
                "Verify the applicable category-specific date provisions and permitted location "
                "before relying on a manufacture or packing date.", "mfg_pack_date", first_img)
        if is_food_ctx:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Food article: manufacturing/date marking governed by FSSAI proviso under Rule 6(1)(d).",
                decl_key="mfg_pack_date",
                fallback_img=first_img,
            )
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("mfg_pack_date", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Manufacture date declaration unreadable; manual inspection required.", "mfg_pack_date", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting manufacture/packing dates detected across package sides.", "mfg_pack_date", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Month and year of manufacture not detected (Rule 6(1)(d)).", "mfg_pack_date", first_img)
        if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Manufacture date detected with low OCR confidence; review manually.", "mfg_pack_date", first_img)
        return make_finding(VisualIndicator.PASS, f"Month & year of manufacture declared: {eff}.", "mfg_pack_date", first_img)

    if rule_id == "LM-PCR-R6-1DA":
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("best_before_expiry", extracted, corrected)
        if is_food_ctx or cat_key == "cosmetics_toiletries":
            if st == FieldExtractionStatus.UNREADABLE.value:
                return make_finding(VisualIndicator.REVIEW_REQUIRED, "Best Before / Use By date region unreadable; manual verification required.", "best_before_expiry", first_img)
            if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
                return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting Best Before / Use By dates detected across sides.", "best_before_expiry", first_img)
            if not eff:
                return make_finding(
                    VisualIndicator.REVIEW_REQUIRED,
                    "Best Before / Use By date not detected; verify whether commodity can become unfit for human consumption.",
                    decl_key="best_before_expiry",
                    fallback_img=first_img,
                )
            if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
                return make_finding(VisualIndicator.REVIEW_REQUIRED, f"Best Before / Use By detected with low OCR confidence ({eff}); verify visually.", "best_before_expiry", first_img)
            return make_finding(VisualIndicator.PASS, f"Best Before / Use By declared: {eff}.", "best_before_expiry", first_img)
        return make_finding(
            VisualIndicator.NOT_APPLICABLE,
            "Non-perishable category; Best Before / Use By applies only if commodity can become unfit for consumption.",
            decl_key="best_before_expiry",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R6-1E":
        eff, raw_ocr, _, _, _, _, _, st, meta, _ = _effective_field_info("mrp", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "MRP declaration is unreadable; manual visual inspection required.", "mrp", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            conflict = _printed_price_conflict(extracted["mrp"], images)
            if conflict:
                return make_finding(VisualIndicator.POTENTIAL_ISSUE, conflict, "mrp", first_img,
                                    issue_code="CONFLICTING_PRICE")
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting MRP values detected across package sides.", "mrp", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Maximum Retail Price (MRP) in Indian currency not detected in OCR output.", "mrp", first_img)
        has_tax = meta.get("inclusive_of_all_taxes") == "YES" or bool(
            re.search(r"incl(?:usive)?[.,\s]*of[.,\s]*all[.,\s]*tax", (eff or "") + " " + (raw_ocr or ""), re.I)
        )
        if not has_tax:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "OCR found a price but could not confirm inclusive tax wording. Check the complete panel under Rule 6(1)(e).", "mrp", first_img, issue_code="MRP_TAX_WORDING")
        if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "MRP detected with low OCR confidence; verify numerals.", "mrp", first_img)
        return make_finding(VisualIndicator.PASS, f"MRP inclusive of all taxes declared: {eff}.", "mrp", first_img)

    if rule_id == "LM-PCR-R6-2":
        eff, _, _, _, _, _, _, st, meta, _ = _effective_field_info("consumer_care", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Consumer Care details region unreadable; manual verification required.", "consumer_care", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting Consumer Care contact details detected across package sides.", "consumer_care", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Consumer Care contact details (name/address/phone/email) not detected (Rule 6(2)).", "consumer_care", first_img)
        if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Consumer Care details extracted with low OCR confidence; verify phone/email/office.", "consumer_care", first_img)
        has_phone = bool(meta.get("phone")) or bool(re.search(r"(?:1800[\s\-]?\d{2,}|\+?\d[\d\s\-]{8,}\d)", eff))
        has_email = bool(meta.get("email")) or bool(re.search(r"[\w.\-]+@[\w.\-]+\.\w+", eff))
        has_corr = bool(corrected.get("consumer_care") and str(corrected["consumer_care"].get("corrected_value") or "").strip())
        if not has_corr and not (has_phone and has_email):
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Consumer Care snippet detected, but verify completeness of phone/toll-free number, email, and executive address under Rule 6(2).",
                decl_key="consumer_care",
                fallback_img=first_img,
            )
        return make_finding(VisualIndicator.PASS, "Consumer Care contact details declared.", "consumer_care", first_img)

    if rule_id == "LM-PCR-R6-11":
        pack = re.sub(r"[-_ ]+", " ", str(pctx.get("package_type") or "").lower())
        if re.search(r"\b(group|combination|multi piece|multipiece)\b", pack) or cat_key == "alcoholic_beverages":
            return make_finding(VisualIndicator.REVIEW_REQUIRED,
                "Confirm the unit-price exception, pack composition and applicable State Excise rules.",
                "unit_sale_price", first_img)
        if is_exact_unit_pack:
            return make_finding(
                VisualIndicator.NOT_APPLICABLE,
                f"Exempt under Rule 6(11) (G.S.R. 722(E)): for 1 kg / 1 L packages ({nq_eff_top}), Retail Sale Price equals Unit Sale Price.",
                decl_key="unit_sale_price",
                fallback_img=first_img,
            )
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("unit_sale_price", extracted, corrected)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting Unit Sale Price values detected across package sides.", "unit_sale_price", first_img)
        if eff:
            if st in (FieldExtractionStatus.UNREADABLE.value, FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value):
                return make_finding(VisualIndicator.REVIEW_REQUIRED, f"Unit Sale Price detected with low OCR confidence ({eff}); verify visually.", "unit_sale_price", first_img)
            return make_finding(VisualIndicator.PASS, f"Unit Sale Price declared: {eff}.", "unit_sale_price", first_img)
        return make_finding(
            VisualIndicator.REVIEW_REQUIRED,
            "Unit Sale Price not detected; verify whether exempt (RSP == USP, or combination/group/multi-piece package).",
            decl_key="unit_sale_price",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R7-FONT":
        if cal.get("mode", "none") == "none":
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Physical PDP calibration not provided (DATA NOT AVAILABLE); millimeter font height under Rule 7 Table-I cannot be claimed from pixels alone.",
                decl_key="mrp",
                fallback_img=first_img,
            )
        return make_finding(
            VisualIndicator.REVIEW_REQUIRED,
            "Calibration metadata supplied; verify numeral & letter heights against Rule 7 Table-I (1.0 / 2.0 / 2.5 / 4.0 / 6.0 mm).",
            decl_key="mrp",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R9-LEGIBILITY":
        poor_imgs = [im for im in images if im["quality"]["readability_status"] == "POOR"]
        if poor_imgs:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                f"Poor image readability on {poor_imgs[0]['side']} panel (quality score {poor_imgs[0]['quality']['quality_score']}/100); manual physical review required (unclear image is not proof of violation).",
                decl_key="mrp",
                fallback_img=poor_imgs[0],
            )
        fair_imgs = [im for im in images if im["quality"]["readability_status"] == "FAIR"]
        if fair_imgs:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                f"Moderate quality warnings on {fair_imgs[0]['side']} panel; visually verify contrast & prominence under Rule 9.",
                decl_key="mrp",
                fallback_img=fair_imgs[0],
            )
        low_stat_fields = [
            k for k in ("mrp", "net_quantity", "mfg_pack_date", "unit_sale_price", "product_name")
            if (extracted.get(k) or {}).get("status") in (FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value, FieldExtractionStatus.UNREADABLE.value)
            and not (corrected.get(k) and str(corrected[k].get("corrected_value") or "").strip())
        ]
        if low_stat_fields:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                f"Image clarity is GOOD, but {len(low_stat_fields)} statutory field(s) ({', '.join(low_stat_fields)}) have <{settings.OCR_LOW_CONFIDENCE_THRESHOLD:.0f}% OCR confidence or stamped-ink ambiguity; verify prominence & legibility under Rule 9.",
                decl_key=low_stat_fields[0],
                fallback_img=first_img,
            )
        return make_finding(
            VisualIndicator.PASS,
            "Uploaded images meet baseline clarity and contrast metrics for Rule 9 legibility review.",
            decl_key="mrp",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R6-4A":
        if not is_food_ctx and cat_key in ("cosmetics_toiletries", "soap", "toothpaste", "shampoo"):
            return make_finding(VisualIndicator.REVIEW_REQUIRED,
                "Verify Rule 6(4A)(d) scope, origin and dot placement on the principal display panel. "
                "OCR cannot determine composition or legal applicability.", "other_declarations", first_img)
        msg_4a = (
            "Cosmetics/toiletry optional veg/non-veg origin dot under Rule 6(4A)(d) (G.S.R. 826(E)) does not apply to packaged food; FSSAI veg/non-veg symbols apply separately."
            if is_food_ctx
            else "Optional/permissible declarations (Barcode/QR, Veg/Non-Veg cosmetic dot) — statutory enforcement does not apply."
        )
        return make_finding(
            VisualIndicator.NOT_APPLICABLE,
            msg_4a,
            decl_key="other_declarations",
            fallback_img=first_img,
        )

    return None


async def evaluate_scan_evidence(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    actor_email: str,
    actor_role: str,
) -> EvidenceWorkspaceResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    if not doc.get("ocr_results"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Run OCR extraction before generating evidence findings.",
        )

    snapshot_id = doc["rule_set_snapshot_id"]
    rules = await rule_kb_service.get_rules_for_snapshot(db, snapshot_id)

    import time as _t
    t_rules_start = _t.perf_counter()

    await inspection_service.update_processing_stage(
        db,
        scan_id,
        "rule_engine",
        ProcessingStageStatus.PROCESSING,
        25,
        f"Evaluating {len(rules)} rules from snapshot {snapshot_id}...",
    )

    findings: List[EvidenceFinding] = []
    idx = 1
    for rule_doc in rules:
        f = _evaluate_single_rule(idx, rule_doc, snapshot_id, doc)
        if f is not None:
            f.rule_version = int(rule_doc.get("version") or 1)
            findings.append(f)
            idx += 1

    rule_engine_ms = round((_t.perf_counter() - t_rules_start) * 1000.0, 1)

    await inspection_service.update_processing_stage(
        db,
        scan_id,
        "rule_engine",
        ProcessingStageStatus.COMPLETED,
        100,
        f"Evaluated {len(findings)} active rules.",
    )
    await inspection_service.update_processing_stage(
        db,
        scan_id,
        "result_synthesis",
        ProcessingStageStatus.PROCESSING,
        50,
        "Synthesizing 3-level matrix, conflict checks & independent confidence scores...",
    )

    now = datetime.now(timezone.utc)
    history = list(doc.get("review_history") or [])
    history.append(
        ReviewActionHistoryItem(
            action_id=f"ACT-{uuid.uuid4().hex[:8].upper()}",
            action_type="EVIDENCE_EVALUATED",
            summary=f"Evaluated {len(findings)} rules against snapshot {snapshot_id}.",
            actor_email=actor_email,
            actor_role=actor_role,
            details={"snapshot_id": snapshot_id, "findings_count": str(len(findings))},
            timestamp=now,
        ).model_dump(mode="json")
    )

    timings = dict(doc.get("processing_timings") or {})
    timings["rule_engine_ms"] = rule_engine_ms
    timings["total_ms"] = round(
        float(timings.get("upload_ms", 0.0) or 0.0)
        + float(timings.get("preprocess_ms", 0.0) or 0.0)
        + float(timings.get("ocr_ms", 0.0) or 0.0)
        + rule_engine_ms,
        1,
    )

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$set": {
                "evidence_findings": [f.model_dump(mode="json") for f in findings],
                "review_history": history,
                "status": "EVIDENCE_EVALUATED",
                "inspection_status": "IN_REVIEW",
                "submitted_at": doc.get("submitted_at") or now,
                "processing_timings": timings,
                "updated_at": now,
            }
        },
    )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "EVIDENCE_EVALUATED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"snapshot_id": snapshot_id, "findings_count": len(findings)},
        "timestamp": now,
    })

    has_issues_or_review = any(
        f.visual_indicator in (VisualIndicator.POTENTIAL_ISSUE, VisualIndicator.REVIEW_REQUIRED, VisualIndicator.NOT_DETECTED)
        for f in findings
    )
    await inspection_service.update_processing_stage(
        db,
        scan_id,
        "result_synthesis",
        ProcessingStageStatus.REVIEW_REQUIRED if has_issues_or_review else ProcessingStageStatus.COMPLETED,
        100,
        f"Preliminary synthesis ready ({len(findings)} rule checks).",
    )

    return await get_evidence_workspace(db, scan_id)


def _build_r2_classification_and_explanation(
    enriched: Dict[str, Any],
    doc: Dict[str, Any],
) -> Dict[str, Any]:
    """Attach canonical 8-state R2RuleClassification and full StructuredRuleExplanation cleanly."""
    from app.schemas.evidence import R2RuleClassification, StructuredRuleExplanation
    from app.core.categories import get_category_label


    extracted = doc.get("extracted_declarations") or {}
    corrected = doc.get("corrected_declarations") or {}
    pctx = doc.get("product_context") or {}
    images = doc.get("images") or []
    cal = doc.get("calibration") or {}
    src = enriched.get("source_reference") or {}
    decl_key = enriched.get("declaration_key")
    ext = (extracted.get(decl_key) or {}) if decl_key else {}
    corr = (corrected.get(decl_key) or {}) if decl_key else {}

    raw_val = enriched.get("visual_indicator", "REVIEW_REQUIRED")
    raw_ind = str(getattr(raw_val, "value", raw_val) or "REVIEW_REQUIRED").upper()
    if raw_ind == "VERIFIED":
        raw_ind = "PASS"
    elif raw_ind == "UNREADABLE":
        raw_ind = "REVIEW_REQUIRED"
    ind = VisualIndicator(raw_ind)

    uploaded_sides = {im.get("side") for im in images if im.get("side")}
    has_poor = any((im.get("quality") or {}).get("readability_status") == "POOR" for im in images)
    incomplete_sides = len(uploaded_sides) < 2
    ext_status = str(ext.get("status") or "").upper()
    has_conflict = bool(ext.get("has_conflict")) or ext_status == FieldExtractionStatus.CONFLICT_DETECTED.value
    eff_val = enriched.get("effective_value")

    if ind == VisualIndicator.NOT_APPLICABLE:
        r2_cls = R2RuleClassification.NOT_APPLICABLE
    elif (has_conflict and ind == VisualIndicator.POTENTIAL_ISSUE
          and enriched.get("issue_code") == "CONFLICTING_PRICE"
          and decl_key == "mrp" and not corr and _printed_price_conflict(ext, images)):
        r2_cls = R2RuleClassification.POTENTIAL_ISSUE
    elif has_conflict:
        # Preserve the conflict indicator for reconciliation. A weak conflict
        # cannot serve as a supported rule hit.
        minimum = settings.OCR_LOW_CONFIDENCE_THRESHOLD
        if decl_key == "mrp":
            minimum = max(minimum, 88)
        if not minimum <= float(ext.get("confidence") or 0) <= 100:
            enriched["visual_indicator"] = VisualIndicator.REVIEW_REQUIRED.value
            r2_cls = R2RuleClassification.MANUAL_CHECK
        else:
            r2_cls = R2RuleClassification.CONFLICT_DETECTED
    elif ind == VisualIndicator.POTENTIAL_ISSUE:
        linked = any(im.get("image_id") == enriched.get("evidence_image_id")
                     and im.get("side") == enriched.get("evidence_side") for im in images)
        if not linked or not enriched.get("ocr_text"):
            r2_cls = R2RuleClassification.EVIDENCE_INSUFFICIENT
            enriched["visual_indicator"] = VisualIndicator.REVIEW_REQUIRED.value
        else:
            r2_cls = R2RuleClassification.POTENTIAL_ISSUE
    elif ext_status == FieldExtractionStatus.UNREADABLE.value or (
        ind == VisualIndicator.REVIEW_REQUIRED and has_poor and not eff_val
    ):
        r2_cls = R2RuleClassification.UNREADABLE
    elif (
        (enriched.get("rule_id") == "LM-PCR-R7-FONT" and cal.get("mode", "none") == "none")
        or (ind == VisualIndicator.NOT_DETECTED and (has_poor or incomplete_sides))
        or (ind == VisualIndicator.REVIEW_REQUIRED and not eff_val and incomplete_sides)
    ):
        r2_cls = R2RuleClassification.EVIDENCE_INSUFFICIENT
    elif ind == VisualIndicator.NOT_DETECTED:
        r2_cls = R2RuleClassification.NOT_DETECTED
    elif ind == VisualIndicator.REVIEW_REQUIRED:
        r2_cls = R2RuleClassification.MANUAL_CHECK
    else:
        r2_cls = R2RuleClassification.APPEARS_CORRECT

    v_status = str(src.get("verification_status") or "PENDING_LEGAL_REVIEW")
    if v_status == "VERIFIED":
        legal_notice = f"Legal source verified ({src.get('source_document_name', '')}, {src.get('source_page_number', '')})."
    else:
        legal_notice = (
            f"Legal interpretation is not yet verified ({v_status}); "
            "automated screening is preliminary only and does not constitute legal certification."
        )

    manual_upd = enriched.get("manual_updated_by")
    has_corr = bool(corr and str(corr.get("corrected_value") or "").strip())
    if manual_upd:
        manual_chk_str = f"Human decision recorded by {manual_upd}"
    elif has_corr:
        manual_chk_str = f"OCR value corrected by {corr.get('corrected_by', 'Inspector')}"
    elif r2_cls in (
        R2RuleClassification.MANUAL_CHECK,
        R2RuleClassification.UNREADABLE,
        R2RuleClassification.EVIDENCE_INSUFFICIENT,
        R2RuleClassification.CONFLICT_DETECTED,
        R2RuleClassification.POTENTIAL_ISSUE,
        R2RuleClassification.NOT_DETECTED,
    ):
        manual_chk_str = "Manual review recommended before decision"
    else:
        manual_chk_str = "Preliminary clear; subject to reviewer sign-off"

    if r2_cls == R2RuleClassification.APPEARS_CORRECT:
        next_act = "Confirm evidence box during Reviewer sign-off."
    elif r2_cls == R2RuleClassification.NOT_APPLICABLE:
        next_act = "No declaration required for this commodity scope/exemption."
    elif r2_cls == R2RuleClassification.UNREADABLE:
        next_act = "Recapture higher-clarity image or verify label physically."
    elif r2_cls == R2RuleClassification.EVIDENCE_INSUFFICIENT:
        next_act = "Upload remaining package surface(s) or physical calibration metadata."
    elif r2_cls == R2RuleClassification.CONFLICT_DETECTED:
        next_act = "Inspect all side occurrences visually and record reconciled value."
    elif r2_cls == R2RuleClassification.POTENTIAL_ISSUE:
        next_act = "Inspect highlighted evidence region and verify statutory declaration physically."
    else:
        next_act = "Verify extracted text against original product image before approving."

    cat_label = get_category_label(pctx.get("category"))
    src_ref = f"{src.get('notification_number') or src.get('source_document_name', 'Legal Metrology Rules, 2011')} (p. {src.get('source_page_number', 'N/A')})"

    expl = StructuredRuleExplanation(
        declaration_name=str(ext.get("label") or enriched.get("rule_title") or (decl_key or "Package Surface")),
        detected_value=eff_val,
        expected_requirement=str(enriched.get("legal_requirement") or enriched.get("rule_title") or src.get("rule_title") or ""),
        flag_reason=str(enriched.get("message") or ""),
        applicable_category=f"{cat_label} ({'Food' if (pctx.get('is_food') or is_food_category(pctx.get('category'))) else 'Non-Food'})",
        rule_number=str(enriched.get("rule_number_subrule") or src.get("rule_number_subrule") or enriched.get("rule_id") or ""),
        legal_source_ref=src_ref,
        evidence_image_id=enriched.get("evidence_image_id"),
        evidence_text=enriched.get("ocr_text"),
        evidence_side=enriched.get("evidence_side"),
        evidence_region=enriched.get("evidence_bbox_original") or enriched.get("evidence_bbox_preprocessed"),
        limitations="Check all package sides. OCR cannot prove absence, actual weight, sale price or physical print size.",
        confidence=enriched.get("ocr_confidence"),
        manual_check_status=manual_chk_str,
        next_action=next_act,
        legal_review_notice=legal_notice,
    )
    enriched["r2_classification"] = r2_cls.value
    enriched["rule_version"] = int(enriched.get("rule_version") or src.get("rule_version") or 1)
    enriched["structured_explanation"] = expl.model_dump(mode="json")
    return enriched


def _enrich_finding_matrix_and_conflict(
    f_dict: Dict[str, Any],
    doc: Dict[str, Any],
) -> Dict[str, Any]:
    """Compute Three-Level Verification Matrix, explicit conflict analysis, and R2 structured explanation deterministically."""
    if f_dict.get("verification_matrix") and f_dict.get("conflict_analysis"):
        return _build_r2_classification_and_explanation(dict(f_dict), doc)

    enriched = dict(f_dict)
    extracted = doc.get("extracted_declarations") or {}
    decl_key = enriched.get("declaration_key")
    ext = (extracted.get(decl_key) or {}) if decl_key else {}
    src = enriched.get("source_reference") or {}
    images = doc.get("images") or []
    cal = doc.get("calibration") or {}

    raw_val = enriched.get("visual_indicator", "REVIEW_REQUIRED")
    raw_ind = str(getattr(raw_val, "value", raw_val) or "REVIEW_REQUIRED").upper()
    if raw_ind == "VERIFIED":
        raw_ind = "PASS"
    elif raw_ind == "UNREADABLE":
        raw_ind = "REVIEW_REQUIRED"
    ind = VisualIndicator(raw_ind)

    uploaded_sides = {im.get("side") for im in images if im.get("side")}
    has_poor = any((im.get("quality") or {}).get("readability_status") == "POOR" for im in images)
    has_fair = any((im.get("quality") or {}).get("readability_status") == "FAIR" for im in images)
    incomplete_sides = len(uploaded_sides) < 2

    occurrences = ext.get("occurrences") or enriched.get("additional_occurrences") or []
    distinct_vals: List[str] = []
    occ_sides: List[str] = []
    occ_locs: List[str] = []
    for o in occurrences:
        val = (o.get("normalized_value") or o.get("ocr_text") or o.get("raw_text") or "").strip()
        if val and val not in distinct_vals:
            distinct_vals.append(val)
        sd = o.get("side")
        if sd and sd not in occ_sides:
            occ_sides.append(sd)
        bb = o.get("original_bbox") or o.get("bbox") or o.get("bbox_original")
        if sd and bb:
            occ_locs.append(f"{sd}: {bb}")

    if not occ_sides and enriched.get("evidence_side"):
        occ_sides.append(enriched["evidence_side"])
    if not occ_locs and enriched.get("evidence_side") and enriched.get("evidence_bbox_original"):
        occ_locs.append(f"{enriched['evidence_side']}: {enriched['evidence_bbox_original']}")

    ext_status = ext.get("status") or (
        "NOT_APPLICABLE" if ind == VisualIndicator.NOT_APPLICABLE else ("EXTRACTED" if enriched.get("ocr_text") else "NOT_FOUND")
    )
    has_conflict = bool(ext.get("has_conflict")) or ext_status == FieldExtractionStatus.CONFLICT_DETECTED.value

    missing_parts: List[str] = []
    if incomplete_sides:
        missing_cov = [s for s in ("front", "back", "side") if s not in uploaded_sides]
        if missing_cov:
            missing_parts.append(f"Package side(s) NOT PROVIDED: {', '.join(s.upper() for s in missing_cov)}")
        else:
            missing_parts.append("Only single package side available (EVIDENCE INSUFFICIENT)")
    elif len(uploaded_sides) < 6 and "side" in uploaded_sides:
        # Three-panel capture (FRONT/BACK/SIDE) does not equate to full six-sided inspection
        missing_parts.append("Remaining surfaces NOT PROVIDED (3-panel inspection covers uploaded FRONT/BACK/SIDE only)")
    if has_poor:
        missing_parts.append("One or more package images rated POOR readability")
    if enriched.get("rule_id") == "LM-PCR-R7-FONT" and cal.get("mode", "none") == "none":
        missing_parts.append("Physical PDP/DPI calibration missing")
    if not enriched.get("evidence_bbox_original") and ind not in (VisualIndicator.NOT_APPLICABLE, VisualIndicator.NOT_DETECTED):
        missing_parts.append("No reliable bounding-box localization")

    if ind == VisualIndicator.NOT_APPLICABLE:
        c_status = ConflictStatus.NOT_APPLICABLE
        c_type = None
        c_exp = enriched.get("message", "Rule not applicable to commodity category/scope.")
        c_manual = False
    elif has_conflict:
        c_status = ConflictStatus.CONFLICT_DETECTED
        c_type = f"Cross-side / multi-match discrepancy ({decl_key or enriched.get('rule_id')})"
        c_exp = ext.get("conflict_details") or enriched.get("message", "Conflicting declaration values require human verification.")
        c_manual = True
    elif ind == VisualIndicator.NOT_DETECTED:
        if has_poor or incomplete_sides:
            c_status = ConflictStatus.EVIDENCE_INSUFFICIENT
            c_type = "Incomplete or low-readability image coverage"
            c_exp = f"Declaration not detected; cannot rule out conflict because {'; '.join(missing_parts) or 'evidence is incomplete'}."
            c_manual = True
        else:
            c_status = ConflictStatus.NOT_DETECTED
            c_type = "Declaration missing in available OCR"
            c_exp = "Required declaration text was not detected across available clear package surfaces."
            c_manual = True
    elif ind == VisualIndicator.REVIEW_REQUIRED or has_poor or incomplete_sides or ext_status in (
        FieldExtractionStatus.UNREADABLE.value,
        FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value,
    ):
        c_status = ConflictStatus.EVIDENCE_INSUFFICIENT
        c_type = (
            "Low OCR confidence / unreadable region"
            if ext_status in (FieldExtractionStatus.UNREADABLE.value, FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value)
            else "Incomplete or uncalibrated evidence"
        )
        c_exp = "; ".join(missing_parts) if missing_parts else enriched.get("message", "Human review required to confirm evidence.")
        if has_fair and not missing_parts:
            c_exp = f"Moderate readability warnings present. {c_exp}"
        c_manual = True
    elif ind == VisualIndicator.POTENTIAL_ISSUE:
        c_status = ConflictStatus.CONFLICT_DETECTED
        c_type = "Statutory requirement mismatch"
        c_exp = enriched.get("message", "Extracted declaration appears to miss a statutory requirement; reviewer check required.")
        c_manual = True
    else:
        c_status = ConflictStatus.NO_CONFLICT
        c_type = None
        c_exp = "Consistent declaration evidence verified across available multi-side package images."
        c_manual = False

    matrix = ThreeLevelVerificationMatrix(
        level_1_detection=Level1DeclarationDetection(
            expected_declaration=ext.get("label") or enriched.get("rule_title", ""),
            extracted_text=enriched.get("ocr_text"),
            ocr_confidence=enriched.get("ocr_confidence"),
            image_side=enriched.get("evidence_side"),
            evidence_bbox=enriched.get("evidence_bbox_original") or enriched.get("evidence_bbox_preprocessed"),
            status=ext_status,
        ),
        level_2_legal=Level2LegalVerification(
            rule_number_subrule=enriched.get("rule_number_subrule", ""),
            official_legal_source=f"{src.get('notification_number') or src.get('source_document_name', '')} ({src.get('source_page_number', '')})".strip(),
            applicable_version=f"v{src.get('rule_version', 1)} (Snapshot {src.get('rule_set_snapshot_id', '')})",
            effective_date=str(src.get("effective_from_date", "")),
            expected_requirement=enriched.get("rule_title", ""),
            validation_result=enriched.get("message", ""),
            rule_verification_status=src.get("verification_status", "PENDING_LEGAL_REVIEW"),
        ),
        level_3_evidence=Level3EvidenceConflictVerification(
            effective_value=enriched.get("effective_value"),
            conflict_status=c_status,
            conflicting_values=distinct_vals if len(distinct_vals) > 1 else [],
            missing_evidence="; ".join(missing_parts) if missing_parts else None,
            ocr_ambiguity=(
                f"Low confidence ({enriched.get('ocr_confidence')}% < {settings.OCR_LOW_CONFIDENCE_THRESHOLD:.0f}%)"
                if enriched.get("ocr_confidence") is not None and float(enriched["ocr_confidence"]) < settings.OCR_LOW_CONFIDENCE_THRESHOLD
                else None
            ),
            cross_field_conflicts=[ext["conflict_details"]] if ext.get("conflict_details") else [],
            manual_review_required=c_manual,
            preliminary_assessment=ind,
            status=c_status.value,
        ),
    )

    conflict_item = ConflictAnalysisItem(
        conflict_status=c_status,
        conflict_type=c_type,
        first_value=distinct_vals[0] if len(distinct_vals) >= 1 else enriched.get("effective_value"),
        second_value=distinct_vals[1] if len(distinct_vals) >= 2 else None,
        relevant_sides=occ_sides,
        evidence_locations=occ_locs,
        ocr_confidence=enriched.get("ocr_confidence"),
        related_rule_id=enriched.get("rule_id", ""),
        explanation=c_exp,
        requires_manual_review=c_manual,
    )
    enriched["verification_matrix"] = matrix.model_dump(mode="json")
    enriched["conflict_analysis"] = conflict_item.model_dump(mode="json")

    if not enriched.get("applicability_group"):
        rid = str(enriched.get("rule_id") or "")
        pctx = doc.get("product_context") or {}
        if rid in ("LM-PCR-R7-FONT", "LM-PCR-R9-LEGIBILITY"):
            enriched["applicability_group"] = "special"
        elif rid in ("LM-PCR-R6-11", "LM-PCR-R6-4A", "LM-PCR-R26-EXEMPT") or (
            rid == "LM-PCR-R6-1AA" and not pctx.get("is_imported")
        ) or (
            rid == "LM-PCR-R6-1DA" and not (pctx.get("is_food") or is_food_category(pctx.get("category")) or str(pctx.get("category") or "").lower() == "cosmetics_toiletries")
        ):
            enriched["applicability_group"] = "conditional"
        else:
            enriched["applicability_group"] = "important"
    return _build_r2_classification_and_explanation(enriched, doc)


def _compute_confidence_assessment(
    doc: Dict[str, Any],
    findings: List[Dict[str, Any]],
) -> ConfidenceAssessment:
    images = doc.get("images") or []
    per_ocr = (doc.get("ocr_results") or {}).get("per_image_ocr") or []
    cal = doc.get("calibration") or {}

    # A. OCR Confidence
    if per_ocr:
        mean_ocr = round(sum(float(o.get("mean_confidence", 0.0)) for o in per_ocr) / len(per_ocr), 1)
        total_words = sum(int(o.get("word_count", 0)) for o in per_ocr)
        ocr_comp = ConfidenceComponent(
            key="ocr_confidence",
            title="A. OCR Confidence",
            score=mean_ocr,
            status="SUFFICIENT" if mean_ocr >= 75.0 else ("MODERATE" if mean_ocr >= 60.0 else "REVIEW_REQUIRED"),
            available=True,
            explanation=f"Mean local OCR character confidence across {len(per_ocr)} image(s) ({total_words} words detected).",
            supporting_evidence=[f"{o.get('side', '').upper()}: {o.get('mean_confidence', 0)}% ({o.get('word_count', 0)} words)" for o in per_ocr],
            missing_evidence=[] if total_words > 0 else ["No text lines detected by OCR"],
            limitations="Measures optical character recognition only; does not establish statutory compliance.",
        )
    else:
        ocr_comp = ConfidenceComponent(
            key="ocr_confidence",
            title="A. OCR Confidence",
            score=None,
            status="NOT_RUN",
            available=False,
            explanation="Local OCR has not yet been executed on this scan.",
            supporting_evidence=[],
            missing_evidence=["OCR output not generated"],
            limitations="Run local OCR extraction first.",
        )

    # B. Evidence Confidence
    uploaded_sides = {im.get("side") for im in images if im.get("side")}
    missing_primary = [s for s in ("front", "back", "side") if s not in uploaded_sides and not (s == "side" and any(x in uploaded_sides for x in ("left", "right", "top", "bottom")))]
    if images:
        avg_q = round(sum(float((im.get("quality") or {}).get("quality_score", 0.0)) for im in images) / len(images), 1)
        eval_f = [f for f in findings if str(f.get("visual_indicator", "")).upper() != "NOT_APPLICABLE"]
        with_bbox = [f for f in eval_f if f.get("evidence_bbox_original") or f.get("evidence_bbox_preprocessed")]
        bbox_ratio = (len(with_bbox) / len(eval_f)) if eval_f else 0.0
        side_factor = min(1.0, len(uploaded_sides) / 3.0)
        ev_score = round((avg_q * 0.5) + (bbox_ratio * 100.0 * 0.3) + (side_factor * 100.0 * 0.2), 1)
        ev_missing = []
        if missing_primary:
            ev_missing.append(f"Surface(s) NOT PROVIDED: {', '.join(s.upper() for s in missing_primary)}")
        elif len(uploaded_sides) < 6:
            ev_missing.append("Additional package panels NOT PROVIDED (partial coverage only)")
        if eval_f and len(with_bbox) < len(eval_f):
            ev_missing.append(f"{len(eval_f) - len(with_bbox)} applicable check(s) lack direct bounding boxes")
        if cal.get("mode", "none") == "none":
            ev_missing.append("Uncalibrated pixel scale (Rule 7 mm height unverified)")
        ev_comp = ConfidenceComponent(
            key="evidence_confidence",
            title="B. Evidence Confidence",
            score=ev_score,
            status="GOOD" if ev_score >= 75.0 and not missing_primary else "REVIEW_REQUIRED",
            available=True,
            explanation="Reflects OpenCV image quality, bounding-box localization ratio, and multi-side coverage.",
            supporting_evidence=[
                f"Mean OpenCV quality: {avg_q}/100",
                f"Uploaded sides: {', '.join(sorted(uploaded_sides))}",
                f"Localized findings: {len(with_bbox)}/{len(eval_f)}",
            ],
            missing_evidence=ev_missing,
            limitations="Pixel-only images cannot confirm physical millimeter font heights or hidden label panels.",
        )
    else:
        ev_comp = ConfidenceComponent(
            key="evidence_confidence",
            title="B. Evidence Confidence",
            score=None,
            status="NOT_AVAILABLE",
            available=False,
            explanation="No package images uploaded.",
            supporting_evidence=[],
            missing_evidence=["No image evidence"],
            limitations="Upload package photographs to compute evidence metrics.",
        )

    # C. Rule Assessment Confidence
    if findings:
        applicable = [f for f in findings if str(f.get("visual_indicator", "")).upper() != "NOT_APPLICABLE"]
        determinable = [
            f for f in applicable if str(f.get("visual_indicator", "")).upper() not in ("REVIEW_REQUIRED", "UNREADABLE")
        ]
        rule_score = round((len(determinable) / len(applicable)) * 100.0, 1) if applicable else 100.0
        review_cnt = len(applicable) - len(determinable)
        rule_comp = ConfidenceComponent(
            key="rule_assessment_confidence",
            title="C. Rule Assessment Confidence",
            score=rule_score,
            status="SUFFICIENT" if rule_score >= 75.0 else "REVIEW_REQUIRED",
            available=True,
            explanation=f"{len(determinable)}/{len(applicable)} applicable rule check(s) have sufficient extracted evidence without manual ambiguity.",
            supporting_evidence=[
                f"Evaluated {len(findings)} rules ({len(applicable)} applicable)",
                f"Rule checks needing review: {review_cnt}",
            ],
            missing_evidence=(
                [f"{review_cnt} check(s) require manual human confirmation"] if review_cnt > 0 else []
            ),
            limitations="Active rules remain PENDING_LEGAL_REVIEW; low sufficiency routes to REVIEW REQUIRED, never auto-violation.",
        )
    else:
        rule_comp = ConfidenceComponent(
            key="rule_assessment_confidence",
            title="C. Rule Assessment Confidence",
            score=None,
            status="NOT_RUN",
            available=False,
            explanation="Legal Metrology rules have not been evaluated yet.",
            supporting_evidence=[],
            missing_evidence=["Run rule evaluation"],
            limitations="Requires completed OCR and rule engine evaluation.",
        )

    # D. Complaint Evidence Confidence (explicitly honest unavailability)
    complaint_comp = ConfidenceComponent(
        key="complaint_evidence_confidence",
        title="D. Complaint Evidence Confidence",
        score=None,
        status="UNAVAILABLE",
        available=False,
        explanation="NOT AVAILABLE – VALIDATED COMPLAINT SCORING NOT IMPLEMENTED",
        supporting_evidence=[],
        missing_evidence=["No consumer complaint intake record attached"],
        limitations="Marked unavailable until a validated complaint-to-evidence adjudication backend is integrated.",
    )

    return ConfidenceAssessment(
        ocr_confidence=ocr_comp,
        evidence_confidence=ev_comp,
        rule_assessment_confidence=rule_comp,
        complaint_evidence_confidence=complaint_comp,
    )


_DECLARATION_META: Dict[str, Tuple[str, str, str]] = {
    "product_name": ("important", "Rule 6(1)(b)", "Mandatory common/generic commodity name"),
    "manufacturer_name": ("important", "Rule 6(1)(a)", "Mandatory manufacturer / packer / marketer name"),
    "manufacturer_address": ("important", "Rule 6(1)(a), R.10", "Complete address with 6-digit PIN code"),
    "marketed_by": ("conditional", "Rule 6(1)(a) / Brand Owner", "Applicable when marketed separately from manufacturer"),
    "packer_details": ("conditional", "Rule 6(1)(a)", "Applicable when packed separately from manufacturer"),
    "importer_details": ("conditional", "Rule 6(1)(a)", "Mandatory only for imported packaged commodities"),
    "net_quantity": ("important", "Rule 6(1)(c), R.11", "Mandatory net quantity in standard SI/count unit"),
    "mrp": ("important", "Rule 6(1)(e)", "Mandatory MRP inclusive of all taxes"),
    "unit_sale_price": ("conditional", "Rule 6(11)", "Applicable unless exempt (RSP = USP or combo pack)"),
    "mfg_pack_date": ("important", "Rule 6(1)(d)", "Mandatory month & year of manufacture / packing"),
    "best_before_expiry": ("conditional", "Rule 6(1)(da)", "Applicable to food, cosmetics, or perishable commodities"),
    "batch_lot_number": ("conditional", "Rule 6 / Lot Traceability", "Applicable lot/batch identifier when declared on pack"),
    "import_details": ("conditional", "Rule 6(1)(aa)", "Applicable to imported packaged commodities"),
    "consumer_care": ("important", "Rule 6(2)", "Mandatory Consumer Care name, address, phone & email"),
    "country_of_origin": ("conditional", "Rule 6(1)(aa)", "Mandatory only for imported packaged commodities"),
    "other_declarations": ("conditional", "Rule 6(4A) / Misc.", "Category-specific, FSSAI license, or optional marks"),
}


def _build_prioritized_declarations(
    doc: Dict[str, Any],
    findings: List[Dict[str, Any]],
) -> Tuple[List[PrioritizedDeclarationRow], List[str]]:
    pctx = doc.get("product_context") or {}
    extracted = doc.get("extracted_declarations") or {}
    corrected = doc.get("corrected_declarations") or {}
    images = doc.get("images") or []
    uploaded_sides = {str(im.get("side", "")).lower() for im in images if im.get("side")}
    missing_surfaces = [s for s in ("front", "back", "side") if s not in uploaded_sides]

    is_food = bool(pctx.get("is_food")) or is_food_category(pctx.get("category"))
    is_cosmetic = str(pctx.get("category", "")).lower() == "cosmetics_toiletries"
    is_imported = bool(pctx.get("is_imported")) or str(pctx.get("category", "")).lower() == "imported_retail"
    is_small_exempt = bool(pctx.get("is_small_pack")) and not bool(pctx.get("is_pan_masala"))

    _PRIMARY_RULE_BY_DECL: Dict[str, str] = {
        "product_name": "LM-PCR-R6-1B",
        "manufacturer_name": "LM-PCR-R6-1A",
        "manufacturer_address": "LM-PCR-R6-1A",
        "net_quantity": "LM-PCR-R6-1C",
        "mrp": "LM-PCR-R6-1E",
        "unit_sale_price": "LM-PCR-R6-11",
        "mfg_pack_date": "LM-PCR-R6-1D",
        "best_before_expiry": "LM-PCR-R6-1DA",
        "consumer_care": "LM-PCR-R6-2",
        "country_of_origin": "LM-PCR-R6-1AA",
        "other_declarations": "LM-PCR-R6-4A",
    }
    finding_by_decl: Dict[str, Dict[str, Any]] = {}
    for f in findings:
        dk = f.get("declaration_key")
        if not dk:
            continue
        preferred_rid = _PRIMARY_RULE_BY_DECL.get(dk)
        if preferred_rid and f.get("rule_id") == preferred_rid:
            finding_by_decl[dk] = f
        elif dk not in finding_by_decl and f.get("rule_id") not in ("LM-PCR-R26-EXEMPT", "LM-PCR-R3-SCOPE", "LM-PCR-R7-FONT", "LM-PCR-R9-LEGIBILITY"):
            finding_by_decl[dk] = f

    rows: List[PrioritizedDeclarationRow] = []
    for field_key, label in FIELD_CATALOG:
        base_group, rule_num, reason = _DECLARATION_META.get(
            field_key, ("conditional", "Rule 6", "Declaration review")
        )
        ext = extracted.get(field_key) or {}
        corr = corrected.get(field_key)
        is_corr = bool(corr and str(corr.get("corrected_value") or "").strip())
        corr_val = str(corr["corrected_value"]).strip() if is_corr else None
        orig_ocr = ext.get("extracted_value")
        # Use normalized display for cleaner presentation when available
        norm_disp = ext.get("normalized_value")
        eff_val = corr_val or norm_disp or orig_ocr
        if field_key == "product_name" and not is_corr and isinstance(ext.get("meta"), dict):
            eff_val = ext["meta"].get("cross_side_refined_title") or eff_val

        # Determine contextual applicability & priority group cleanly
        applicable = True
        priority_group = base_group
        app_reason = reason
        if field_key in ("importer_details", "import_details", "country_of_origin"):
            applicable = is_imported
            priority_group = "important" if is_imported else "conditional"
            app_reason = (
                "Mandatory because commodity is marked as imported"
                if is_imported
                else "Not applicable to domestic commodity unless imported"
            )
        elif field_key == "best_before_expiry":
            applicable = is_food or is_cosmetic
            priority_group = "important" if applicable else "conditional"
            app_reason = (
                "Applicable to food / perishable / cosmetic commodity"
                if applicable
                else "Conditional: applies only if commodity may become unfit for consumption"
            )
        elif field_key in ("packer_details", "other_declarations"):
            applicable = bool(eff_val)
            priority_group = "conditional"
            if not eff_val and field_key == "packer_details":
                app_reason = "Conditional: required only when packer differs from manufacturer"
        elif field_key in ("marketed_by", "batch_lot_number"):
            applicable = bool(eff_val)
            priority_group = "important" if bool(eff_val) else "conditional"
        elif field_key == "unit_sale_price":
            applicable = True
            priority_group = "important" if bool(eff_val) else "conditional"
        elif is_small_exempt and field_key not in ("net_quantity", "mrp", "manufacturer_address"):
            applicable = False
            priority_group = "conditional"
            app_reason = "Rule 26(a) small-pack exemption check (verify <=10g/10ml physically)"

        raw_ext_status = str(getattr(ext.get("status"), "value", ext.get("status")) or FieldExtractionStatus.NOT_FOUND.value).upper()
        linked_finding = finding_by_decl.get(field_key)
        raw_lind = (linked_finding or {}).get("visual_indicator", "")
        linked_ind = str(getattr(raw_lind, "value", raw_lind) or "").upper()

        # Map cleanly into the 8 distinct detection statuses without conflating states
        if not applicable and not eff_val:
            det_status = "NOT_APPLICABLE"
        elif is_corr:
            det_status = "DETECTED"
        elif raw_ext_status == "CONFLICT_DETECTED" or bool(ext.get("has_conflict")):
            det_status = "CONFLICT_DETECTED"
        elif raw_ext_status == "UNREADABLE":
            det_status = "UNREADABLE"
        elif raw_ext_status == "NEEDS_MANUAL_REVIEW" or (
            eff_val
            and ext.get("confidence") is not None
            and float(ext["confidence"]) < settings.OCR_LOW_CONFIDENCE_THRESHOLD
        ):
            det_status = "REVIEW_REQUIRED" if eff_val else "UNREADABLE"
        elif raw_ext_status == "EXTRACTED":
            det_status = "DETECTED"
        elif not uploaded_sides:
            det_status = "NOT_PROVIDED"
        else:
            det_status = "NOT_DETECTED"

        if linked_ind:
            prelim = linked_ind
        elif det_status == "NOT_APPLICABLE":
            prelim = "NOT_APPLICABLE"
        elif det_status == "CONFLICT_DETECTED":
            prelim = "POTENTIAL_ISSUE"
        elif det_status in ("UNREADABLE", "REVIEW_REQUIRED"):
            prelim = "REVIEW_REQUIRED"
        elif det_status == "DETECTED":
            prelim = "PASS"
        else:
            prelim = "NOT_DETECTED"

        rows.append(
            PrioritizedDeclarationRow(
                field_key=field_key,
                label=label,
                priority_group=priority_group,
                applicable=applicable,
                applicability_reason=app_reason,
                extracted_value=eff_val,
                original_ocr_value=orig_ocr,
                corrected_value=corr_val,
                is_manually_corrected=is_corr,
                detection_status=det_status,
                preliminary_assessment=prelim,
                ocr_confidence=ext.get("confidence"),
                primary_side=ext.get("primary_side"),
                primary_image_id=ext.get("primary_image_id"),
                primary_bbox=ext.get("primary_original_bbox") or ext.get("primary_bbox"),
                conflict_details=None if is_corr else ext.get("conflict_details"),
                review_reason=None if is_corr else ext.get("review_reason"),
                related_rule_number=(linked_finding or {}).get("rule_number_subrule") or rule_num,
                meta=(ext.get("meta") or {}) if not is_corr else {},
            )
        )

    return rows, missing_surfaces


def _ind_upper(f: Dict[str, Any]) -> str:
    raw = f.get("visual_indicator", "")
    return str(getattr(raw, "value", raw) or "").upper()


def _compute_summary(
    findings: List[Dict[str, Any]],
    prioritized_rows: Optional[List[PrioritizedDeclarationRow]] = None,
) -> EvidenceSummaryCounts:
    norm = _ind_upper
    rows = prioritized_rows or []
    ev_insuff = sum(
        1
        for f in findings
        if norm(f) != "NOT_APPLICABLE"
        and ((f.get("conflict_analysis") or {}).get("conflict_status") in (ConflictStatus.EVIDENCE_INSUFFICIENT, ConflictStatus.EVIDENCE_INSUFFICIENT.value))
    )
    applicable_cnt = sum(1 for f in findings if norm(f) != "NOT_APPLICABLE")
    return EvidenceSummaryCounts(
        total_findings=len(findings),
        verified_count=sum(1 for f in findings if norm(f) in ("PASS", "VERIFIED")),
        potential_issue_count=sum(1 for f in findings if norm(f) == "POTENTIAL_ISSUE"),
        unreadable_count=sum(1 for r in rows if r.detection_status == "UNREADABLE"),
        review_required_count=sum(1 for f in findings if norm(f) in ("REVIEW_REQUIRED", "UNREADABLE")),
        not_detected_count=sum(1 for f in findings if norm(f) == "NOT_DETECTED"),
        not_applicable_count=sum(1 for f in findings if norm(f) == "NOT_APPLICABLE"),
        evidence_insufficient_count=ev_insuff,
        applicable_rules_count=applicable_cnt,
        declarations_total_count=len(rows),
        declarations_detected_count=sum(1 for r in rows if r.detection_status == "DETECTED"),
        declarations_not_detected_count=sum(1 for r in rows if r.detection_status == "NOT_DETECTED"),
        declarations_conflict_count=sum(1 for r in rows if r.detection_status == "CONFLICT_DETECTED"),
        declarations_review_required_count=sum(1 for r in rows if r.detection_status == "REVIEW_REQUIRED"),
        declarations_unreadable_count=sum(1 for r in rows if r.detection_status == "UNREADABLE"),
        declarations_not_applicable_count=sum(1 for r in rows if r.detection_status == "NOT_APPLICABLE"),
    )


async def get_evidence_workspace(db: AsyncIOMotorDatabase, scan_id: str) -> EvidenceWorkspaceResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    ocr_block = doc.get("ocr_results") or {}
    raw_findings = doc.get("evidence_findings") or []
    enriched_findings = [_enrich_finding_matrix_and_conflict(f, doc) for f in raw_findings]
    conf_assessment = _compute_confidence_assessment(doc, enriched_findings)
    prioritized_rows, missing_surfaces = _build_prioritized_declarations(doc, enriched_findings)

    return EvidenceWorkspaceResponse(
        scan_id=doc["scan_id"],
        inspection_id=doc.get("inspection_id"),
        status=doc["status"],
        inspection_status=doc.get("inspection_status", "OPEN"),
        reviewer_email=inspection_service._extract_latest_reviewer_email(doc),
        workflow_explanation=inspection_service.build_workflow_explanation(doc),
        rule_set_snapshot_id=doc["rule_set_snapshot_id"],
        product_context=doc["product_context"],
        calibration=doc["calibration"],
        provenance=doc.get("provenance"),
        images=doc.get("images") or [],
        missing_surfaces=missing_surfaces,
        per_image_ocr=ocr_block.get("per_image_ocr") or [],
        extracted_declarations=doc.get("extracted_declarations") or {},
        corrected_declarations=doc.get("corrected_declarations") or {},
        prioritized_declarations=prioritized_rows,
        findings=enriched_findings,
        summary=_compute_summary(enriched_findings, prioritized_rows),
        confidence_assessment=conf_assessment,
        comments=doc.get("inspector_comments") or [],
        review_history=list(reversed(doc.get("review_history") or [])),
        processing_timings=doc.get("processing_timings"),
    )


_DECL_KEY_TO_RULE_IDS: Dict[str, List[str]] = {
    "product_name": ["LM-PCR-R3-SCOPE", "LM-PCR-R6-1B"],
    "manufacturer_name": ["LM-PCR-R6-1A"],
    "manufacturer_address": ["LM-PCR-R6-1A"],
    "marketed_by": ["LM-PCR-R6-1A"],
    "packer_details": ["LM-PCR-R6-1A"],
    "importer_details": ["LM-PCR-R6-1A", "LM-PCR-R6-1AA"],
    "country_of_origin": ["LM-PCR-R6-1AA"],
    "net_quantity": ["LM-PCR-R3-SCOPE", "LM-PCR-R6-1C", "LM-PCR-R6-11", "LM-PCR-R26-EXEMPT"],
    "mfg_pack_date": ["LM-PCR-R6-1D", "LM-PCR-R6-1DA"],
    "best_before_expiry": ["LM-PCR-R6-1DA"],
    "mrp": ["LM-PCR-R6-1E", "LM-PCR-R7-FONT", "LM-PCR-R9-LEGIBILITY"],
    "unit_sale_price": ["LM-PCR-R6-11"],
    "consumer_care": ["LM-PCR-R6-2"],
    "other_declarations": ["LM-PCR-R6-4A"],
}


async def reevaluate_rules_for_fields(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    field_keys: List[str],
    actor_email: str,
    actor_role: str = "inspector",
) -> Optional[EvidenceWorkspaceResponse]:
    """Deterministically re-evaluate ONLY rules affected by corrected OCR field_keys without touching unrelated findings."""
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc or not doc.get("evidence_findings"):
        return None

    affected_rule_ids: set[str] = set()
    for fk in field_keys:
        affected_rule_ids.update(_DECL_KEY_TO_RULE_IDS.get(fk, []))
    if not affected_rule_ids:
        return None

    snapshot_id = doc["rule_set_snapshot_id"]
    rules = await rule_kb_service.get_rules_for_snapshot(db, snapshot_id)
    rule_by_id = {r["rule_id"]: r for r in rules}

    now = datetime.now(timezone.utc)
    updated_findings: List[Dict[str, Any]] = []
    re_evaluated_ids: List[str] = []

    for idx, existing_f in enumerate(list(doc.get("evidence_findings") or []), start=1):
        rid = existing_f.get("rule_id")
        rule_doc = rule_by_id.get(rid)
        if rid in affected_rule_ids and rule_doc is not None:
            new_f = _evaluate_single_rule(idx, rule_doc, snapshot_id, doc)
            if new_f is not None:
                new_f.finding_id = existing_f.get("finding_id") or new_f.finding_id
                new_f.rule_version = int(rule_doc.get("version") or 1)
                new_f.targeted_rerun_at = now
                updated_findings.append(new_f.model_dump(mode="json"))
                re_evaluated_ids.append(rid)
                continue
        updated_findings.append(existing_f)

    if not re_evaluated_ids:
        return None

    history = list(doc.get("review_history") or [])
    history.append(
        ReviewActionHistoryItem(
            action_id=f"ACT-{uuid.uuid4().hex[:8].upper()}",
            action_type="TARGETED_RULES_REEVALUATED",
            summary=f"Targeted re-evaluation ran for {', '.join(re_evaluated_ids)} after manual field correction.",
            actor_email=actor_email,
            actor_role=actor_role,
            details={"fields": ",".join(field_keys), "rules": ",".join(re_evaluated_ids)},
            timestamp=now,
        ).model_dump(mode="json")
    )

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {"$set": {"evidence_findings": updated_findings, "review_history": history, "updated_at": now}},
    )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "TARGETED_RULES_REEVALUATED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"fields": field_keys, "rule_ids": re_evaluated_ids},
        "timestamp": now,
    })
    return await get_evidence_workspace(db, scan_id)


async def update_finding_manual_status(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    finding_id: str,
    payload: FindingStatusUpdateRequest,
    actor_email: str,
    actor_role: str,
) -> EvidenceWorkspaceResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    findings = list(doc.get("evidence_findings") or [])
    target = next((f for f in findings if f["finding_id"] == finding_id), None)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Finding '{finding_id}' not found")

    prev_indicator = target["visual_indicator"]
    now = datetime.now(timezone.utc)
    target["visual_indicator"] = payload.visual_indicator.value
    target["manual_updated_by"] = actor_email
    target["manual_updated_at"] = now.isoformat()
    target["manual_reason"] = payload.reason.strip()

    history = list(doc.get("review_history") or [])
    history.append(
        ReviewActionHistoryItem(
            action_id=f"ACT-{uuid.uuid4().hex[:8].upper()}",
            action_type="FINDING_STATUS_UPDATED",
            summary=f"{finding_id} ({target['rule_id']}): {prev_indicator} → {payload.visual_indicator.value} ({payload.reason.strip()})",
            actor_email=actor_email,
            actor_role=actor_role,
            details={
                "finding_id": finding_id,
                "previous_status": prev_indicator,
                "new_status": payload.visual_indicator.value,
            },
            timestamp=now,
        ).model_dump(mode="json")
    )

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {"$set": {"evidence_findings": findings, "review_history": history}},
    )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "FINDING_STATUS_UPDATED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"finding_id": finding_id, "new_status": payload.visual_indicator.value, "reason": payload.reason.strip()},
        "timestamp": now,
    })
    return await get_evidence_workspace(db, scan_id)


async def add_inspector_comment(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    payload: InspectorCommentCreateRequest,
    actor_email: str,
    actor_role: str,
) -> EvidenceWorkspaceResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    now = datetime.now(timezone.utc)
    comment_id = f"CMT-{uuid.uuid4().hex[:8].upper()}"
    comment_doc = InspectorComment(
        comment_id=comment_id,
        finding_id=payload.finding_id,
        image_id=payload.image_id,
        side=payload.side,
        bbox_original=payload.bbox_original,
        text=payload.text.strip(),
        author_email=actor_email,
        author_role=actor_role,
        created_at=now,
    ).model_dump(mode="json")

    comments = list(doc.get("inspector_comments") or [])
    comments.append(comment_doc)

    history = list(doc.get("review_history") or [])
    history.append(
        ReviewActionHistoryItem(
            action_id=f"ACT-{uuid.uuid4().hex[:8].upper()}",
            action_type="COMMENT_ADDED",
            summary=f"Comment added{f' on {payload.finding_id}' if payload.finding_id else ''}: \"{payload.text.strip()[:80]}\"",
            actor_email=actor_email,
            actor_role=actor_role,
            details={"comment_id": comment_id, "finding_id": payload.finding_id or ""},
            timestamp=now,
        ).model_dump(mode="json")
    )

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {"$set": {"inspector_comments": comments, "review_history": history}},
    )
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "INSPECTOR_COMMENT_ADDED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"comment_id": comment_id, "finding_id": payload.finding_id},
        "timestamp": now,
    })
    return await get_evidence_workspace(db, scan_id)
