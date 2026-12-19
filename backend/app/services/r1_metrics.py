"""Aggregate product-field checks. No OCR confidence enters this calculation."""
from collections import Counter

FIELDS = ("product_name", "mrp", "net_quantity", "manufacturer_name", "mfg_pack_date",
          "consumer_care_phone", "unit_sale_price")
EXCLUDED = ("NOT_APPLICABLE", "UNREADABLE", "INSUFFICIENT_EVIDENCE")


def summarize(manifest, results):
    products = {r["product_id"]: r for r in results}
    hashes, verified_photos = set(), set()
    languages = {name: Counter() for name in ("English", "Hindi", "Telugu")}
    totals, fields, excluded = Counter(), {}, Counter()
    incomplete = independent = duplicates = 0
    complete_run = len(products) == len(results) == len(manifest["products"])
    for p in manifest["products"]:
        images = {im["image_id"]: im for im in p["images"]}
        reviewed = p.get("independent_review") == "VERIFIED" and bool(p.get("reviewer_id"))
        if any(im["sha256"] in hashes for im in images.values()):
            duplicates += 1
            continue
        row = products.get(p["product_id"], {})
        complete_run &= row.get("images_evaluated") == len(images)
        confirmed = set()
        for k in sorted(set(FIELDS) | set(p["ground_truth"])):
            meta = p.get("field_metadata", {}).get(k, {})
            expected = p["ground_truth"].get(k)
            refs = p.get("annotation_sources_for_review", {}).get(k, [])
            valid = bool(reviewed and refs and all(i in images for i in refs))
            if not expected:
                if valid and meta.get("status") in EXCLUDED:
                    excluded[meta["status"]] += 1
                else:
                    incomplete += 1
                continue
            check = row.get("field_checks", {}).get(k, {})
            complete_run &= check.get("expected") == expected and "matched" in check
            outcome = "missed" if not check.get("predicted") else "correct" if check.get("matched") else "incorrect"
            for counter in (totals, fields.setdefault(k, Counter())):
                counter[outcome] += 1
            if valid:
                independent += 1
                confirmed.update(refs)
                if meta.get("language") in languages:
                    languages[meta["language"]][outcome] += 1
        for key, im in images.items():
            sha = im["sha256"]
            duplicates += int(sha in hashes)
            hashes.add(sha)
            if key in confirmed and im.get("genuine_verified") and im.get("permission_license") and im.get("image_source"):
                verified_photos.add(sha)

    def stats(c):
        n = sum(c.values())
        return dict(correct=c["correct"], incorrect=c["incorrect"], missed=c["missed"],
                    total=n, accuracy=round(100*c["correct"]/n, 2) if n else None)

    overall = stats(totals)
    eligible = (len(verified_photos) >= 50 and verified_photos == hashes and not duplicates
                and not incomplete and independent == overall["total"])
    status = "BLOCKED"
    if not complete_run:
        status = "NOT VERIFIED"
    elif eligible and overall["total"]:
        status = "PASS" if 100*overall["correct"] >= 85*overall["total"] else "FAIL"
    return dict(**overall, photos=len(hashes), verified_photos=len(verified_photos), products=len(products),
                independent=independent, incomplete=incomplete, duplicates=duplicates,
                excluded={k: excluded[k] for k in EXCLUDED}, status=status,
                dataset="PASS" if eligible else "BLOCKED",
                fields={k: stats(v) for k,v in fields.items()},
                languages={k: stats(v) for k,v in languages.items()})
