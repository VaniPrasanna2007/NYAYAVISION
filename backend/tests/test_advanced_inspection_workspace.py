import io
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from fastapi.testclient import TestClient

from app.main import app


def _font(size: int = 32):
    for p in [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def _render_png(lines: list[str], size=(1200, 900)) -> bytes:
    img = Image.new("RGB", size, (250, 248, 240))
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 30, size[0] - 30, size[1] - 30], fill=(255, 255, 255), outline=(15, 30, 54), width=12)
    f = _font(32)
    y = 100
    for ln in lines:
        draw.text((90, y), ln, fill=(10, 15, 25), font=f)
        y += 70
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_optional_name_six_stage_progress_matrix_conflicts_and_confidence():
    created_scans: list[str] = []
    with TestClient(app) as client:
        insp_token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        admin_token = _login(client, "admin@nyayavision.in", "Admin@2026!")
        headers = {"Authorization": f"Bearer {insp_token}"}

        try:
            front_png = _render_png([
                "PRODUCT NAME: ISOLATED UNIT TEST CRACKERS",
                "NET WT: 100 g",
                "MRP Rs. 40.00 (INCL. OF ALL TAXES)",
            ])
            back_png = _render_png([
                "MFD BY: TEST FOODS INDIA PVT LTD, PUNE PIN-411001",
                "MFD: 10/2026",
                "BEST BEFORE 6 MONTHS",
                "CONSUMER CARE: care@testfoods.example 1800-000-111",
            ])

            # 1. Single-side scan with omitted product_name
            meta_single = {
                "product_context": {"category": "biscuits_bakery"},
                "assignments": [{"side": "front"}],
                "allow_duplicate_across_scans": True,
                "is_test_record": True,
            }
            up1 = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_single)},
                files=[("files", ("unit_front.png", front_png, "image/png"))],
            )
            assert up1.status_code == 201, up1.text
            scan1 = up1.json()["scan_id"]
            created_scans.append(scan1)
            assert up1.json()["product_context"]["name_auto_generated"] is True

            # Verify initial 6-stage progress right after upload
            p1 = client.get(f"/api/v1/inspections/{scan1}/progress", headers=headers)
            assert p1.status_code == 200
            stages1 = {s["key"]: s for s in p1.json()["stages"]}
            assert len(stages1) == 6
            assert stages1["image_capture"]["status"] == "COMPLETED"
            assert stages1["ocr_extraction"]["status"] == "PENDING"

            # Run OCR + Evaluate on single-side scan
            o1 = client.post(f"/api/v1/inspections/{scan1}/ocr", headers=headers)
            assert o1.status_code == 200
            e1 = client.post(f"/api/v1/inspections/{scan1}/evaluate", headers=headers)
            assert e1.status_code == 200
            ev1 = e1.json()

            # Assert 3-level matrix & incomplete side NEVER says "No conflict detected"
            for f in ev1["findings"]:
                assert f["verification_matrix"] is not None
                assert f["conflict_analysis"] is not None
                assert f["conflict_analysis"]["conflict_status"] != "No conflict detected in available evidence"

            # Assert confidence A-D kept distinct and D honestly unavailable
            ca = ev1["confidence_assessment"]
            assert ca["ocr_confidence"]["available"] is True
            assert ca["evidence_confidence"]["available"] is True
            assert ca["rule_assessment_confidence"]["available"] is True
            assert ca["complaint_evidence_confidence"]["available"] is False
            assert ca["complaint_evidence_confidence"]["status"] == "UNAVAILABLE"

            # 2. Multi-side scan + post-upload metadata update
            meta_multi = {
                "product_context": {"product_name": "TEST MULTI SIDE PACK", "category": "chips_snacks"},
                "assignments": [{"side": "front"}, {"side": "back"}],
                "allow_duplicate_across_scans": True,
                "is_test_record": True,
            }
            up2 = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_multi)},
                files=[
                    ("files", ("m_front.png", front_png, "image/png")),
                    ("files", ("m_back.png", back_png, "image/png")),
                ],
            )
            assert up2.status_code == 201, up2.text
            scan2 = up2.json()["scan_id"]
            created_scans.append(scan2)

            patch_res = client.patch(
                f"/api/v1/inspections/{scan2}/metadata",
                headers=headers,
                json={
                    "calibration": {"mode": "dpi", "dpi": 300},
                    "provenance": {
                        "image_source_type": "mobile_camera",
                        "image_owner": "QA Team",
                        "usage_permitted": True,
                    },
                },
            )
            assert patch_res.status_code == 200
            assert patch_res.json()["calibration"]["dpi"] == 300
            assert patch_res.json()["provenance"]["image_owner"] == "QA Team"

            assert client.post(f"/api/v1/inspections/{scan2}/ocr", headers=headers).status_code == 200
            assert client.post(f"/api/v1/inspections/{scan2}/evaluate", headers=headers).status_code == 200

            p2 = client.get(f"/api/v1/inspections/{scan2}/progress", headers=headers)
            assert p2.status_code == 200
            stages2 = {s["key"]: s for s in p2.json()["stages"]}
            assert p2.json()["overall_percent"] == 100
            assert stages2["result_synthesis"]["status"] in ("COMPLETED", "REVIEW_REQUIRED")
        finally:
            adm_hdr = {"Authorization": f"Bearer {admin_token}"}
            for sid in created_scans:
                client.delete(f"/api/v1/inspections/{sid}", headers=adm_hdr)
