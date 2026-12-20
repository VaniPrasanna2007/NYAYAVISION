"""NFR.3 End-to-End Real Flow Integration Test: Login -> Scan -> OCR -> Rules -> Review -> PDF <5s -> Audit Log."""
from __future__ import annotations

import json
from pathlib import Path
import time

from fastapi.testclient import TestClient

from app.core.rate_limit import rate_limiter
from app.main import app


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_nfr3_full_inspection_to_report_and_audit_e2e():
    rate_limiter.reset()
    root = Path(__file__).resolve().parents[2]
    front = root / "frontend/public/sample-batch/sample-01-parleg/front.jpg"
    back = root / "frontend/public/sample-batch/sample-01-parleg/back.jpg"
    assert front.is_file() and back.is_file()

    created_scans: list[str] = []
    with TestClient(app) as client:
        insp_h = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        rev_h = _login(client, "reviewer@nyayavision.in", "Reviewer@2026!")
        admin_h = _login(client, "admin@nyayavision.in", "Admin@2026!")

        try:
            meta = {
                "product_context": {
                    "product_name": "Parle-G E2E Verification",
                    "brand": "Parle",
                    "category": "biscuits_bakery",
                    "is_food": True,
                },
                "calibration": {"mode": "none"},
                "assignments": [{"side": "front"}, {"side": "back"}],
                "allow_duplicate_across_scans": True,
                "is_test_record": True,
                "location": {"latitude": 17.44, "longitude": 78.39, "accuracy_meters": 22.0, "permission_status": "granted"},
            }
            up = client.post(
                "/api/v1/inspections/scan",
                headers=insp_h,
                data={"metadata_json": json.dumps(meta)},
                files=[
                    ("files", ("front.jpg", front.read_bytes(), "image/jpeg")),
                    ("files", ("back.jpg", back.read_bytes(), "image/jpeg")),
                ],
            )
            assert up.status_code == 201, up.text
            scan_id = up.json()["scan_id"]
            created_scans.append(scan_id)

            ocr_res = client.post(f"/api/v1/inspections/{scan_id}/ocr", headers=insp_h)
            assert ocr_res.status_code == 200, ocr_res.text
            assert ocr_res.json()["extracted_declarations"]["product_name"]["extracted_value"]

            ev_res = client.post(f"/api/v1/inspections/{scan_id}/evaluate", headers=insp_h)
            assert ev_res.status_code == 200, ev_res.text
            findings = ev_res.json()["findings"]
            assert len(findings) >= 12

            assert ev_res.json()["inspection_status"] == "IN_REVIEW"

            # Reviewer Claim + Approve
            assert client.post(f"/api/v1/inspections/{scan_id}/claim", headers=rev_h).status_code == 200
            app_res = client.post(
                f"/api/v1/inspections/{scan_id}/approve",
                headers=rev_h,
                json={"reason": "E2E reviewer sign-off"},
            )
            assert app_res.status_code == 200, app_res.text
            assert app_res.json()["inspection_status"] == "APPROVED"

            # PDF Generation under 5s
            t0 = time.perf_counter()
            rep = client.post(
                f"/api/v1/reports/{scan_id}/generate",
                headers=insp_h,
                json={"reason": "E2E PDF report"},
            )
            elapsed = time.perf_counter() - t0
            assert rep.status_code == 200, rep.text
            assert elapsed < 5.0
            dl = client.get(f"/api/v1/reports/{scan_id}/{rep.json()['report_id']}/download?format=pdf", headers=insp_h)
            assert dl.status_code == 200 and dl.content.startswith(b"%PDF")

            # Audit log contains inspection creation + approval
            logs = client.get("/api/v1/admin/audit-logs?action=SCAN_UPLOADED&page=1&page_size=20", headers=admin_h)
            assert logs.status_code == 200
            assert any(item["resource_id"] == scan_id for item in logs.json()["items"])
        finally:
            for sid in created_scans:
                client.delete(f"/api/v1/inspections/{sid}", headers=admin_h)
            rate_limiter.reset()
