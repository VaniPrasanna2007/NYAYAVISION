"""Private intake. Validate signed references before reading any predictions.

Run from backend with python -m eval.validate_intake --help. Never writes MongoDB.
"""
import argparse
import hashlib
import json
import re
from datetime import date
from pathlib import Path
from uuid import uuid4

from app.schemas.inspection import ProductContextInput, ScanImageRecord
from app.services.r1_metrics import FIELDS, EXCLUDED
from app.services import storage_service

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]


def template(kind):
    photo = dict(image_id="", filename="", side="", sha256="", source="", permission_ref="",
                 original_verified=False, visual_duplicate_check=False, scripts=[])
    review = dict(annotator_id="", reviewer_id="", reviewed_on="", signed_record_ref="")
    item = dict(case_id="", product_id="", product_context={}, images=[photo], review=review)
    if kind == "R1":
        photo["fields"] = {k:dict(status="", text="", language="", reason="") for k in FIELDS}
    else:
        item["targets"] = [dict(rule_id="", issue_code="", positive=None,
                                evidence_text="", image_id="", region=[], applicability="")]
    return dict(kind=kind, cases=[item])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def present(obj, *keys):
    for k in keys:
        require(isinstance(obj.get(k), str) and obj[k].strip(), f"Missing {k}")


def valid_id(value):
    return isinstance(value,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",value)


def validate(data, folder):
    kind = data["kind"]
    require(kind in ("R1","R2") and data["cases"], "Empty or unknown intake")
    existing = json.loads((BASE/"r1_dataset_manifest.json").read_bytes())["products"]
    rules = json.loads((BASE.parent/"app/knowledge_base/mvp_rules_subset.json").read_bytes())["rules"]
    active = {r["rule_id"] for r in rules if r["is_active"]}
    seen, ids, cases = set(), set(), set()
    if kind == "R1":
        for p in existing:
            seen.update(i["sha256"] for i in p["images"])
            ids.update(i["image_id"] for i in p["images"])
    count = 0
    for case in data["cases"]:
        cid = case["case_id"]
        require(valid_id(cid) and cid not in cases, "Invalid or reused case ID")
        cases.add(cid)
        present(case, "product_id")
        present(case["product_context"], "product_name", "category")
        ProductContextInput.model_validate(case["product_context"])
        review = case["review"]
        present(review,"annotator_id","reviewer_id","signed_record_ref","reviewed_on")
        require(review["annotator_id"].strip().casefold() != review["reviewer_id"].strip().casefold(),
                "Independent reviewer required")
        require(date.fromisoformat(review["reviewed_on"]) <= date.today(), "Future review date")
        sizes = {}
        require(case["images"], "No original")
        for im in case["images"]:
            present(im,"filename","source","permission_ref","sha256")
            key = im["image_id"]
            require(valid_id(key) and key not in ids, "Invalid or reused image ID")
            ids.add(key)
            require(im["side"] in ("front","back","side","left","right","top","bottom"), "Unknown view")
            require(im["original_verified"] is True and im["visual_duplicate_check"] is True,
                    "Require physical original and manual crop/duplicate review")
            require(isinstance(im["scripts"],list) and im["scripts"] and
                    all(isinstance(s,str) and s.strip() for s in im["scripts"]), "Missing script")
            path = (folder/im["filename"]).resolve()
            require(path.parent == folder.resolve() and path.is_file(), "Keep originals beside intake JSON")
            require(path.stat().st_size <= 15*1024*1024, "Image exceeds upload limit")
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            require(digest == im["sha256"] and digest not in seen, "Duplicate or mismatched SHA-256")
            seen.add(digest)
            sizes[key] = storage_service.validate_and_inspect_upload(raw,path.name)[3:5]
            count += 1
            if kind == "R1":
                require(set(im["fields"]) == set(FIELDS), "Missing field dispositions")
                for field in im["fields"].values():
                    if field["status"] in EXCLUDED:
                        present(field,"reason")
                        require(not field.get("text"), "Excluded field has transcription")
                    else:
                        require(field["status"] == "VISIBLE", "Invalid visibility")
                        present(field,"text","language")
                        for lang,lo,hi,script in (("Hindi",0x900,0x97f,"Devanagari"),("Telugu",0xc00,0xc7f,"Telugu")):
                            if field["language"] == lang:
                                require(script in im["scripts"] and any(lo<=ord(c)<=hi for c in field["text"]),
                                        "Missing original script transcription")
        if kind == "R2":
            targets = set()
            require(case["targets"], "No adjudicated target")
            for target in case["targets"]:
                present(target,"evidence_text","applicability","rule_id","image_id")
                rid = target["rule_id"]
                require(rid in active and rid not in targets, "Unknown or repeated target rule")
                targets.add(rid)
                require(type(target["positive"]) is bool, "Missing verified outcome")
                if target["positive"]:
                    present(target,"issue_code")
                else:
                    require(not target["issue_code"], "Unexpected issue on negative control")
                w,h = sizes[target["image_id"]]
                x,y,r,b = target["region"]
                require(0 <= x < r <= w and 0 <= y < b <= h, "Region outside original")
    return dict(kind=kind, cases=len(cases), originals=count, human_authenticity="NOT VERIFIED")


def score(target, finding, doc):
    from eval.evaluate_r2_rules import supported_issue
    predicted = bool(finding and finding["rule_id"] == target["rule_id"] and supported_issue(finding, doc))
    hit = False
    if predicted:
        exp = finding["structured_explanation"]
        x,y,r,b = exp["evidence_region"]
        a,c,d,e = target["region"]
        hit = (target["positive"] and exp["evidence_image_id"] == target["image_id"]
               and max(x,a) < min(r,d) and max(y,c) < min(b,e)
               and finding["issue_code"] == target["issue_code"])
    return dict(rule_id=target["rule_id"], label_positive=target["positive"],
                expected_issue=target["issue_code"], issue_predicted=predicted, issue_hit=hit,
                prediction=finding.get("r2_classification") if finding else None,
                predicted_issue=finding.get("issue_code") if finding else None,
                outcome=("TP" if hit else "FN") if target["positive"] else ("FP" if predicted else "TN"))


def evaluate(data,folder):
    from app.services.ocr_service import extract_ocr_for_image
    from app.services.preprocessing_service import preprocess_package_image
    from app.services.price_review import consolidate_declarations_across_sides
    from eval.evaluate_r2_rules import _evaluate_single_rule, _build_r2_classification_and_explanation, issue_metrics
    require(data["kind"] == "R2","Use the dedicated R1 benchmark after manifest review")
    rules = json.loads((BASE.parent/"app/knowledge_base/mvp_rules_subset.json").read_bytes())["rules"]
    rows = []
    positives = set()
    for case in data["cases"]:
        sid = "EVAL-R2-"+uuid4().hex
        dirs = storage_service.get_scan_dirs(sid)
        records, results = [], []
        try:
            for im in case["images"]:
                key = im["image_id"]
                path = (folder/im["filename"]).resolve()
                require(path.parent == folder.resolve(), "Outside intake")
                raw = path.read_bytes()
                digest,mime,ext,*_ = storage_service.validate_and_inspect_upload(raw,path.name)
                require(digest == im["sha256"],"Changed original")
                crop,proc,quality,geometry = preprocess_package_image(raw)
                def save(group, suffix, content):
                    return storage_service.save_bytes_confined(dirs[group]/(key+suffix),content)
                rec = ScanImageRecord(image_id=key,side=im["side"],original_filename=path.name,
                    mime_type=mime,file_size_bytes=len(raw),sha256=digest,quality=quality,geometry=geometry,
                    raw_rel_path=save("raw",ext,raw),cropped_rel_path=save("cropped",".png",crop),
                    preprocessed_rel_path=save("preprocessed",".png",proc))
                records.append(rec)
                if not quality.retake_required:
                    results.append(extract_ocr_for_image(rec,use_cache=False))
            fields = consolidate_declarations_across_sides(results, records) if results else {}
            doc = dict(product_context=case["product_context"],calibration={"mode":"none"},
                       images=[r.model_dump(mode="json") for r in records],
                       extracted_declarations={k:v.model_dump(mode="json") for k,v in fields.items()})
            predictions = {}
            for index,rule in enumerate(rules,1):
                finding = _evaluate_single_rule(index,rule,"PRIVATE-EVAL",doc)
                if finding:
                    predictions[finding.rule_id] = _build_r2_classification_and_explanation(
                        finding.model_dump(mode="json"),doc)
            for target in case["targets"]:
                if target["positive"]:
                    positives.add(case["case_id"])
                row = score(target,predictions.get(target["rule_id"]),doc)
                rows.append(dict(case_id=case["case_id"],**row))
        finally:
            storage_service.delete_scan_storage(sid)
    return dict(known_issue_cases=len(positives),shortfall=max(0,20-len(positives)),
                metrics=issue_metrics(rows),results=rows,acceptance="BLOCKED" if len(positives)<20 else "NOT VERIFIED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--template",choices=["R1","R2"])
    group.add_argument("--file",type=Path)
    parser.add_argument("--evaluate",action="store_true")
    args = parser.parse_args()
    if args.template:
        output = template(args.template)
    else:
        manifest = json.loads(args.file.read_text(encoding="utf-8-sig"))
        output = validate(manifest,args.file.parent)
        if args.evaluate:
            output.update(evaluate(manifest,args.file.parent))
    print(json.dumps(output,indent=2))
