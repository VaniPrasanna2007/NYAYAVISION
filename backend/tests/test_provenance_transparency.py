"""Tests for real image provenance metadata across scans, products, evidence viewer & PDF/DOCX reports."""
import io
import json
from PIL import Image, ImageDraw
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.main import app


def _png_bytes() -> bytes:
    img = Image.new("RGB", (600, 400), (250, 250, 250))
    d = ImageDraw.Draw(img)
    d.text((50, 120), "Product Name: Provenance Tea 100g", fill=(15, 30, 54))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_provenance_metadata_persisted_and_rendered_in_reports():
    created_scans: list[str] = []
    with TestClient(app) as client:
        insp_h = {"Authorization": f"Bearer {_login(client, 'inspector@nyayavision.in', 'Inspector@2026!')}"}
        admin_h = {"Authorization": f"Bearer {_login(client, 'admin@nyayavision.in', 'Admin@2026!')}"}
        try:
            meta = {
                "product_context": {"product_name": "TEST Provenance Tea", "category": "cereals_grains", "is_food": True},
                "calibration": {"mode": "none"},
                "provenance": {
                    "image_source_type": "public_web_url",
                    "source_url": "https://example.in/images/tea-pack.jpg",
                    "image_owner": "Retailer Catalog",
                    "collection_date": "2026-12-09",
                    "usage_permitted": False,
                    "manually_verified": False,
                },
                "assignments": [{"side": "front"}],
                "allow_duplicate_across_scans": True,
                "is_test_record": True,
            }
            up = client.post(
                "/api/v1/inspections/scan",
                headers=insp_h,
                data={"metadata_json": json.dumps(meta)},
                files=[("files", ("tea.png", _png_bytes(), "image/png"))],
            )
            assert up.status_code == 201, up.text
            scan_data = up.json()
            scan_id = scan_data["scan_id"]
            created_scans.append(scan_id)

            assert scan_data["provenance"]["source_url"] == "https://example.in/images/tea-pack.jpg"
            assert scan_data["provenance"]["usage_permitted"] is False
            assert scan_data["images"][0]["provenance"]["image_owner"] == "Retailer Catalog"

            ev = client.get(f"/api/v1/inspections/{scan_id}/evidence", headers=insp_h)
            assert ev.status_code == 200
            assert ev.json()["provenance"]["image_source_type"] == "public_web_url"

            prod = client.get(f"/api/v1/products/{scan_data['product_id']}", headers=insp_h)
            assert prod.status_code == 200
            assert prod.json()["provenance"]["image_owner"] == "Retailer Catalog"

            rep = client.post(f"/api/v1/reports/{scan_id}/generate", headers=insp_h, json={"reason": "Provenance report test"}).json()
            pdf_bytes = client.get(f"/api/v1/reports/{scan_id}/{rep['report_id']}/download?format=pdf", headers=insp_h).content
            docx_bytes = client.get(f"/api/v1/reports/{scan_id}/{rep['report_id']}/download?format=docx", headers=insp_h).content

            pdf_text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf_bytes)).pages)
            assert "Retailer Catalog" in pdf_text
            assert "https://example.in/images/tea-pack.jpg" in pdf_text
            assert "No / Unconfirmed" in pdf_text

            doc = Document(io.BytesIO(docx_bytes))
            docx_text = "\n".join(c.text for t in doc.tables for r in t.rows for c in r.cells)
            assert "Retailer Catalog" in docx_text
            assert "public_web_url" in docx_text
        finally:
            for sid in created_scans:
                client.delete(f"/api/v1/inspections/{sid}", headers=admin_h)
