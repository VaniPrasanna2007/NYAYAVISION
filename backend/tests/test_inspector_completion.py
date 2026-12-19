import asyncio
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import shutil
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fastapi.testclient import TestClient
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import MongoClient

from app.core.config import settings
from app.core.security import hash_password
from app.main import app
from app.schemas.auth import UserPublic, UserRole
from app.services import analytics_service, preprocessing_service


def _font(size: int = 30):
    for p in [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def _render_label(lines: list[str], size=(1200, 900)) -> bytes:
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
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_inspector_dashboard_scoping_and_applicability():
    async def _run():
        client = AsyncIOMotorClient(settings.MONGODB_URI)
        temp_db_name = f"nyaya_vision_test_insp_dash_{int(time.time() * 1000)}"
        tdb = client[temp_db_name]
        try:
            now = datetime.now(timezone.utc)
            alice = UserPublic(
                id="USR-ALICE",
                email="alice.insp@nyayavision.in",
                full_name="Alice Inspector",
                role=UserRole.INSPECTOR,
                is_active=True,
                created_at=now,
            )
            await tdb.inspections.insert_many([
                {
                    "scan_id": "NYV-ALICE-OPEN",
                    "inspection_id": "INSP-ALICE-1",
                    "product_id": "PRD-ALICE-1",
                    "status": "EVIDENCE_EVALUATED",
                    "inspection_status": "OPEN",
                    "rule_set_snapshot_id": "RS-TEST",
                    "product_context": {
                        "product_name": "Domestic Biscuit",
                        "category": "retail_food",
                        "is_imported": False,
                        "is_food": True,
                        "is_small_pack": False,
                    },
                    "images": [{"side": "front"}],
                    "overall_image_quality_score": 88.0,
                    "overall_readability_status": "GOOD",
                    "is_test_record": False,
                    "created_by": "alice.insp@nyayavision.in",
                    "created_at": now,
                    "extracted_declarations": {
                        "net_quantity": {"status": "NOT_FOUND", "label": "Net Quantity"},
                        "importer_details": {"status": "NOT_FOUND", "label": "Importer Details"},
                    },
                    "evidence_findings": [
                        {
                            "rule_id": "RULE-NET-QTY",
                            "required_declaration": "net_quantity",
                            "visual_indicator": "NOT_DETECTED",
                        },
                        {
                            "rule_id": "RULE-IMP",
                            "required_declaration": "importer_details",
                            "visual_indicator": "NOT_DETECTED",
                        },
                    ],
                },
                {
                    "scan_id": "NYV-ALICE-SUB",
                    "inspection_id": "INSP-ALICE-2",
                    "product_id": "PRD-ALICE-2",
                    "status": "EVIDENCE_EVALUATED",
                    "inspection_status": "IN_REVIEW",
                    "rule_set_snapshot_id": "RS-TEST",
                    "product_context": {"product_name": "Submitted Tea", "category": "retail_food"},
                    "images": [{"side": "front"}],
                    "overall_image_quality_score": 90.0,
                    "overall_readability_status": "GOOD",
                    "is_test_record": False,
                    "created_by": "alice.insp@nyayavision.in",
                    "created_at": now,
                    "evidence_findings": [{"visual_indicator": "PASS"}],
                },
                {
                    "scan_id": "NYV-BOB-1",
                    "inspection_id": "INSP-BOB-1",
                    "product_id": "PRD-BOB-1",
                    "status": "EVIDENCE_EVALUATED",
                    "inspection_status": "RETURNED",
                    "rule_set_snapshot_id": "RS-TEST",
                    "product_context": {"product_name": "Bob Product", "category": "retail_non_food"},
                    "images": [{"side": "front"}],
                    "overall_image_quality_score": 90.0,
                    "overall_readability_status": "GOOD",
                    "is_test_record": False,
                    "created_by": "bob.insp@nyayavision.in",
                    "created_at": now,
                    "evidence_findings": [{"visual_indicator": "POTENTIAL_ISSUE"}],
                },
            ])

            overview = await analytics_service.get_dashboard_overview(tdb, actor_user=alice)
            assert overview.kpis.total_inspections == 2
            assert overview.kpis.draft_inspections == 1
            assert overview.kpis.submitted_inspections == 1
            assert overview.kpis.returned_inspections == 0  # Bob's record excluded
            # importer_details excluded for non-imported product; net_quantity retained
            keys = [item.field_key for item in overview.missing_declaration_items]
            assert "net_quantity" in keys
            assert "importer_details" not in keys
        finally:
            await client.drop_database(temp_db_name)
            client.close()

    asyncio.run(_run())


def test_cross_inspector_isolation_and_optional_fields_report():
    created_scans = []
    created_product_id = None
    temp_insp_email = f"temp.insp.{int(time.time() * 1000)}@nyayavision.in"
    temp_insp_pass = "TempInsp#2026!"

    # Insert temporary second inspector in DB for isolation check and clean up in finally
    sync_client = MongoClient(settings.MONGODB_URI)
    sync_db = sync_client[settings.MONGODB_DB]
    sync_db.users.insert_one({
        "email": temp_insp_email,
        "full_name": "Temp Other Inspector",
        "role": "inspector",
        "department": "Field Inspection",
        "password_hash": hash_password(temp_insp_pass),
        "is_active": True,
        "created_at": datetime.now(timezone.utc),
    })

    try:
        with TestClient(app) as client:
            alice_token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
            bob_token = _login(client, temp_insp_email, temp_insp_pass)
            alice_headers = {"Authorization": f"Bearer {alice_token}"}
            bob_headers = {"Authorization": f"Bearer {bob_token}"}

            img_bytes = _render_label([
                "Product Name: Masala Oats Pack",
                "Net Quantity: 400 g",
                "MRP Rs. 99.00 (Incl. of all taxes)",
                "Mfd by: GrainCo India Pvt Ltd, Pune 411001",
            ])
            meta = {
                "product_context": {
                    "product_name": "Inspector Completion Oats",
                    "brand": "GrainCo",
                    "category": "cereals_grains",
                    "manufacturer_or_packer": "GrainCo India Pvt Ltd",
                    "batch_lot_number": "LOT-2026-88",
                    "country_of_origin": "India",
                    "package_type": "Pouch",
                },
                "assignments": [{"side": "front"}],
                "allow_duplicate_across_scans": True,
            }
            up = client.post(
                "/api/v1/inspections/scan",
                headers=alice_headers,
                data={"metadata_json": json.dumps(meta)},
                files=[("files", ("oats_front.png", img_bytes, "image/png"))],
            )
            assert up.status_code == 201, up.text
            scan_data = up.json()
            scan_id = scan_data["scan_id"]
            created_scans.append(scan_id)
            created_product_id = scan_data["product_id"]

            assert scan_data["product_context"]["batch_lot_number"] == "LOT-2026-88"
            assert scan_data["product_context"]["package_type"] == "Pouch"

            # Verify cross-inspector isolation (403 on direct access, absent in Bob's list)
            assert client.get(f"/api/v1/inspections/{scan_id}", headers=bob_headers).status_code == 403
            assert client.post(f"/api/v1/inspections/{scan_id}/ocr", headers=bob_headers).status_code == 403
            assert client.get(f"/api/v1/inspections/{scan_id}/evidence", headers=bob_headers).status_code == 403
            assert client.post(
                f"/api/v1/reports/{scan_id}/generate",
                headers=bob_headers,
                json={"reason": "Unauthorized attempt"},
            ).status_code == 403

            bob_list = client.get("/api/v1/inspections/manage", headers=bob_headers)
            assert bob_list.status_code == 200
            assert all(it["scan_id"] != scan_id for it in bob_list.json()["items"])

            # Verify DRAFT filter includes OPEN scan for Alice
            draft_list = client.get("/api/v1/inspections/manage?inspection_status=DRAFT", headers=alice_headers)
            assert draft_list.status_code == 200
            assert any(it["scan_id"] == scan_id for it in draft_list.json()["items"])

            # Complete/Submit inspection -> visible under SUBMITTED filter
            comp = client.post(
                f"/api/v1/inspections/{scan_id}/complete",
                headers=alice_headers,
                json={"reason": "Ready for reviewer audit"},
            )
            assert comp.status_code == 200
            sub_list = client.get("/api/v1/inspections/manage?inspection_status=SUBMITTED", headers=alice_headers)
            assert sub_list.status_code == 200
            assert any(it["scan_id"] == scan_id for it in sub_list.json()["items"])

            # Generate Inspection-Support PDF & DOCX report
            ocr_res = client.post(f"/api/v1/inspections/{scan_id}/ocr", headers=alice_headers)
            assert ocr_res.status_code == 200
            ev_res = client.get(f"/api/v1/inspections/{scan_id}/evidence", headers=alice_headers)
            assert ev_res.status_code == 200
            rep_res = client.post(
                f"/api/v1/reports/{scan_id}/generate",
                headers=alice_headers,
                json={"reason": "Generate inspection support PDF and DOCX"},
            )
            assert rep_res.status_code == 200, rep_res.text
            rep_id = rep_res.json()["report_id"]
            assert client.get(
                f"/api/v1/reports/{scan_id}/{rep_id}/download?format=pdf",
                headers=alice_headers,
            ).status_code == 200
            assert client.get(
                f"/api/v1/reports/{scan_id}/{rep_id}/download?format=docx",
                headers=alice_headers,
            ).status_code == 200
    finally:
        sync_db.users.delete_one({"email": temp_insp_email})
        for sid in created_scans:
            sync_db.inspections.delete_one({"scan_id": sid})
            sync_db.audit_logs.delete_many({"scan_id": sid})
            scan_dir = settings.STORAGE_ROOT / "inspections" / sid
            if scan_dir.exists():
                shutil.rmtree(scan_dir, ignore_errors=True)
        if created_product_id:
            sync_db.products.delete_one({"product_id": created_product_id})
        sync_db.audit_logs.delete_many({"actor_email": temp_insp_email})
        sync_client.close()


def test_opencv_edge_cutoff_warning():
    # Create an image with realistic interior text/lines (interior_g > 8.0) and dense sharp bars along all 4 boundaries
    img = Image.new("RGB", (800, 600), (245, 245, 245))
    draw = ImageDraw.Draw(img)
    f = _font(28)
    for y in range(100, 500, 65):
        draw.text((120, y), "NET QUANTITY 50g MRP Rs 20", fill=(40, 40, 40), font=f)
    arr = np.array(img)
    for x in range(0, 800, 6):
        arr[:20, x : x + 3] = 10
        arr[-20:, x : x + 3] = 10
    for y in range(0, 600, 6):
        arr[y : y + 3, :20] = 10
        arr[y : y + 3, -20:] = 10
    metrics = preprocessing_service._assess_quality(
        original_bgr=arr,
        orig_w=800,
        orig_h=600,
        proc_w=800,
        proc_h=600,
        skew_deg=0.0,
        perspective_corrected=False,
        auto_cropped=False,
        user_cropped=False,
        resized=False,
    )
    assert any("frame boundaries" in w for w in metrics.warnings), metrics.warnings
