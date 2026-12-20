"""Safety regressions using frozen controlled cases, never genuine-label credit."""
import json
from pathlib import Path

import pytest

from eval.evaluate_r2_rules import _build_scan_doc, issue_metrics, supported_issue
from app.services.evidence_service import _evaluate_single_rule, _build_r2_classification_and_explanation

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT/"eval/r2_validation_labels.json").read_bytes())["cases"]
RULES = {r["rule_id"]: r for r in json.loads(
    (ROOT/"app/knowledge_base/mvp_rules_subset.json").read_bytes())["rules"]}


def evaluate(doc, rule="LM-PCR-R6-1E"):
    f = _evaluate_single_rule(1, RULES[rule], "QA", doc)
    return _build_r2_classification_and_explanation(f.model_dump(mode="json"), doc)


@pytest.mark.parametrize("conf,status", [(35,"MANUAL_CHECK"), (86,"MANUAL_CHECK"),
                                          (92,"POTENTIAL_ISSUE"), (None,"MANUAL_CHECK")])
def test_uncertain_price_cannot_be_an_issue(conf,status):
    doc = _build_scan_doc(CASES[2])
    doc["extracted_declarations"]["mrp"]["confidence"] = conf
    result = evaluate(doc)
    assert result["r2_classification"] == status
    assert supported_issue(result,doc) == (status == "POTENTIAL_ISSUE")
    exp = result["structured_explanation"]
    assert exp["evidence_side"] == "front" and exp["limitations"]
    assert exp["expected_requirement"] == RULES["LM-PCR-R6-1E"]["legal_requirement"]


def test_conflicting_mrp_needs_two_independent_printed_prices():
    doc = _build_scan_doc(CASES[15])
    field = doc["extracted_declarations"]["mrp"]
    assert evaluate(doc)["r2_classification"] == "CONFLICT_DETECTED"
    field["extracted_value"] = "MRP Rs. 10"
    field["occurrences"] = [
        dict(image_id=im["image_id"], side=im["side"], bbox=field["primary_bbox"],
             raw_text=f"MRP Rs. {price}", confidence=92)
        for im, price in zip(doc["images"], [10, 20])]
    result = evaluate(doc)
    assert result["issue_code"] == "CONFLICTING_PRICE"
    assert supported_issue(result, doc)
    assert len(result["additional_occurrences"]) == 2
    second = field["occurrences"][1]
    for key, value in [("raw_text", "MRP Rs. 10.00"), ("raw_text", "Offer Rs. 20"),
                       ("confidence", 87), ("side", "front"), ("bbox", [1,1,1,1])]:
        before = second[key]
        second[key] = value
        assert not supported_issue(evaluate(doc), doc)
        second[key] = before
    doc["images"][1]["quality"]["retake_required"] = True
    assert not supported_issue(evaluate(doc), doc)
    field["confidence"] = 86
    assert evaluate(doc)["r2_classification"] == "MANUAL_CHECK"


def test_marketer_cannot_substantiate_manufacturer_address_issue():
    doc = _build_scan_doc(CASES[13])
    doc["extracted_declarations"]["manufacturer_name"] = {
        "status": "NEEDS_MANUAL_REVIEW", "extracted_value": "Marketed by Example Ltd",
        "meta": {"role_evidence": "MARKETER_ONLY"}}
    result = evaluate(doc, "LM-PCR-R6-1A")
    assert result["r2_classification"] == "MANUAL_CHECK"
    assert not supported_issue(result, doc)


def test_bad_quantity_cannot_exempt_unit_price():
    doc = _build_scan_doc(CASES[5])
    assert evaluate(doc,"LM-PCR-R6-11")["r2_classification"] == "NOT_APPLICABLE"
    doc["extracted_declarations"]["net_quantity"]["confidence"] = 34
    assert evaluate(doc,"LM-PCR-R6-11")["r2_classification"] == "MANUAL_CHECK"


def test_unlinked_or_unreadable_source_cannot_confirm_issue():
    doc = _build_scan_doc(CASES[2])
    doc["images"][0]["quality"]["retake_required"] = True
    assert evaluate(doc)["r2_classification"] == "MANUAL_CHECK"
    doc["extracted_declarations"]["mrp"]["primary_image_id"] = "unrelated"
    assert evaluate(doc)["r2_classification"] == "MANUAL_CHECK"


def test_screening_flags_are_not_issue_hits():
    doc = _build_scan_doc(CASES[1])
    assert not supported_issue(evaluate(doc),doc)
    stats = issue_metrics([dict(label_positive=a,issue_hit=b,issue_predicted=b)
                           for a,b in [(True,True),(True,False),(False,True),(False,False)]])
    assert stats == dict(tp=1,fp=1,fn=1,tn=1,precision=.5,recall=.5,false_positive_rate=.5)
    assert issue_metrics([])["recall"] is None


def test_pending_rules_have_source_and_distinct_provisions():
    active = [r for r in RULES.values() if r["is_active"]]
    assert len({r["rule_number_subrule"] for r in active}) == 14
    assert all(r["verification_status"] == "PENDING_LEGAL_REVIEW" and r["notification_number"]
               and r["source_document_name"] and r["official_source_url"] for r in active)


def test_weak_conflict_still_requires_reconciliation():
    doc = _build_scan_doc(CASES[15])
    doc["extracted_declarations"]["mrp"]["confidence"] = 50
    result = evaluate(doc)
    assert result["r2_classification"] == "MANUAL_CHECK"
    assert not supported_issue(result, doc)


def test_legal_corpus_and_commencement_chain():
    import hashlib
    kb = ROOT / "app/knowledge_base"
    sources = json.loads((kb / "sources_manifest.json").read_bytes())["documents"]
    assert len(sources) >= 14
    for source in sources:
        original = kb / "sources" / source["local_filename"]
        assert hashlib.sha256(original.read_bytes()).hexdigest() == source["sha256"]
    price = RULES["LM-PCR-R6-11"]
    assert price["effective_from_date"] == "2024-01-01"
    assert [h["notification_number"] for h in price["amendment_history"]][-10:] == [
        f"G.S.R. {n}(E)" for n in (747,859,910,60,214,412,463,640,714,722)
    ]


@pytest.mark.parametrize("qty", ["5 g", "26 kg"])
def test_exception_scope_is_checked_before_retail_flags(qty):
    doc = _build_scan_doc(CASES[2])
    doc["extracted_declarations"]["net_quantity"] = {
        "status":"EXTRACTED", "extracted_value":qty, "confidence":95}
    assert evaluate(doc)["r2_classification"] == "MANUAL_CHECK"


def test_qualifier_exception_and_package_type():
    doc = _build_scan_doc(CASES[4])
    assert evaluate(doc,"LM-PCR-R6-1C")["issue_code"] == "QUANTITY_QUALIFIER"
    doc["product_context"].update(is_food=False, category="retail_non_food", product_name="Bath soap")
    result = evaluate(doc,"LM-PCR-R6-1C")
    assert result["r2_classification"] == "MANUAL_CHECK"
    assert result["issue_code"] is None
    doc = _build_scan_doc(CASES[7])
    doc["product_context"]["package_type"] = "multi-piece"
    assert evaluate(doc,"LM-PCR-R6-11")["r2_classification"] == "MANUAL_CHECK"
