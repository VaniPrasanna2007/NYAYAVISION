"""Compare current declaration extraction on a complete isolated OCR run.

Run from backend with python -m eval.replay_r1 storage/eval_tmp/<run>.
This never replaces a fresh end-to-end timing or independent acceptance test.
"""
import argparse
import hashlib
import json
import uuid
from pathlib import Path

from app.schemas.ocr import ImageOCRResult
from app.services import storage_service
from eval.evaluate_r1_accuracy import (
    REPO_ROOT, ScanImageRecord, _match_field, consolidate_declarations_across_sides,
    get_pipeline_cache_version,
)


def replay(folder: Path):
    manifest_bytes = Path(__file__).with_name("r1_dataset_manifest.json").read_bytes()
    digest = hashlib.sha256(manifest_bytes).hexdigest()
    baseline = json.loads(Path(__file__).with_name("r1_eval_report.json").read_bytes())
    source = json.loads((folder / "r1_eval_report.json").read_bytes())
    if any(report["manifest_sha256"] != digest for report in (source, baseline)):
        raise ValueError("Manifest differs from the benchmark")
    previous = {p["product_id"]: p["field_checks"] for p in baseline["products"]}
    checks = []
    for item in json.loads(manifest_bytes)["products"]:
        pid = item["product_id"]
        payload = json.loads((folder / f"{pid}.json").read_bytes())
        records = [ScanImageRecord.model_validate(r) for r in payload["images"]]
        results = [ImageOCRResult.model_validate(r) for r in payload["ocr"]]
        scan = "EVALR1-" + uuid.uuid4().hex
        dirs = storage_service.get_scan_dirs(scan)
        try:
            for record, entry in zip(records, item["images"], strict=True):
                data = (REPO_ROOT / entry["rel_path"]).read_bytes()
                if not (record.image_id == entry["image_id"] and record.side.value == entry["side"]
                        and record.sha256 == entry["sha256"] == hashlib.sha256(data).hexdigest()):
                    raise ValueError(f"Image mismatch for {pid}")
                record.raw_rel_path = storage_service.save_bytes_confined(
                    dirs["raw"] / f"{record.image_id}.jpg", data)
            if [(r.image_id,r.side) for r in results] != [
                    (r.image_id,r.side) for r in records if not r.quality.retake_required]:
                raise ValueError(f"OCR side mismatch for {pid}")
            fields = consolidate_declarations_across_sides(results, records)
        finally:
            storage_service.delete_scan_storage(scan)
        for key, expected in item["ground_truth"].items():
            if not expected:
                continue
            old = previous[pid][key]
            if old["expected"] != expected:
                raise ValueError(f"Changed reference for {pid}/{key}")
            if key in ("consumer_care_email", "consumer_care_phone", "packer_name", "packer_address"):
                parent = "consumer_care" if key.startswith("consumer") else "packer_details"
                field = fields[parent]
                value = field.subfields.get(key)
            else:
                field = fields[key]
                value = field.normalized_value or field.extracted_value
            checks.append(dict(product=pid, field=key, previous=old["matched"],
                               matched=_match_field(key, str(expected), str(value or "")),
                               status=field.r1_status.value, predicted=value, expected=expected))
    return dict(scope="Declaration replay only", manifest_sha256=digest,
                source_pipeline=source["pipeline_cache_version"],
                current_pipeline=get_pipeline_cache_version(),
                correct=sum(row["matched"] for row in checks), total=len(checks),
                regressions=[row for row in checks if row["previous"] and not row["matched"]],
                changes=[row for row in checks if row["previous"] != row["matched"]],
                checks=checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report = replay(parser.parse_args().folder)
    print(json.dumps(report, indent=2))
    raise SystemExit(int(bool(report["regressions"])))
