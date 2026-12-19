"""Reproducible R2 20-Label Compliance Rule Validation & Precision/Recall Evaluator."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict, List

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.services.evidence_service import _build_r2_classification_and_explanation, _evaluate_single_rule


def _build_scan_doc(case: Dict[str, Any]) -> Dict[str, Any]:
    q_status = case.get("quality", "GOOD")
    images = [
        {
            "image_id": f"IMG-{case['case_id']}-{sd.upper()}",
            "side": sd,
            "quality": {
                "quality_score": 88.0 if q_status == "GOOD" else 35.0,
                "readability_status": q_status,
            },
        }
        for sd in case.get("sides", ["front", "back"])
    ]

    extracted: Dict[str, Any] = {}
    for key, spec in (case.get("declarations") or {}).items():
        val = spec.get("value")
        raw = spec.get("raw") or val
        extracted[key] = {
            "field_key": key,
            "label": key.replace("_", " ").title(),
            "status": spec["status"],
            "extracted_value": raw,
            "normalized_value": val,
            "confidence": spec.get("conf", 90.0),
            "primary_image_id": images[0]["image_id"],
            "primary_side": images[0]["side"],
            "primary_bbox": [10, 10, 200, 40],
            "primary_original_bbox": [10, 10, 200, 40],
            "has_conflict": bool(spec.get("has_conflict", False)),
            "conflict_details": spec.get("conflict_details"),
            "meta": spec.get("meta") or {},
        }

    return {
        "scan_id": f"EVAL-{case['case_id']}",
        "rule_set_snapshot_id": "EVAL-SNAP-2011",
        "product_context": case["product_context"],
        "calibration": {"mode": "none"},
        "images": images,
        "extracted_declarations": extracted,
        "corrected_declarations": {},
    }


def main() -> int:
    data = json.loads((Path(__file__).parent / "r2_validation_labels.json").read_text(encoding="utf-8"))
    mvp_data = json.loads((settings.KNOWLEDGE_BASE_DIR / "mvp_rules_subset.json").read_text(encoding="utf-8"))
    rule_by_id = {r["rule_id"]: {**r, "version": r.get("version", 1)} for r in mvp_data["rules"]}

    results: List[Dict[str, Any]] = []
    exact_matches = 0
    expl_complete = 0
    tp = fp = fn = tn = 0

    for case in data["cases"]:
        doc = _build_scan_doc(case)
        rid = case["target_rule_id"]
        rule_doc = rule_by_id[rid]
        finding = _evaluate_single_rule(1, rule_doc, "EVAL-SNAP-2011", doc)
        assert finding is not None, f"Rule {rid} returned None for {case['case_id']}"

        enriched = _build_r2_classification_and_explanation(finding.model_dump(mode="json"), doc)
        actual_cls = enriched["r2_classification"]
        expected_cls = case["expected_r2_classification"]
        matched = actual_cls == expected_cls
        if matched:
            exact_matches += 1

        expl = enriched.get("structured_explanation") or {}
        has_complete_expl = all(
            expl.get(k) for k in ("declaration_name", "expected_requirement", "rule_number", "legal_source_ref", "manual_check_status", "legal_review_notice")
        )
        if has_complete_expl:
            expl_complete += 1

        pred_viol = actual_cls in ("POTENTIAL_ISSUE", "NOT_DETECTED", "CONFLICT_DETECTED")
        gold_viol = bool(case["is_violation"])
        if gold_viol and pred_viol:
            tp += 1
        elif not gold_viol and pred_viol:
            fp += 1
        elif gold_viol and not pred_viol:
            fn += 1
        else:
            tn += 1

        results.append({
            "case_id": case["case_id"],
            "rule_id": rid,
            "expected": expected_cls,
            "actual": actual_cls,
            "match": matched,
            "label_positive": gold_viol,
            "screen_positive": pred_viol,
            "explanation_complete": has_complete_expl,
            "legal_review_status": enriched["source_reference"]["verification_status"],
        })

    total = len(results)
    precision = round(tp / max(1, tp + fp), 4)
    recall = round(tp / max(1, tp + fn), 4)
    fpr = round(fp / max(1, fp + tn), 4)
    summary = {
        "total_cases": total,
        "positive_labels": tp + fn,
        "negative_labels": fp + tn,
        "distinct_rule_ids": len({r["rule_id"] for r in results}),
        "screen_positive_classes": ["POTENTIAL_ISSUE", "NOT_DETECTED", "CONFLICT_DETECTED"],
        "scope": "Controlled declaration fixtures. A positive flag requires investigation. Physical evidence and legal liability are not established.",
        "exact_classification_matches": exact_matches,
        "classification_accuracy_pct": round((exact_matches / max(1, total)) * 100.0, 2),
        "explanation_completeness_pct": round((expl_complete / max(1, total)) * 100.0, 2),
        "violation_metrics": {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision, "recall": recall, "false_positive_rate": fpr},
        "all_rules_pending_legal_review": all(r["legal_review_status"] == "PENDING_LEGAL_REVIEW" for r in results),
        "results": results,
    }
    out_path = Path(__file__).parent / "r2_eval_report.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
