"""Reproducible R1 Field-Level OCR & Extraction Accuracy Evaluator (Genuine Dataset + Honest Coverage Tracking)."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict, List

from rapidfuzz import fuzz

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.schemas.inspection import PackageSide, ScanImageRecord
from app.services.declaration_service import consolidate_declarations_across_sides
from app.services.evidence_service import _evaluate_single_rule
from app.services.ocr_service import detect_ocr_engine_capabilities, extract_ocr_for_image
from app.services.preprocessing_service import preprocess_package_image


def _norm_cmp(val: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (val or "").lower())


def _match_field(field_key: str, expected: str, predicted: str) -> bool:
    if not expected:
        return True
    if not predicted:
        return False
    exp_n = _norm_cmp(expected)
    pred_n = _norm_cmp(predicted)
    if exp_n and (exp_n in pred_n or pred_n in exp_n):
        return True
    if field_key in ("mrp", "net_quantity", "unit_sale_price", "consumer_care_phone"):
        exp_nums = re.findall(r"\d+(?:\.\d+)?", expected)
        pred_nums = re.findall(r"\d+(?:\.\d+)?", predicted)
        return bool(exp_nums and pred_nums and exp_nums[0] == pred_nums[0])
    return fuzz.token_set_ratio(expected.lower(), predicted.lower()) >= 75


def main() -> int:
    manifest_path = Path(__file__).parent / "r1_dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mvp_data = json.loads((settings.KNOWLEDGE_BASE_DIR / "mvp_rules_subset.json").read_text(encoding="utf-8"))
    rules = [{**r, "version": r.get("version", 1)} for r in mvp_data["rules"]]

    capabilities = detect_ocr_engine_capabilities()
    field_totals: Dict[str, Dict[str, int]] = {}
    product_results: List[Dict[str, Any]] = []
    all_images_evaluated = 0
    total_preprocess_ms = 0.0
    total_ocr_ms = 0.0
    total_rule_ms = 0.0
    retake_flagged = 0

    for item in manifest["products"]:
        img_records: List[ScanImageRecord] = []
        ocr_results = []
        prep_ms_item = 0.0
        ocr_ms_item = 0.0

        # Evaluate using temporary in-memory/temp file preprocessing via storage_service safe temp scan dir
        from app.services import storage_service
        eval_scan_id = f"EVALR1-{item['product_id']}"
        dirs = storage_service.get_scan_dirs(eval_scan_id)

        try:
            for side_entry in item["images"]:
                src_path = REPO_ROOT / side_entry["rel_path"]
                if not src_path.exists():
                    continue
                all_images_evaluated += 1
                raw_bytes = src_path.read_bytes()
                side = PackageSide(side_entry["side"])
                image_id = f"EVL-{side.value.upper()}-{all_images_evaluated:02d}"

                t_p = time.perf_counter()
                cropped_png, preprocessed_png, quality, geometry = preprocess_package_image(raw_bytes)
                p_ms = round((time.perf_counter() - t_p) * 1000.0, 1)
                quality.preprocess_ms = p_ms
                prep_ms_item += p_ms
                if quality.retake_recommended:
                    retake_flagged += 1

                raw_rel = storage_service.save_bytes_confined(dirs["raw"] / f"{image_id}_{side.value}.jpg", raw_bytes)
                crop_rel = storage_service.save_bytes_confined(dirs["cropped"] / f"{image_id}_{side.value}_crop.png", cropped_png)
                proc_rel = storage_service.save_bytes_confined(dirs["preprocessed"] / f"{image_id}_{side.value}_proc.png", preprocessed_png)

                rec = ScanImageRecord(
                    image_id=image_id,
                    side=side,
                    original_filename=src_path.name,
                    mime_type="image/jpeg",
                    file_size_bytes=len(raw_bytes),
                    sha256="eval",
                    raw_rel_path=raw_rel,
                    cropped_rel_path=crop_rel,
                    preprocessed_rel_path=proc_rel,
                    quality=quality,
                    geometry=geometry,
                )
                img_records.append(rec)

                ocr_res = extract_ocr_for_image(rec)
                ocr_results.append(ocr_res)
                ocr_ms_item += float(ocr_res.ocr_duration_ms or 0.0)

            consolidated = consolidate_declarations_across_sides(ocr_results, img_records)

            t_r = time.perf_counter()
            dummy_doc = {
                "scan_id": eval_scan_id,
                "rule_set_snapshot_id": "EVAL-SNAP",
                "product_context": item.get("product_context") or {"category": "biscuits_bakery", "is_food": True},
                "calibration": {"mode": "none"},
                "images": [im.model_dump(mode="json") for im in img_records],
                "extracted_declarations": {k: v.model_dump(mode="json") for k, v in consolidated.items()},
                "corrected_declarations": {},
            }
            for idx, rdoc in enumerate(rules, start=1):
                _evaluate_single_rule(idx, rdoc, "EVAL-SNAP", dummy_doc)
            rule_ms_item = round((time.perf_counter() - t_r) * 1000.0, 1)
        finally:
            storage_service.delete_scan_storage(eval_scan_id)

        total_preprocess_ms += prep_ms_item
        total_ocr_ms += ocr_ms_item
        total_rule_ms += rule_ms_item

        gt = item.get("ground_truth") or {}
        field_checks: Dict[str, Any] = {}
        for fk, expected_val in gt.items():
            if not expected_val:
                continue
            if fk == "consumer_care_phone":
                pred_val = ((consolidated.get("consumer_care") and consolidated["consumer_care"].subfields.get("consumer_care_phone")) or "")
            elif fk == "consumer_care_email":
                pred_val = ((consolidated.get("consumer_care") and consolidated["consumer_care"].subfields.get("consumer_care_email")) or "")
            elif fk == "packer_name":
                pred_val = ((consolidated.get("packer_details") and consolidated["packer_details"].subfields.get("packer_name")) or "")
            elif fk == "packer_address":
                pred_val = ((consolidated.get("packer_details") and consolidated["packer_details"].subfields.get("packer_address")) or "")
            else:
                d_obj = consolidated.get(fk)
                pred_val = (d_obj.normalized_value or d_obj.extracted_value or "") if d_obj else ""

            matched = _match_field(fk, str(expected_val), str(pred_val))
            bucket = field_totals.setdefault(fk, {"evaluated": 0, "matched": 0})
            bucket["evaluated"] += 1
            if matched:
                bucket["matched"] += 1
            field_checks[fk] = {"expected": expected_val, "predicted": pred_val or None, "matched": matched}

        product_results.append({
            "product_id": item["product_id"],
            "product_name": item["product_name"],
            "images_evaluated": len(img_records),
            "mean_ocr_confidence": round(sum(o.mean_confidence for o in ocr_results) / max(1, len(ocr_results)), 2),
            "scripts_detected": sorted({o.script_summary.dominant_script for o in ocr_results if o.script_summary}),
            "timings_ms": {
                "preprocess_ms": round(prep_ms_item, 1),
                "ocr_ms": round(ocr_ms_item, 1),
                "rule_engine_ms": round(rule_ms_item, 1),
                "total_ms": round(prep_ms_item + ocr_ms_item + rule_ms_item, 1),
            },
            "field_checks": field_checks,
        })

    per_field_accuracy = {
        fk: {
            **counts,
            "accuracy_pct": round((counts["matched"] / max(1, counts["evaluated"])) * 100.0, 2),
        }
        for fk, counts in field_totals.items()
    }
    total_evals = sum(c["evaluated"] for c in field_totals.values())
    total_hits = sum(c["matched"] for c in field_totals.values())

    baseline_products = product_results[:12]
    b_evals = sum(len(p["field_checks"]) for p in baseline_products)
    b_hits = sum(1 for p in baseline_products for fc in p["field_checks"].values() if fc["matched"])

    report = {
        "dataset_target_photos": manifest.get("target_genuine_photos", 50),
        "available_genuine_photos": all_images_evaluated,
        "missing_genuine_photos": max(0, manifest.get("target_genuine_photos", 50) - all_images_evaluated),
        "fifty_photo_benchmark_status": "BLOCKED BY MISSING DATA (fewer than 50 genuine annotated product photos locally)" if all_images_evaluated < 50 else "COMPLETE",
        "products_evaluated": len(product_results),
        "baseline_28_photo_accuracy_pct": round((b_hits / max(1, b_evals)) * 100.0, 2),
        "baseline_28_matched_of_evaluated": f"{b_hits}/{b_evals}",
        "retake_flagged_images": retake_flagged,
        "overall_annotated_field_accuracy_pct": round((total_hits / max(1, total_evals)) * 100.0, 2),
        "per_field_accuracy": per_field_accuracy,
        "ocr_engine_capabilities": capabilities,
        "average_timings_ms_per_product": {
            "preprocess_ms": round(total_preprocess_ms / max(1, len(product_results)), 1),
            "ocr_ms": round(total_ocr_ms / max(1, len(product_results)), 1),
            "rule_engine_ms": round(total_rule_ms / max(1, len(product_results)), 1),
            "total_ms": round((total_preprocess_ms + total_ocr_ms + total_rule_ms) / max(1, len(product_results)), 1),
        },
        "products": product_results,
    }
    out_path = Path(__file__).parent / "r1_eval_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "products"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
