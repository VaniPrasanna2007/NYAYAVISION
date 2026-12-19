"""Unit tests for the Legal Metrology Rule Engine and effective-date logic."""
from datetime import date

from app.schemas.evidence import VisualIndicator
from app.schemas.ocr import FieldExtractionStatus
from app.services.evidence_service import _evaluate_single_rule
from app.services.rule_kb_service import is_rule_currently_effective


def _base_rule(rule_id: str, rule_number: str = "Rule 6", title: str = "Test Rule", req_type: str = "STATUTORY"):
    return {
        "rule_id": rule_id,
        "version": 1,
        "rule_number_subrule": rule_number,
        "rule_title": title,
        "requirement_type": req_type,
        "notification_number": "G.S.R. 202(E)",
        "publication_date": "2011-03-07",
        "effective_from_date": "2011-04-01",
        "effective_until_date": None,
        "official_source_url": "https://consumeraffairs.gov.in/pages/legal-metrology-act",
        "source_document_name": "LM_PCR_2011.pdf",
        "source_page_number": "p. 43",
        "verification_status": "PENDING_LEGAL_REVIEW",
        "is_active": True,
    }


def _scan(pctx=None, ext=None, corr=None, cal=None, quality_status="GOOD", quality_score=92.0):
    return {
        "product_context": pctx or {"category": "retail_non_food", "is_food": False, "is_imported": False},
        "extracted_declarations": ext or {},
        "corrected_declarations": corr or {},
        "calibration": cal or {"mode": "none"},
        "images": [
            {
                "image_id": "IMG-TEST1",
                "side": "front",
                "quality": {"readability_status": quality_status, "quality_score": quality_score},
            }
        ],
    }


def test_rule_engine_food_vs_non_food_fssai_proviso():
    r_mfg = _base_rule("LM-PCR-R6-1A", "Rule 6(1)(a)", "Manufacturer Address")
    r_date = _base_rule("LM-PCR-R6-1D", "Rule 6(1)(d)", "Date of Manufacture")

    food_scan = _scan(pctx={"category": "retail_food", "is_food": True})
    f_mfg = _evaluate_single_rule(1, r_mfg, "SNAP-1", food_scan)
    f_date = _evaluate_single_rule(2, r_date, "SNAP-1", food_scan)
    assert f_mfg is not None and f_mfg.visual_indicator == VisualIndicator.REVIEW_REQUIRED
    assert "FSSAI" in f_mfg.message
    assert f_date is not None and f_date.visual_indicator == VisualIndicator.REVIEW_REQUIRED
    assert "FSSAI" in f_date.message

    non_food_missing = _scan(pctx={"category": "retail_non_food", "is_food": False})
    f_nf = _evaluate_single_rule(1, r_mfg, "SNAP-1", non_food_missing)
    assert f_nf is not None and f_nf.visual_indicator == VisualIndicator.NOT_DETECTED


def test_rule_engine_imported_country_of_origin_and_domestic_branch():
    rule = _base_rule("LM-PCR-R6-1AA", "Rule 6(1)(aa)", "Country of Origin")
    domestic = _evaluate_single_rule(1, rule, "SNAP-1", _scan(pctx={"is_imported": False}))
    assert domestic is not None and domestic.visual_indicator == VisualIndicator.NOT_APPLICABLE

    imp_missing = _evaluate_single_rule(1, rule, "SNAP-1", _scan(pctx={"is_imported": True}))
    assert imp_missing is not None and imp_missing.visual_indicator == VisualIndicator.NOT_DETECTED

    imp_present = _evaluate_single_rule(
        1,
        rule,
        "SNAP-1",
        _scan(
            pctx={"is_imported": True},
            ext={"country_of_origin": {"status": FieldExtractionStatus.EXTRACTED.value, "extracted_value": "Country of Origin: Japan", "confidence": 91.0}},
        ),
    )
    assert imp_present is not None and imp_present.visual_indicator == VisualIndicator.PASS


def test_rule_engine_small_pack_vs_pan_masala_amendment():
    rule = _base_rule("LM-PCR-R26-EXEMPT", "Rule 26(a)", "Small pack exemption")
    pan_scan = _scan(pctx={"is_small_pack": True, "is_pan_masala": True})
    f_pan = _evaluate_single_rule(1, rule, "SNAP-1", pan_scan)
    assert f_pan is not None and f_pan.visual_indicator == VisualIndicator.REVIEW_REQUIRED
    assert "Pan Masala" in f_pan.message

    small_scan = _scan(pctx={"is_small_pack": True, "is_pan_masala": False})
    f_small = _evaluate_single_rule(1, rule, "SNAP-1", small_scan)
    assert f_small is not None and f_small.visual_indicator == VisualIndicator.REVIEW_REQUIRED
    assert "Rule 26(a)" in f_small.message


def test_rule_engine_mrp_tax_pin_code_and_prohibited_qualifier():
    r_mrp = _base_rule("LM-PCR-R6-1E", "Rule 6(1)(e)", "MRP")
    f_no_tax = _evaluate_single_rule(
        1,
        r_mrp,
        "SNAP-1",
        _scan(ext={"mrp": {"status": FieldExtractionStatus.EXTRACTED.value, "extracted_value": "MRP Rs. 99.00", "confidence": 95.0}}),
    )
    assert f_no_tax is not None and f_no_tax.visual_indicator == VisualIndicator.POTENTIAL_ISSUE

    # Manual correction overrides missing tax clause
    f_corr_tax = _evaluate_single_rule(
        1,
        r_mrp,
        "SNAP-1",
        _scan(
            ext={"mrp": {"status": FieldExtractionStatus.EXTRACTED.value, "extracted_value": "MRP Rs. 99.00", "confidence": 95.0}},
            corr={"mrp": {"corrected_value": "MRP Rs. 99.00 (Inclusive of all taxes)"}},
        ),
    )
    assert f_corr_tax is not None and f_corr_tax.visual_indicator == VisualIndicator.PASS

    # Address without 6-digit PIN triggers Rule 10 PIN issue
    r_mfg = _base_rule("LM-PCR-R6-1A", "Rule 6(1)(a)", "Manufacturer Address")
    f_no_pin = _evaluate_single_rule(
        2,
        r_mfg,
        "SNAP-1",
        _scan(ext={"manufacturer_address": {"status": FieldExtractionStatus.EXTRACTED.value, "extracted_value": "Plot 9, Industrial Area, Pune", "confidence": 92.0}}),
    )
    assert f_no_pin is not None and f_no_pin.visual_indicator == VisualIndicator.POTENTIAL_ISSUE

    # Prohibited qualifier 'when packed' on Net Quantity triggers Rule 11 issue
    r_nq = _base_rule("LM-PCR-R6-1C", "Rule 6(1)(c)", "Net Quantity")
    f_qual = _evaluate_single_rule(
        3,
        r_nq,
        "SNAP-1",
        _scan(ext={"net_quantity": {"status": FieldExtractionStatus.EXTRACTED.value, "extracted_value": "100 g when packed", "confidence": 90.0, "meta": {"prohibited_qualifier": "YES"}}}),
    )
    assert f_qual is not None and f_qual.visual_indicator == VisualIndicator.POTENTIAL_ISSUE


def test_rule_engine_legibility_font_and_superseded_omission():
    r_leg = _base_rule("LM-PCR-R9-LEGIBILITY", "Rule 9", "Manner of declarations")
    # Unreadable/poor image must return REVIEW_REQUIRED (not a legal violation!)
    assert _evaluate_single_rule(1, r_leg, "SNAP-1", _scan(quality_status="POOR", quality_score=18.0)).visual_indicator == VisualIndicator.REVIEW_REQUIRED
    assert _evaluate_single_rule(1, r_leg, "SNAP-1", _scan(quality_status="FAIR", quality_score=55.0)).visual_indicator == VisualIndicator.REVIEW_REQUIRED
    assert _evaluate_single_rule(1, r_leg, "SNAP-1", _scan(quality_status="GOOD", quality_score=90.0)).visual_indicator == VisualIndicator.PASS

    # Not yet effective & superseded rules MUST return None
    r_future = _base_rule("LM-PCR-R6-10A", "Rule 6(10A)", "Future QR Rule")
    r_future["effective_from_date"] = "2027-01-01"
    r_future["verification_status"] = "NOT_YET_EFFECTIVE"
    assert not is_rule_currently_effective(r_future, on_date=date(2026, 12, 9))
    assert _evaluate_single_rule(1, r_future, "SNAP-1", _scan()) is None


def test_conflict_reconciliation_and_manual_correction_resolution():
    from app.services.evidence_service import _build_prioritized_declarations, _compute_summary

    r_prod = _base_rule("LM-PCR-R6-1B", "Rule 6(1)(b)", "Common or Generic Name")
    r_cc = _base_rule("LM-PCR-R6-2", "Rule 6(2)", "Consumer Care Details")

    scan_conflict = _scan(
        ext={
            "product_name": {
                "status": FieldExtractionStatus.CONFLICT_DETECTED.value,
                "extracted_value": "A vs B",
                "has_conflict": True,
                "confidence": 85.0,
            },
            "consumer_care": {
                "status": FieldExtractionStatus.CONFLICT_DETECTED.value,
                "extracted_value": "1800-1 vs 1800-2",
                "has_conflict": True,
                "confidence": 84.0,
            },
        }
    )
    f_prod = _evaluate_single_rule(1, r_prod, "SNAP-1", scan_conflict)
    f_cc = _evaluate_single_rule(2, r_cc, "SNAP-1", scan_conflict)
    assert f_prod is not None and f_prod.visual_indicator == VisualIndicator.POTENTIAL_ISSUE
    assert f_cc is not None and f_cc.visual_indicator == VisualIndicator.POTENTIAL_ISSUE

    rows, missing_sides = _build_prioritized_declarations(scan_conflict, [f_prod.model_dump(), f_cc.model_dump()])
    summary = _compute_summary([f_prod.model_dump(), f_cc.model_dump()], rows)
    assert summary.potential_issue_count == 2
    assert summary.declarations_conflict_count == 2
    assert "back" in missing_sides

    # Manual correction overrides pre-existing conflict upon re-evaluation
    scan_corrected = _scan(
        ext=scan_conflict["extracted_declarations"],
        corr={"product_name": {"corrected_value": "Classic Salted Potato Chips"}},
    )
    f_prod_resolved = _evaluate_single_rule(1, r_prod, "SNAP-1", scan_corrected)
    assert f_prod_resolved is not None and f_prod_resolved.visual_indicator == VisualIndicator.PASS
