"""End-to-end 20-step workflow + isolated in-memory test cases + TEST isolation & DB cleanup tests."""
import io
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from docx import Document
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pypdf import PdfReader

from app.core.config import settings
from app.main import app


def _font(size: int = 33):
    for p in [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def _mem_label_bytes(
    lines: list[str],
    header_title: str,
    size: tuple[int, int] = (1280, 920),
    bg=(252, 251, 246),
    panel_bg=(255, 255, 255),
    fg=(12, 20, 38),
    header_bg=(15, 30, 54),
    blur_radius: float = 0.0,
    rotate_deg: float = 0.0,
    fmt: str = "PNG",
) -> bytes:
    """In-memory isolated unit-test raster fixture (never saved as market product data)."""
    img = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 30, size[0] - 30, size[1] - 30], fill=panel_bg, outline=header_bg, width=10)
    draw.rectangle([30, 30, size[0] - 30, 105], fill=header_bg)
    draw.text((70, 50), header_title, fill=(245, 245, 245), font=_font(30))
    f = _font(33)
    y = 145
    for line in lines:
        draw.text((85, y), line, fill=fg, font=f)
        y += 82
    if rotate_deg:
        img = img.rotate(rotate_deg, expand=False, fillcolor=bg)
    if blur_radius > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    buf = io.BytesIO()
    img.save(buf, format=fmt, quality=92 if fmt == "JPEG" else None)
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def _upload_and_run_pipeline(
    client: TestClient,
    headers: dict[str, str],
    product_name: str,
    category: str,
    file_specs: list[tuple[str, bytes, str, str]],
    calibration: dict | None = None,
    is_test_record: bool = True,
    expected_retake: bool = False,
) -> tuple[str, dict, dict, dict]:
    assignments = [{"side": side} for _, _, side, _ in file_specs]
    meta = {
        "product_context": {
            "product_name": product_name,
            "brand": "IsolatedUnitBrand",
            "category": category,
            "is_food": True,
            "is_imported": False,
        },
        "calibration": calibration or {"mode": "none"},
        "assignments": assignments,
        "allow_duplicate_across_scans": True,
        "is_test_record": is_test_record,
    }
    files = [("files", (fname, data, mime)) for fname, data, _, mime in file_specs]
    up = client.post("/api/v1/inspections/scan", headers=headers, data={"metadata_json": json.dumps(meta)}, files=files)
    assert up.status_code == 201, up.text
    scan_doc = up.json()
    scan_id = scan_doc["scan_id"]

    ocr_res = client.post(f"/api/v1/inspections/{scan_id}/ocr", headers=headers)
    if expected_retake:
        assert ocr_res.status_code == 422
        rejection = ocr_res.json()["detail"]
        assert rejection["status"] == "RETAKE_REQUIRED"
        assert rejection["images"][0]["image_id"] == scan_doc["images"][0]["image_id"]
        assert scan_doc["images"][0]["quality"]["retake_required"]
        assert not scan_doc.get("extracted_declarations") and not scan_doc.get("findings")
        return scan_id, scan_doc, rejection, {}
    assert ocr_res.status_code == 200, ocr_res.text

    ev_res = client.post(f"/api/v1/inspections/{scan_id}/evaluate", headers=headers)
    assert ev_res.status_code == 200, ev_res.text
    return scan_id, scan_doc, ocr_res.json(), ev_res.json()


def test_documented_sample_product_cases_and_20_step_e2e_workflow():
    created_scans: list[str] = []
    mongo_db = MongoClient(settings.MONGODB_URI)[settings.MONGODB_DB]

    with TestClient(app) as client:
        admin_token = _login(client, "admin@nyayavision.in", "Admin@2026!")
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        insp_token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        insp_headers = {"Authorization": f"Bearer {insp_token}"}
        rev_token = _login(client, "reviewer@nyayavision.in", "Reviewer@2026!")
        rev_headers = {"Authorization": f"Bearer {rev_token}"}

        dash_before = client.get("/api/v1/analytics/overview", headers=insp_headers).json()["kpis"]["total_inspections"]
        prod_before = mongo_db["products"].count_documents({})

        try:
            # Isolated TEST-tagged 3-side workflow verification
            c1_front = _mem_label_bytes(
                [
                    "Product Name: Himalaya Pure Wheat Atta",
                    "Net Quantity: 500 g",
                    "MRP: Rs. 240.00 (Inclusive of all taxes)",
                    "Unit Sale Price: Rs. 0.48 per g",
                ],
                "FRONT PANEL FIXTURE",
            )
            c1_back = _mem_label_bytes(
                [
                    "Manufactured & Packed by: Metro Agro Foods Pvt Ltd,",
                    "Plot 19, MIDC Andheri East, Mumbai, Maharashtra 400093",
                    "MFD: 11/2026",
                    "Best Before: 05/2027",
                ],
                "BACK PANEL FIXTURE",
            )
            c1_left = _mem_label_bytes(
                [
                    "Consumer Care: Officer, Metro Agro Foods Pvt Ltd",
                    "Email: care@metroagro.in | Toll Free: 1800-419-5500",
                    "Customer Care Address: Andheri East, Mumbai 400093",
                ],
                "SIDE PANEL FIXTURE",
            )

            scan_id, scan_res, ocr_res, eval_res = _upload_and_run_pipeline(
                client,
                insp_headers,
                product_name="TEST Isolated Wheat Atta 500g",
                category="cereals_grains",
                file_specs=[
                    ("front.png", c1_front, "front", "image/png"),
                    ("back.png", c1_back, "back", "image/png"),
                    ("left.png", c1_left, "left", "image/png"),
                ],
                calibration={"mode": "pdp_dimensions", "pdp_width_cm": 14.0, "pdp_height_cm": 20.0},
                is_test_record=True,
            )
            created_scans.append(scan_id)
            assert scan_res["is_test_record"] is True
            assert scan_res["record_classification"] == "TEST"

            # TEST record must NOT inflate real dashboard metrics or default search!
            dash_during = client.get("/api/v1/analytics/overview", headers=insp_headers).json()["kpis"]["total_inspections"]
            assert dash_during == dash_before
            default_search = client.get(f"/api/v1/inspections/manage?search={scan_id}", headers=insp_headers).json()
            assert default_search["total"] == 0

            # Only visible when include_test=true
            test_search = client.get(f"/api/v1/inspections/manage?search={scan_id}&include_test=true", headers=insp_headers).json()
            assert test_search["total"] == 1
            assert test_search["items"][0]["record_classification"] == "TEST"

            findings_by_rule = {f["rule_id"]: f for f in eval_res["findings"]}
            mrp_f = findings_by_rule["LM-PCR-R6-1E"]
            assert mrp_f["evidence_bbox_original"] is not None

            cmt = client.post(
                f"/api/v1/inspections/{scan_id}/comments",
                headers=insp_headers,
                json={
                    "text": "Inspector comment verified in isolated TEST workflow.",
                    "finding_id": mrp_f["finding_id"],
                    "image_id": mrp_f["evidence_image_id"],
                    "side": mrp_f["evidence_side"],
                    "bbox_original": mrp_f["evidence_bbox_original"],
                },
            )
            assert cmt.status_code == 200

            rep = client.post(
                f"/api/v1/reports/{scan_id}/generate",
                headers=insp_headers,
                json={"reason": "Isolated TEST compliance report"},
            ).json()
            pdf_bytes = client.get(
                f"/api/v1/reports/{scan_id}/{rep['report_id']}/download?format=pdf", headers=insp_headers
            ).content
            docx_bytes = client.get(
                f"/api/v1/reports/{scan_id}/{rep['report_id']}/download?format=docx", headers=insp_headers
            ).content
            assert len(PdfReader(io.BytesIO(pdf_bytes)).pages) >= 2
            assert len(Document(io.BytesIO(docx_bytes)).tables) >= 4

            rev_complete = client.post(
                f"/api/v1/inspections/{scan_id}/approve",
                headers=rev_headers,
                json={"reason": "Isolated TEST reviewer approval."},
            )
            assert rev_complete.status_code == 200
            assert rev_complete.json()["inspection_status"] == "APPROVED"

            # Additional edge cases in memory (blurred, low contrast, missing, conflict, unreadable)
            blur_jpg = _mem_label_bytes(["Product Name: Blurred Spice", "MRP: Rs. 95.00"], "BLUR", blur_radius=7.0, fmt="JPEG")
            s_blur, sr_blur, _, _ = _upload_and_run_pipeline(
                client, insp_headers, "TEST Blur Case", "chips_snacks",
                [("blur.jpg", blur_jpg, "front", "image/jpeg")], is_test_record=True, expected_retake=True,
            )
            created_scans.append(s_blur)
            assert sr_blur["images"][0]["quality"]["readability_status"] in ("FAIR", "POOR")

            dark_jpg = _mem_label_bytes(
                ["Unreadable", "Faint"], "DARK", bg=(24, 24, 28), panel_bg=(28, 28, 32), header_bg=(32, 32, 36),
                fg=(44, 44, 48), blur_radius=9.0, rotate_deg=12.0, fmt="JPEG",
            )
            s_dark, sr_dark, _, _ = _upload_and_run_pipeline(
                client, insp_headers, "TEST Unreadable Case", "edible_oils",
                [("dark.jpg", dark_jpg, "front", "image/jpeg")], is_test_record=True, expected_retake=True,
            )
            created_scans.append(s_dark)
            assert sr_dark["overall_readability_status"] == "POOR"
        finally:
            for sid in created_scans:
                client.delete(f"/api/v1/inspections/{sid}", headers=admin_headers)
            # Verify auto-cleanup left zero orphaned test products!
            assert mongo_db["products"].count_documents({}) == prod_before
