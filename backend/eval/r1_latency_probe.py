"""Targeted uncached profiling. Does not change the complete R1 benchmark."""
import hashlib
import json
import time
import uuid
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"backend"))
from app.services import ocr_service, storage_service
from app.services.preprocessing_service import preprocess_package_image
from app.services.price_review import consolidate_declarations_across_sides
from app.schemas.inspection import ScanImageRecord


def main():
    numbers = tuple(map(int, sys.argv[1:])) or (4,11,14,23,29,31)
    folder = Path(__file__).parent
    dataset = json.loads((folder/"r1_dataset_manifest.json").read_bytes())
    images = {im["image_id"]:im for p in dataset["products"] for im in p["images"]}
    report = {"pipeline":ocr_service.get_pipeline_cache_version(),"samples":[]}
    scan_id = f"EVAL-FOCUS-{uuid.uuid4().hex}"
    dirs = storage_service.get_scan_dirs(scan_id)
    try:
        for number in numbers:
            im = images[f"R1-IMG-{number:02d}"]
            start = time.perf_counter()
            path = ROOT/im["rel_path"]
            data = path.read_bytes()
            digest, mime, ext, *_ = storage_service.validate_and_inspect_upload(data,path.name)
            assert digest == im["sha256"]
            decoded = time.perf_counter()
            cropped,proc,quality,geometry = preprocess_package_image(data)
            rec = ScanImageRecord(image_id=im["image_id"],side=im["side"],sha256=digest,
                original_filename=path.name,mime_type=mime,file_size_bytes=len(data),quality=quality,geometry=geometry,
                raw_rel_path=storage_service.save_bytes_confined(dirs["raw"]/f"{number}{ext}",data),
                cropped_rel_path=storage_service.save_bytes_confined(dirs["cropped"]/f"{number}.png",cropped),
                preprocessed_rel_path=storage_service.save_bytes_confined(dirs["preprocessed"]/f"{number}.png",proc))
            ready = time.perf_counter()
            first = ocr_service.extract_ocr_stage_a(rec,use_cache=False)
            stage_a = time.perf_counter()
            result = ocr_service.extract_ocr_stage_b_refine(rec,first,use_cache=False)
            stage_b = time.perf_counter()
            fields = consolidate_declarations_across_sides([result],[rec])
            json.dumps({k:v.model_dump(mode="json") for k,v in fields.items()})
            end = time.perf_counter()
            ms = lambda t:round(1000*t,1)
            sample = dict(image_id=rec.image_id,engine=result.ocr_engine,decode_ms=ms(decoded-start),
                prep_ms=ms(ready-decoded),initial_ms=ms(stage_a-ready),refinement_ms=ms(stage_b-stage_a),
                fields_response_ms=ms(end-stage_b),total_ms=ms(end-start),
                retries=result.retry_variants_used,
                detections=result.ocr_engine_capabilities.get("detection_ms"),
                recognition=result.ocr_engine_capabilities.get("recognition_ms"))
            print(number, sample["total_ms"],ascii([fields["mrp"].normalized_value,fields["product_name"].normalized_value,
                fields["consumer_care"].meta.get("phone")]), flush=True)
            report["samples"].append(sample)
    finally:
        storage_service.delete_scan_storage(scan_id)
    (folder/("r1_latency_targeted.json" if sys.argv[1:] else "r1_latency_probe.json")).write_text(json.dumps(report,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
