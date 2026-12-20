"""Reproducible R1 Field-Level OCR & Extraction Accuracy Evaluator (Genuine Dataset + Incremental Resume)."""
from __future__ import annotations

import argparse
import uuid
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import time
import statistics
import platform
from typing import Any, Dict, List

from PIL import Image, ImageDraw, ImageFont
from rapidfuzz import fuzz

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.schemas.inspection import PackageSide, ScanImageRecord
from app.services.declaration_service import _normalize_date_value
from app.services.price_review import consolidate_declarations_across_sides
from app.services.evidence_service import _evaluate_single_rule
from app.services.ocr_service import (
    detect_ocr_engine_capabilities,
    extract_ocr_for_image,
    extract_ocr_multilingual,
    get_ocr_cache_metrics,
    get_pipeline_cache_version,
)
from app.services.preprocessing_service import preprocess_package_image


def _norm_cmp(val: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (val or "").lower())


def _match_field(field_key: str, expected: str, predicted: str) -> bool:
    """Strict comparison preserves units, decimals, complete numbers and name tokens."""
    if not expected or not predicted:
        return False
    if field_key == "consumer_care_phone":
        if not re.search(r"\d", expected):
            return False
        return re.sub(r"\D", "", expected) == re.sub(r"\D", "", predicted)
    if field_key == "mfg_pack_date":
        def canonical(text):
            if re.fullmatch(r"\d{4}-\d{2}(?:-\d{2})?", text):
                return text
            full = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](20\d{2})", text)
            if full:
                d, m, y = map(int, full.groups())
                return f"{y:04d}-{m:02d}-{d:02d}"
            parsed = _normalize_date_value(text)
            return parsed[1] if parsed and parsed[1] else text
        return canonical(expected) == canonical(predicted)
    if field_key in ("product_name", "manufacturer_name"):
        return sorted(re.findall(r"\w+", expected.casefold())) == sorted(re.findall(r"\w+", predicted.casefold()))
    return re.sub(r"\s+", "", expected.casefold()) == re.sub(r"\s+", "", predicted.casefold())


def _legacy_match(field_key: str, expected: str, predicted: str) -> bool:
    if not expected:
        return True
    if not predicted:
        return False
    if field_key == "consumer_care_phone":
        d_exp = re.sub(r"\D", "", expected)
        d_pred = re.sub(r"\D", "", predicted)
        if not d_exp or not d_pred:
            return False
        if d_exp == d_pred:
            return True
        if len(d_exp) >= 10 and len(d_pred) >= 10 and d_exp[-10:] == d_pred[-10:]:
            return True
        return False
    exp_n = _norm_cmp(expected)
    pred_n = _norm_cmp(predicted)
    if exp_n and (exp_n in pred_n or pred_n in exp_n):
        return True
    if field_key in ("mrp", "net_quantity", "unit_sale_price"):
        exp_nums = re.findall(r"\d+(?:\.\d+)?", expected)
        pred_nums = re.findall(r"\d+(?:\.\d+)?", predicted)
        return bool(exp_nums and pred_nums and exp_nums[0] == pred_nums[0])
    if field_key == "mfg_pack_date":
        d_exp = _normalize_date_value(expected)
        d_pred = _normalize_date_value(predicted)
        if d_exp and d_pred and d_exp[1] and d_pred[1]:
            return d_exp[1] == d_pred[1]
    return fuzz.token_set_ratio(expected.lower(), predicted.lower()) >= 75


def _evaluate_hindi_telugu_probes() -> Dict[str, Any]:
    """Run deterministic local Devanagari & Telugu script recognition probes alongside English evaluation."""
    from app.services import storage_service

    caps = detect_ocr_engine_capabilities(force_refresh=True)
    font_path = Path(r"C:\Windows\Fonts\Nirmala.ttc")
    if not (caps.get("hindi_supported") and caps.get("telugu_supported") and font_path.exists()):
        return {"hindi": {"supported": False}, "telugu": {"supported": False}}
    fnt = ImageFont.truetype(str(font_path), 34)
    probe_id = f"EVALR1-ML-{uuid.uuid4().hex}"
    d = storage_service.get_scan_dirs(probe_id)
    out: Dict[str, Any] = {}
    try:
        for tag, langs, line1, line2 in [
            ("hindi", ("hi",), "अधिकतम खुदरा मूल्य: ₹ 45.00", "शुद्ध मात्रा: 200 ग्राम"),
            ("telugu", ("te",), "గరిష్ట చిల్లర ధర MRP ₹ 45.00", "నికర బరువు Net Wt: 200 గ్రా"),
        ]:
            img = Image.new("RGB", (900, 180), (255, 255, 255))
            drw = ImageDraw.Draw(img)
            drw.text((24, 20), line1, fill=(0, 0, 0), font=fnt)
            drw.text((24, 95), line2, fill=(0, 0, 0), font=fnt)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            raw = buf.getvalue()
            _, pr, q, g = preprocess_package_image(raw)
            pr_rel = storage_service.save_bytes_confined(d["preprocessed"] / f"{tag}.png", pr)
            rec = ScanImageRecord(
                image_id=f"PROBE-{tag}",
                side=PackageSide.BACK,
                original_filename=f"{tag}.png",
                mime_type="image/png",
                file_size_bytes=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(),
                raw_rel_path=pr_rel,
                cropped_rel_path=pr_rel,
                preprocessed_rel_path=pr_rel,
                quality=q,
                geometry=g,
            )
            t0 = time.perf_counter()
            res = extract_ocr_multilingual(rec, langs)
            ms = round((time.perf_counter() - t0) * 1000.0, 1)
            decls = consolidate_declarations_across_sides([res], [rec])
            mrp_ok = bool(decls.get("mrp") and decls["mrp"].normalized_value == "INR 45.00")
            nq_ok = bool(decls.get("net_quantity") and decls["net_quantity"].normalized_value == "200 g")
            out[tag] = {
                "original_text": res.raw_full_text,
                "probe_type": "controlled_rendered_script_label",
                "dominant_script": res.script_summary.dominant_script if res.script_summary else None,
                "scripts_found": res.script_summary.scripts_found if res.script_summary else [],
                "mean_ocr_confidence": res.mean_confidence,
                "mrp_matched": mrp_ok,
                "net_quantity_matched": nq_ok,
                "fields_matched": f"{int(mrp_ok) + int(nq_ok)}/2",
                "duration_ms": ms,
            }
    finally:
        storage_service.delete_scan_storage(probe_id)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="NYAYA VISION R1 OCR Benchmark Evaluator")
    parser.add_argument("--fresh", action="store_true", help="Ignore resume checkpoint & bypass OCR cache for cold timing")
    parser.add_argument("--no-resume", action="store_true", help="Do not reuse prior JSONL checkpoint")
    parser.add_argument("--output-dir", type=Path, help="New isolated directory for report, checkpoints and OCR evidence")
    args, _ = parser.parse_known_args()
    output = args.output_dir or Path(__file__).parent
    if args.output_dir:
        output.mkdir(parents=True, exist_ok=False)

    manifest_path = Path(__file__).parent / "r1_dataset_manifest.json"
    manifest_bytes = manifest_path.read_bytes()
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()[:16]
    pipeline_ver = get_pipeline_cache_version()
    from importlib.metadata import version
    extractor = BACKEND_ROOT / "app/services/declaration_service.py"
    dependencies = {name: version(name) for name in ("rapidocr-onnxruntime", "onnxruntime", "easyocr", "rapidfuzz")}
    digest = hashlib.sha256(extractor.read_bytes() + Path(__file__).read_bytes())
    digest.update((BACKEND_ROOT/"app/services/r1_metrics.py").read_bytes())
    digest.update(json.dumps(dependencies, sort_keys=True).encode())
    run_sig = f"{manifest_sha}|{pipeline_ver}|{digest.hexdigest()}"
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    verified = set()
    for product in manifest["products"]:
        for image in product["images"]:
            source = (REPO_ROOT / image["rel_path"]).resolve()
            if not source.is_relative_to(REPO_ROOT) or not source.is_file():
                raise ValueError(f"Missing benchmark original {image['image_id']}")
            sha = hashlib.sha256(source.read_bytes()).hexdigest()
            if sha != image["sha256"] or sha in verified:
                raise ValueError(f"Changed or duplicate original {image['image_id']}")
            verified.add(sha)
    mvp_data = json.loads((settings.KNOWLEDGE_BASE_DIR / "mvp_rules_subset.json").read_text(encoding="utf-8"))
    rules = [{**r, "version": r.get("version", 1)} for r in mvp_data["rules"]]

    ckpt_path = output / "r1_eval_checkpoint.jsonl"
    cached_products: Dict[str, Dict[str, Any]] = {}
    if not args.fresh and not args.no_resume and ckpt_path.exists():
        for raw_ln in ckpt_path.read_text(encoding="utf-8").splitlines():
            if not raw_ln.strip():
                continue
            try:
                rec_line = json.loads(raw_ln)
                if rec_line.get("run_sig") == run_sig and rec_line.get("product_id"):
                    cached_products[rec_line["product_id"]] = rec_line["result"]
            except Exception:
                continue
    elif args.fresh and ckpt_path.exists():
        ckpt_path.unlink()

    capabilities = detect_ocr_engine_capabilities()
    product_results: List[Dict[str, Any]] = []
    seen_sha256: set[str] = set()
    retake_flagged = 0

    for item in manifest["products"]:
        pid = item["product_id"]
        if pid in cached_products and not args.fresh:
            for side_entry in item["images"]:
                src_path = REPO_ROOT / side_entry["rel_path"]
                if src_path.exists():
                    seen_sha256.add(hashlib.sha256(src_path.read_bytes()).hexdigest())
            p_res = cached_products[pid]
            retake_flagged += int(p_res.get("retake_flagged_in_product", 0))
            product_results.append(p_res)
            continue

        img_records: List[ScanImageRecord] = []
        ocr_results = []
        image_times = []
        prep_ms_item = 0.0
        ocr_ms_item = 0.0
        retake_item = 0

        from app.services import storage_service
        eval_scan_id = f"EVALR1-{uuid.uuid4().hex}"
        dirs = storage_service.get_scan_dirs(eval_scan_id)

        try:
            for side_entry in item["images"]:
                src_path = REPO_ROOT / side_entry["rel_path"]
                if not src_path.exists():
                    continue
                started = time.perf_counter()
                raw_bytes = src_path.read_bytes()
                storage_service.validate_and_inspect_upload(raw_bytes, src_path.name)
                decode_ms = (time.perf_counter()-started)*1000
                img_sha = hashlib.sha256(raw_bytes).hexdigest()
                seen_sha256.add(img_sha)
                side = PackageSide(side_entry["side"])
                image_id = side_entry.get("image_id") or f"EVL-{side.value.upper()}-{len(seen_sha256):02d}"

                t_p = time.perf_counter()
                cropped_png, preprocessed_png, quality, geometry = preprocess_package_image(raw_bytes)
                p_ms = round((time.perf_counter() - t_p) * 1000.0, 1)
                quality.preprocess_ms = p_ms
                prep_ms_item += p_ms
                if quality.retake_recommended:
                    retake_flagged += 1
                    retake_item += 1

                raw_rel = storage_service.save_bytes_confined(dirs["raw"] / f"{image_id}_{side.value}.jpg", raw_bytes)
                crop_rel = storage_service.save_bytes_confined(dirs["cropped"] / f"{image_id}_{side.value}_crop.png", cropped_png)
                proc_rel = storage_service.save_bytes_confined(dirs["preprocessed"] / f"{image_id}_{side.value}_proc.png", preprocessed_png)

                rec = ScanImageRecord(
                    image_id=image_id,
                    side=side,
                    original_filename=src_path.name,
                    mime_type="image/jpeg",
                    file_size_bytes=len(raw_bytes),
                    sha256=img_sha,
                    raw_rel_path=raw_rel,
                    cropped_rel_path=crop_rel,
                    preprocessed_rel_path=proc_rel,
                    quality=quality,
                    geometry=geometry,
                )
                img_records.append(rec)

                timing = dict(image_id=image_id, side=side.value, decode_validate_ms=round(decode_ms,1),
                              quality_preprocessing_ms=p_ms, status="RETAKE_REQUIRED" if quality.retake_required else "READY")
                image_times.append(timing)
                if quality.retake_required:
                    timing["total_ms"] = round((time.perf_counter()-started)*1000,1)
                    continue
                before_ocr = time.perf_counter()
                before_hits = get_ocr_cache_metrics()["hits"]
                ocr_res = extract_ocr_for_image(rec, use_cache=(not args.fresh))
                extraction = time.perf_counter()
                declarations = consolidate_declarations_across_sides([ocr_res], [rec])
                timing["single_image_checks"] = {}
                for key, expected in item.get("ground_truth", {}).items():
                    refs = item.get("annotation_sources_for_review", {}).get(key, [])
                    if not expected or image_id not in refs:
                        continue
                    if key.startswith("consumer_care_"):
                        value = declarations["consumer_care"].subfields.get(key)
                    else:
                        field = declarations.get(key)
                        value = (field.normalized_value or field.extracted_value) if field else None
                    timing["single_image_checks"][key] = _match_field(key, str(expected), str(value or ""))
                timing["field_evidence"] = {
                    k: dict(status=v.r1_status, line_count=sum(len(o.line_ids) for o in v.occurrences))
                    for k,v in declarations.items() if k in item.get("ground_truth", {}) or
                    (k == "consumer_care" and "consumer_care_phone" in item.get("ground_truth", {}))
                }
                response = time.perf_counter()
                json.dumps({k:v.model_dump(mode="json") for k,v in declarations.items()})
                done = time.perf_counter()
                timing.update(engine=ocr_res.ocr_engine, cache_hits=get_ocr_cache_metrics()["hits"]-before_hits,
                              retries=ocr_res.retry_variants_used,
                              refinement_ms=ocr_res.ocr_engine_capabilities.get("refinement_ms"),
                              rotation_ms=ocr_res.ocr_engine_capabilities.get("rotation_ms"),
                              script_ms=ocr_res.ocr_engine_capabilities.get("script_ms"),
                              detection_ms=ocr_res.ocr_engine_capabilities.get("detection_ms"),
                              recognition_ms=ocr_res.ocr_engine_capabilities.get("recognition_ms"),
                              ocr_wall_ms=round((extraction-before_ocr)*1000,1),
                              declaration_ms=round((response-extraction)*1000,1),
                              serialization_ms=round((done-response)*1000,1),
                              total_ms=round((done-started)*1000,1))
                ocr_results.append(ocr_res)
                ocr_ms_item += float(ocr_res.ocr_duration_ms or 0.0)

            if args.output_dir:
                (output / f"{pid}.json").write_text(json.dumps({
                    "ocr": [r.model_dump(mode="json") for r in ocr_results],
                    "images": [r.model_dump(mode="json") for r in img_records],
                }), encoding="utf8")
            consolidated = consolidate_declarations_across_sides(ocr_results, img_records) if ocr_results else {}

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
            field_checks[fk] = {"expected": expected_val, "predicted": pred_val or None, "matched": matched, "legacy_match": _legacy_match(fk, str(expected_val), str(pred_val))}

        matched_prod = sum(1 for fc in field_checks.values() if fc["matched"])
        eval_prod = len(field_checks)
        p_res = {
            "product_id": pid,
            "product_name": item["product_name"],
            "dataset_tier": item.get("dataset_tier", "baseline_28"),
            "images_evaluated": len(img_records),
            "image_timings": image_times,
            "image_paths": [im["rel_path"] for im in item["images"]],
            "retake_flagged_in_product": retake_item,
            "mean_ocr_confidence": round(sum(o.mean_confidence for o in ocr_results) / max(1, len(ocr_results)), 2),
            "scripts_detected": sorted({o.script_summary.dominant_script for o in ocr_results if o.script_summary}),
            "timings_ms": {
                "preprocess_ms": round(prep_ms_item, 1),
                "ocr_ms": round(ocr_ms_item, 1),
                "rule_engine_ms": round(rule_ms_item, 1),
                "total_ms": round(prep_ms_item + ocr_ms_item + rule_ms_item, 1),
            },
            "product_accuracy_pct": round((matched_prod / max(1, eval_prod)) * 100.0, 2),
            "matched_of_evaluated": f"{matched_prod}/{eval_prod}",
            "field_checks": field_checks,
        }
        product_results.append(p_res)
        with ckpt_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"run_sig": run_sig, "product_id": pid, "result": p_res}) + "\n")

    field_totals: Dict[str, Dict[str, int]] = {}
    failure_cases: List[Dict[str, Any]] = []
    incorrect_extractions = 0
    missed_extractions = 0
    for p in product_results:
        for fk, fc in p["field_checks"].items():
            b = field_totals.setdefault(fk, {"evaluated": 0, "matched": 0, "incorrect": 0, "missed": 0})
            b["evaluated"] += 1
            if fc["matched"]:
                b["matched"] += 1
            else:
                if fc["predicted"] is None:
                    b["missed"] += 1
                    missed_extractions += 1
                else:
                    b["incorrect"] += 1
                    incorrect_extractions += 1
                failure_cases.append({
                    "product_id": p["product_id"],
                    "product_name": p["product_name"],
                    "field": fk,
                    "expected": fc["expected"],
                    "predicted": fc["predicted"],
                    "outcome": "missed" if fc["predicted"] is None else "incorrect",
                    "image_paths": p.get("image_paths", []),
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
    all_images_evaluated = len(seen_sha256)

    baseline_products = [p for p in product_results if p.get("dataset_tier") == "baseline_28"]
    b_evals = sum(len(p["field_checks"]) for p in baseline_products)
    b_hits = sum(1 for p in baseline_products for fc in p["field_checks"].values() if fc["matched"])

    total_prep_ms = sum(p["timings_ms"]["preprocess_ms"] for p in product_results)
    total_ocr_ms = sum(p["timings_ms"]["ocr_ms"] for p in product_results)
    total_rule_ms = sum(p["timings_ms"]["rule_engine_ms"] for p in product_results)
    total_all_ms = sum(p["timings_ms"]["total_ms"] for p in product_results)
    n_prods = max(1, len(product_results))
    n_imgs = max(1, all_images_evaluated)
    ml_probes = _evaluate_hindi_telugu_probes()

    from app.services.r1_metrics import summarize
    from app.services import paddle_bridge
    summary = summarize(manifest, product_results)
    samples = [i["total_ms"] for p in product_results for i in p["image_timings"]
               if i["status"]=="READY" and not i["cache_hits"]]
    if args.fresh and (len(samples) != len(verified) or len(product_results) != len(manifest["products"])):
        raise RuntimeError("Incomplete uncached run. Inspect checkpoint retakes and cache hits before reporting latency.")
    warm = samples[1:]
    latency = dict(cpu=platform.processor(), device="CPU", samples=len(samples), cold_ms=samples[0] if samples else None,
                   warm_mean_ms=round(statistics.mean(warm),1) if warm else None,
                   warm_median_ms=statistics.median(warm) if warm else None,
                   warm_p95_ms=sorted(warm)[int(.95*len(warm))] if len(warm)>=20 else None,
                   warm_under_8s=sum(ms<8000 for ms in warm), warm_count=len(warm))
    if samples:
        import math
        latency.update(mean_ms=round(statistics.mean(samples),1), median_ms=statistics.median(samples),
                       p95_ms=sorted(samples)[math.ceil(.95*len(samples))-1], max_ms=max(samples),
                       under_8s=sum(ms < 8000 for ms in samples), fresh_requested=args.fresh)
    report = {
        "latency": latency,
        "native_models_installed": paddle_bridge.available(),
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "summary": summary,
        "pipeline_cache_version": pipeline_ver,
        "run_signature": run_sig,
        "dependencies": dependencies,
        "legacy_matches": sum(fc["legacy_match"] for p in product_results for fc in p["field_checks"].values()),
        "independent_50_photo_accuracy": summary["status"],
        "physical_language_accuracy": summary["languages"],
        "dataset_target_photos": manifest.get("target_genuine_photos", 50),
        "available_genuine_photos": all_images_evaluated,
        "missing_genuine_photos": max(0, manifest.get("target_genuine_photos", 50) - all_images_evaluated),
        "fifty_photo_benchmark_status": summary["dataset"],
        "products_evaluated": len(product_results),
        "total_annotated_checks": total_evals,
        "correct_extractions": total_hits,
        "incorrect_extractions": incorrect_extractions,
        "missed_extractions": missed_extractions,
        "baseline_28_photo_accuracy_pct": round((b_hits / max(1, b_evals)) * 100.0, 2),
        "baseline_28_matched_of_evaluated": f"{b_hits}/{b_evals}",
        "retake_flagged_images": retake_flagged,
        "overall_annotated_field_accuracy_pct": round((total_hits / max(1, total_evals)) * 100.0, 2),
        "accuracy_threshold_pct": 85.0,
        "accuracy_target_status": "PASS" if (total_hits / max(1, total_evals)) * 100.0 >= 85.0 else "FAIL",
        "per_field_accuracy": per_field_accuracy,
        "hindi_and_telugu_ocr_probes": ml_probes,
        "ocr_engine_capabilities": capabilities,
        "ocr_cache_metrics": get_ocr_cache_metrics(),
        "average_timings_ms_per_product": {
            "preprocess_ms": round(total_prep_ms / n_prods, 1),
            "ocr_ms": round(total_ocr_ms / n_prods, 1),
            "rule_engine_ms": round(total_rule_ms / n_prods, 1),
            "total_ms": round(total_all_ms / n_prods, 1),
        },
        "average_timings_ms_per_image": {
            "preprocess_ms": round(total_prep_ms / n_imgs, 1),
            "ocr_ms": round(total_ocr_ms / n_imgs, 1),
            "total_ms": round((total_prep_ms + total_ocr_ms) / n_imgs, 1),
        },
        "failure_cases": failure_cases,
        "products": product_results,
    }
    out_path = output / "r1_eval_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "products"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
