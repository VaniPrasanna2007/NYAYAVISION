import io
import json
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFilter
from fastapi.testclient import TestClient

from app.main import app


def _make_sharp_label_bytes(text: str, fmt: str = "PNG", size=(900, 650)) -> bytes:
    img = Image.new("RGB", size, (250, 250, 245))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, size[0] - 40, size[1] - 40], outline=(15, 30, 54), width=6)
    draw.text((80, 100), text, fill=(15, 30, 54))
    draw.text((80, 170), "MRP Rs. 50.00 (Incl. of all taxes)", fill=(15, 30, 54))
    draw.text((80, 240), "Net Quantity: 100 g", fill=(15, 30, 54))
    draw.text((80, 310), "MFD: 10/2026 | PIN: 110001", fill=(15, 30, 54))
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _make_blurry_dark_bytes(size=(500, 350)) -> bytes:
    img = Image.new("RGB", size, (28, 28, 30))
    draw = ImageDraw.Draw(img)
    draw.text((40, 120), "Faint unreadable text", fill=(45, 45, 48))
    img = img.filter(ImageFilter.GaussianBlur(radius=6))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_single_and_multi_image_uploads_and_validations():
    created_scan_ids = []
    with TestClient(app) as client:
        insp_token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        admin_token = _login(client, "admin@nyayavision.in", "Admin@2026!")
        headers = {"Authorization": f"Bearer {insp_token}"}
        try:

            # 1. Single-image upload (PNG)
            front_png = _make_sharp_label_bytes("FRONT PANEL - CLASSIC CHIPS", fmt="PNG")
            meta_single = {
                "product_context": {
                    "product_name": "Nyaya Test Chips 100g",
                    "brand": "TestBrand",
                    "category": "chips_snacks",
                    "is_food": True,
                },
                "calibration": {"mode": "pdp_dimensions", "pdp_width_cm": 12.0, "pdp_height_cm": 18.0},
                "assignments": [{"side": "front"}],
                "allow_duplicate_across_scans": False,
            }
            r1 = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_single)},
                files=[("files", ("front.png", front_png, "image/png"))],
            )
            assert r1.status_code == 201, r1.text
            d1 = r1.json()
            created_scan_ids.append(d1["scan_id"])
            assert d1["scan_id"].startswith("NYV-")
            assert len(d1["images"]) == 1
            assert d1["images"][0]["side"] == "front"
            assert d1["images"][0]["quality"]["blur_score"] > 0

            # Verify raw & preprocessed images can be retrieved via authenticated endpoint
            img_id = d1["images"][0]["image_id"]
            raw_res = client.get(f"/api/v1/inspections/{d1['scan_id']}/images/{img_id}/raw", headers=headers)
            proc_res = client.get(f"/api/v1/inspections/{d1['scan_id']}/images/{img_id}/preprocessed", headers=headers)
            assert raw_res.status_code == 200
            assert proc_res.status_code == 200

            # 2. Cross-scan duplicate prevention (409 unless allow_duplicate_across_scans=true)
            r_dup_cross = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_single)},
                files=[("files", ("front_again.png", front_png, "image/png"))],
            )
            assert r_dup_cross.status_code == 409

            # 3. Multi-image upload (4 sides: front JPG, back WEBP, left PNG, top JPG)
            f_jpg = _make_sharp_label_bytes("SIDE FRONT MULTI", fmt="JPEG")
            b_webp = _make_sharp_label_bytes("SIDE BACK MULTI", fmt="WEBP")
            l_png = _make_sharp_label_bytes("SIDE LEFT MULTI", fmt="PNG")
            t_jpg = _make_sharp_label_bytes("SIDE TOP MULTI", fmt="JPEG")

            meta_multi = {
                "product_context": {
                    "product_name": "Nyaya Multi-Side Cookies",
                    "brand": "PureBake",
                    "category": "biscuits_bakery",
                },
                "calibration": {"mode": "none"},
                "assignments": [
                    {"side": "front", "crop": {"x": 0.02, "y": 0.02, "width": 0.96, "height": 0.96}},
                    {"side": "back"},
                    {"side": "left"},
                    {"side": "top"},
                ],
                "allow_duplicate_across_scans": False,
            }
            r_multi = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_multi)},
                files=[
                    ("files", ("front.jpg", f_jpg, "image/jpeg")),
                    ("files", ("back.webp", b_webp, "image/webp")),
                    ("files", ("left.png", l_png, "image/png")),
                    ("files", ("top.jpeg", t_jpg, "image/jpeg")),
                ],
            )
            assert r_multi.status_code == 201, r_multi.text
            dm = r_multi.json()
            created_scan_ids.append(dm["scan_id"])
            assert len(dm["images"]) == 4
            assert [i["side"] for i in dm["images"]] == ["front", "back", "left", "top"]
            assert dm["images"][0]["quality"]["user_cropped"] is True

            # 4. Blurry/dark image MUST NOT be marked GOOD
            blur_jpg = _make_blurry_dark_bytes()
            r_blur = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_single)},
                files=[("files", ("blurry.jpg", blur_jpg, "image/jpeg"))],
            )
            assert r_blur.status_code == 201, r_blur.text
            db_res = r_blur.json()
            created_scan_ids.append(db_res["scan_id"])
            assert db_res["overall_readability_status"] == "POOR"
            assert db_res["status"] == "QUALITY_WARNING"
            assert len(db_res["images"][0]["quality"]["warnings"]) > 0

            # 5. Reject spoofed non-image file
            r_bad_bytes = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_single)},
                files=[("files", ("fake.jpg", b"not actually an image", "image/jpeg"))],
            )
            assert r_bad_bytes.status_code == 422

            # 6. Accept small decoded images for quality review
            tiny = _make_sharp_label_bytes("TINY", fmt="PNG", size=(120, 120))
            r_tiny = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_single)},
                files=[("files", ("tiny.png", tiny, "image/png"))],
            )
            assert r_tiny.status_code == 201, r_tiny.text
            created_scan_ids.append(r_tiny.json()["scan_id"])

            # 7. Reject within-scan duplicate image bytes
            unique_dup_png = _make_sharp_label_bytes("DUP WITHIN SCAN", fmt="PNG")
            meta_two = {
                "product_context": {"product_name": "Dup Test", "category": "edible_oils"},
                "assignments": [{"side": "front"}, {"side": "back"}],
            }
            r_dup_in = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_two)},
                files=[
                    ("files", ("a.png", unique_dup_png, "image/png")),
                    ("files", ("b.png", unique_dup_png, "image/png")),
                ],
            )
            assert r_dup_in.status_code == 422

            # 8. List scans includes our created scans
            list_res = client.get("/api/v1/inspections", headers=headers)
            assert list_res.status_code == 200
            listed_ids = {item["scan_id"] for item in list_res.json()}
            for sid in created_scan_ids:
                assert sid in listed_ids
        finally:
            # Cleanup test scans as Admin
            for sid in created_scan_ids:
                del_res = client.delete(
                    f"/api/v1/inspections/{sid}",
                    headers={"Authorization": f"Bearer {admin_token}"},
                )
                assert del_res.status_code == 204
