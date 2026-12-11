import hashlib
import io
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from fastapi.testclient import TestClient

from app.main import app


def _font(size: int = 30):
    for p in [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def _render_png(lines: list[str], size=(1200, 900)) -> bytes:
    img = Image.new("RGB", size, (250, 248, 240))
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 30, size[0] - 30, size[1] - 30], fill=(255, 255, 255), outline=(15, 30, 54), width=14)
    draw.rectangle([30, 30, size[0] - 30, 90], fill=(15, 30, 54))
    f = _font(32)
    y = 130
    for ln in lines:
        draw.text((110, y), ln, fill=(10, 15, 25), font=f)
        y += 75
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_evidence_viewer_coordinate_mapping_comments_and_history():
    created_scans = []
    with TestClient(app) as client:
        insp_token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        rev_token = _login(client, "reviewer@nyayavision.in", "Reviewer@2026!")
        admin_token = _login(client, "admin@nyayavision.in", "Admin@2026!")
        headers = {"Authorization": f"Bearer {insp_token}"}
        rev_headers = {"Authorization": f"Bearer {rev_token}"}

        try:
            front_bytes = _render_png([
                "Product Name: Premium Roasted Almonds",
                "Net Quantity: 250 g",
                "MRP: Rs. 299.00",  # Intentionally missing 'inclusive of all taxes' -> POTENTIAL_ISSUE
            ])
            back_bytes = _render_png([
                "Manufactured by: Apex Nutra Pvt Ltd,",
                "Sector 18, Gurugram 122015",
                "MFD: 11/2026",
                "Consumer Care: support@apexnutra.in 1800-222-3333",
            ])
            front_sha = hashlib.sha256(front_bytes).hexdigest()

            meta = {
                "product_context": {
                    "product_name": "Premium Roasted Almonds 250g",
                    "brand": "Apex",
                    "category": "retail_non_food",
                    "is_food": False,
                    "is_imported": False,
                },
                "calibration": {"mode": "none"},
                "assignments": [
                    {"side": "front", "crop": {"x": 0.05, "y": 0.05, "width": 0.90, "height": 0.90}},
                    {"side": "back"},
                ],
                "allow_duplicate_across_scans": True,
            }

            up = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta)},
                files=[
                    ("files", ("almonds_front.png", front_bytes, "image/png")),
                    ("files", ("almonds_back.png", back_bytes, "image/png")),
                ],
            )
            assert up.status_code == 201, up.text
            scan_id = up.json()["scan_id"]
            created_scans.append(scan_id)
            front_img_id = up.json()["images"][0]["image_id"]

            # Run OCR + Evaluate Evidence
            ocr_res = client.post(f"/api/v1/inspections/{scan_id}/ocr", headers=headers)
            assert ocr_res.status_code == 200, ocr_res.text

            eval_res = client.post(f"/api/v1/inspections/{scan_id}/evaluate", headers=headers)
            assert eval_res.status_code == 200, eval_res.text
            ws = eval_res.json()

            # 1. Verify original image is completely unmodified (byte-for-byte identical SHA-256)
            raw_dl = client.get(f"/api/v1/inspections/{scan_id}/images/{front_img_id}/raw", headers=headers)
            assert raw_dl.status_code == 200
            assert hashlib.sha256(raw_dl.content).hexdigest() == front_sha

            # 2. Verify findings mapped cleanly with source references & original coordinates
            findings_by_rule = {f["rule_id"]: f for f in ws["findings"]}
            assert "LM-PCR-R6-10A" not in findings_by_rule  # Deferred 2027 rule excluded
            assert "LM-PCR-R5-OMITTED" not in findings_by_rule  # Omitted rule excluded

            mrp_f = findings_by_rule["LM-PCR-R6-1E"]
            assert mrp_f["visual_indicator"] == "POTENTIAL_ISSUE"  # Missing 'inclusive of all taxes'
            assert mrp_f["evidence_side"] == "front"
            assert mrp_f["ocr_confidence"] > 0
            assert mrp_f["source_reference"]["source_page_number"]
            assert mrp_f["evidence_bbox_original"] is not None
            ox1, oy1, ox2, oy2 = mrp_f["evidence_bbox_original"]
            assert 0 <= ox1 < ox2 <= 1200
            assert 0 <= oy1 < oy2 <= 900

            nq_f = findings_by_rule["LM-PCR-R6-1C"]
            assert nq_f["visual_indicator"] == "PASS"
            assert nq_f["evidence_side"] == "front"

            coo_f = findings_by_rule["LM-PCR-R6-1AA"]
            assert coo_f["visual_indicator"] == "NOT_APPLICABLE"

            font_f = findings_by_rule["LM-PCR-R7-FONT"]
            assert font_f["visual_indicator"] == "REVIEW_REQUIRED"

            # 3. Manual verification status update (Reviewer/Admin) preserves automated_indicator & writes review_history
            upd_res = client.patch(
                f"/api/v1/inspections/{scan_id}/findings/{mrp_f['finding_id']}",
                headers=rev_headers,
                json={
                    "visual_indicator": "REVIEW_REQUIRED",
                    "reason": "Tax clause printed on folded bottom flap; escalating for secondary check.",
                },
            )
            assert upd_res.status_code == 200, upd_res.text
            ws2 = upd_res.json()
            updated_mrp = next(f for f in ws2["findings"] if f["finding_id"] == mrp_f["finding_id"])
            assert updated_mrp["visual_indicator"] == "REVIEW_REQUIRED"
            assert updated_mrp["automated_indicator"] == "POTENTIAL_ISSUE"
            assert updated_mrp["manual_updated_by"] == "reviewer@nyayavision.in"

            # 4. Add Reviewer Comment linked to finding & region
            cmt_res = client.post(
                f"/api/v1/inspections/{scan_id}/comments",
                headers=rev_headers,
                json={
                    "text": "Confirmed blurred crease near MRP line on front pouch.",
                    "finding_id": mrp_f["finding_id"],
                    "image_id": front_img_id,
                    "side": "front",
                    "bbox_original": mrp_f["evidence_bbox_original"],
                },
            )
            assert cmt_res.status_code == 200, cmt_res.text
            ws3 = cmt_res.json()
            assert len(ws3["comments"]) == 1
            assert ws3["comments"][0]["finding_id"] == mrp_f["finding_id"]
            action_types = [h["action_type"] for h in ws3["review_history"]]
            assert "COMMENT_ADDED" in action_types
            assert "FINDING_STATUS_UPDATED" in action_types
            assert "EVIDENCE_EVALUATED" in action_types
            assert "OCR_EXTRACTION_RUN" in action_types
        finally:
            for sid in created_scans:
                client.delete(
                    f"/api/v1/inspections/{sid}",
                    headers={"Authorization": f"Bearer {admin_token}"},
                )
