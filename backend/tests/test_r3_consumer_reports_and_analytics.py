"""R3 Tests: PDF generation <5s, Brand/Category Analytics, Consumer Suspicious Reports, and Location Logging."""
from __future__ import annotations

import io
import json
from pathlib import Path
import time

from PIL import Image, ImageDraw
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pypdf import PdfReader

from app.core.config import settings
from app.core.rate_limit import rate_limiter
from app.main import app


def _make_png(lines: list[str], size=(900, 700)) -> bytes:
    img = Image.new("RGB", size, (250, 250, 245))
    draw = ImageDraw.Draw(img)
    y = 60
    for ln in lines:
        draw.text((40, y), ln, fill=(15, 25, 45))
        y += 60
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_r3_consumer_reporting_privacy_triage_location_and_pdf_under_5s():
    rate_limiter.reset()
    created_scans: list[str] = []
    created_reports: list[str] = []
    created_emails: list[str] = []

    with TestClient(app) as client:
        admin_h = _login(client, "admin@nyayavision.in", "Admin@2026!")
        insp_h = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        rev_h = _login(client, "reviewer@nyayavision.in", "Reviewer@2026!")
        viewer_h = _login(client, "viewer@nyayavision.in", "Viewer@2026!")

        consumer_a = f"cons_a_{int(time.time())}@nyayavision.in"
        consumer_b = f"cons_b_{int(time.time())}@nyayavision.in"
        created_emails.extend([consumer_a, consumer_b])
        for em in (consumer_a, consumer_b):
            cu = client.post(
                "/api/v1/admin/users",
                headers=admin_h,
                json={"email": em, "full_name": "Test Consumer", "password": "ConsumerPass@2026", "role": "consumer"},
            )
            assert cu.status_code == 201, cu.text

        cons_a_h = _login(client, consumer_a, "ConsumerPass@2026")
        cons_b_h = _login(client, consumer_b, "ConsumerPass@2026")

        try:
            # 1. Consumer A submits suspicious product report with photo
            img_bytes = _make_png(["MRP Rs. 25.00", "Net Wt 100 g"])
            rep_res = client.post(
                "/api/v1/consumer-reports",
                headers=cons_a_h,
                data={
                    "product_name": "Suspicious Biscuit Pack",
                    "brand": "TestBrandX",
                    "category": "biscuits_bakery",
                    "purchase_location": "Hyderabad Retail Shop",
                    "purchase_date": "2026-12-19",
                    "price_paid": "35.0",
                    "mrp_printed": "25.0",
                    "issue_type": "overcharging_above_mrp",
                    "issue_description": "Retailer charged Rs 35 against printed MRP Rs 25 and tax text missing.",
                    "location_json": json.dumps({"latitude": 17.385, "longitude": 78.4867, "accuracy_meters": 15.0, "permission_status": "granted"}),
                    "is_test_record": "true",
                },
                files=[("files", ("suspect.png", img_bytes, "image/png"))],
            )
            assert rep_res.status_code == 201, rep_res.text
            rep = rep_res.json()
            rid = rep["report_id"]
            created_reports.append(rid)
            assert rep["reference_code"].startswith("CR-")
            assert rep["status"] == "SUBMITTED"
            assert len(rep["images"]) == 1

            # 2. Consumer A can read own report & image; Consumer B is strictly blocked (403)
            assert client.get(f"/api/v1/consumer-reports/{rid}", headers=cons_a_h).status_code == 200
            img_id = rep["images"][0]["image_id"]
            assert client.get(f"/api/v1/consumer-reports/{rid}/images/{img_id}", headers=cons_a_h).status_code == 200
            assert client.get(f"/api/v1/consumer-reports/{rid}", headers=cons_b_h).status_code == 403
            assert client.get(f"/api/v1/consumer-reports/{rid}/images/{img_id}", headers=cons_b_h).status_code == 403
            assert client.get("/api/v1/consumer-reports?include_test=true", headers=cons_b_h).json() == []

            # 3. Consumer cannot mutate triage status (403); Inspector CAN triage (200)
            assert client.patch(
                f"/api/v1/consumer-reports/{rid}/status",
                headers=cons_a_h,
                json={"status": "RESOLVED"},
            ).status_code == 403
            assert client.patch(
                f"/api/v1/consumer-reports/{rid}/status",
                headers=rev_h,
                json={"status": "UNDER_REVIEW"},
            ).status_code == 403

            triage = client.patch(
                f"/api/v1/consumer-reports/{rid}/status",
                headers=insp_h,
                json={"status": "UNDER_REVIEW", "review_note": "Scheduled field inspection follow-up."},
            )
            assert triage.status_code == 200, triage.text
            assert triage.json()["status"] == "UNDER_REVIEW"

            # 4. R3.4 Location logging + R3.1 PDF generation under 5 seconds
            front = _make_png(["Sample Biscuits", "MRP Rs. 20.00", "Net Quantity: 100 g"])
            meta = {
                "product_context": {"product_name": "R3 Latency Biscuit", "brand": "R3Brand", "category": "biscuits_bakery"},
                "calibration": {"mode": "none"},
                "assignments": [{"side": "front"}],
                "allow_duplicate_across_scans": True,
                "is_test_record": True,
                "location": {"permission_status": "denied"},
            }
            up = client.post(
                "/api/v1/inspections/scan",
                headers=insp_h,
                data={"metadata_json": json.dumps(meta)},
                files=[("files", ("front.png", front, "image/png"))],
            )
            assert up.status_code == 201, up.text
            scan_id = up.json()["scan_id"]
            created_scans.append(scan_id)
            assert up.json()["location"]["permission_status"] == "denied"
            assert up.json()["location"]["latitude"] is None

            t0 = time.perf_counter()
            gen = client.post(
                f"/api/v1/reports/{scan_id}/generate",
                headers=insp_h,
                json={"reason": "R3 PDF latency verification"},
            )
            pdf_elapsed_s = time.perf_counter() - t0
            assert gen.status_code == 200, gen.text
            assert pdf_elapsed_s < 5.0, f"PDF generation took {pdf_elapsed_s:.2f}s (target < 5.0s)"

            rpt_id = gen.json()["report_id"]
            dl = client.get(f"/api/v1/reports/{scan_id}/{rpt_id}/download?format=pdf", headers=viewer_h)
            assert dl.status_code == 200
            pdf_text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(dl.content)).pages)
            assert "Location permission denied by operator" in pdf_text

            # 5. R3.2 Analytics brand & category breakdown + filters + empty filter
            ov = client.get("/api/v1/analytics/overview", headers=admin_h)
            assert ov.status_code == 200, ov.text
            ov_data = ov.json()
            assert "brand_distribution" in ov_data
            assert "category_violation_breakdown" in ov_data

            empty_ov = client.get("/api/v1/analytics/overview?brand=__NONEXISTENT_BRAND_XYZ__", headers=admin_h)
            assert empty_ov.status_code == 200
            assert empty_ov.json()["kpis"]["total_inspections"] == 0
            assert empty_ov.json()["brand_distribution"] == []
        finally:
            for sid in created_scans:
                client.delete(f"/api/v1/inspections/{sid}", headers=admin_h)
            db = MongoClient(settings.MONGODB_URI)[settings.MONGODB_DB]
            for rid in created_reports:
                db["consumer_reports"].delete_many({"report_id": rid})
            db["users"].delete_many({"email": {"$in": created_emails}})
            rate_limiter.reset()
