import asyncio
from datetime import date, datetime, timezone
import io
import json
from pathlib import Path
import time
from PIL import Image, ImageDraw, ImageFont
from fastapi.testclient import TestClient
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import MongoClient

from app.core.config import settings
from app.main import app
from app.services import analytics_service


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
    assert res.status_code == 200
    return res.json()["access_token"]


def test_dashboard_inspection_management_and_product_repository():
    created_scans = []
    created_product_id = None
    with TestClient(app) as client:
        insp_token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        rev_token = _login(client, "reviewer@nyayavision.in", "Reviewer@2026!")
        admin_token = _login(client, "admin@nyayavision.in", "Admin@2026!")

        insp_headers = {"Authorization": f"Bearer {insp_token}"}
        rev_headers = {"Authorization": f"Bearer {rev_token}"}
        admin_headers = {"Authorization": f"Bearer {admin_token}"}

        try:
            # 1. Baseline analytics before creating new scan
            base_dash = client.get("/api/v1/analytics/overview", headers=insp_headers)
            assert base_dash.status_code == 200
            base_kpis = base_dash.json()["kpis"]

            # 2. Upload scan -> automatically creates/links Product & assigns INSP-... ID
            img_bytes = _render_label([
                "Product Name: Herbal Bath Soap",
                "Net Quantity: 125 g",
                "MRP: Rs. 45.00",  # missing inclusive of all taxes -> POTENTIAL_ISSUE
                "Manufactured by: Nyaya Herbals Ltd, Jaipur 302001",
            ])
            meta = {
                "product_context": {
                    "product_name": "Nyaya Dash Test Biscuits",
                    "brand": "NyayaBakes",
                    "category": "biscuits_bakery",
                },
                "assignments": [{"side": "front"}],
                "allow_duplicate_across_scans": True,
            }
            up = client.post(
                "/api/v1/inspections/scan",
                headers=insp_headers,
                data={"metadata_json": json.dumps(meta)},
                files=[("files", ("soap_front.png", img_bytes, "image/png"))],
            )
            assert up.status_code == 201, up.text
            scan_data = up.json()
            scan_id = scan_data["scan_id"]
            created_scans.append(scan_id)
            created_product_id = scan_data["product_id"]
            assert scan_data["inspection_id"].startswith("INSP-")
            assert created_product_id.startswith("PRD-")
            assert scan_data["inspection_status"] == "OPEN"
            assert scan_data["inspector"]["email"] == "inspector@nyayavision.in"

            # 3. Run OCR + Evaluate Evidence -> syncs Product Repository & live Dashboard
            assert client.post(f"/api/v1/inspections/{scan_id}/ocr", headers=insp_headers).status_code == 200
            assert client.post(f"/api/v1/inspections/{scan_id}/evaluate", headers=insp_headers).status_code == 200

            # Verify Product Repository reflects scan_history, attached_images & extracted manufacturer
            prod_res = client.get(f"/api/v1/products/{created_product_id}", headers=insp_headers)
            assert prod_res.status_code == 200
            prod = prod_res.json()
            assert prod["scan_count"] >= 1
            assert len(prod["attached_images"]) >= 1
            assert prod["manufacturer"] is not None

            # 4. Inspection notes + Complete + Reopen (RBAC enforced!)
            note_res = client.post(
                f"/api/v1/inspections/{scan_id}/notes",
                headers=insp_headers,
                json={"text": "Verified batch label physically on shelf."},
            )
            assert note_res.status_code == 200
            assert len(note_res.json()["inspection_notes"]) == 1

            comp_res = client.post(
                f"/api/v1/inspections/{scan_id}/complete",
                headers=insp_headers,
                json={"reason": "Initial field review concluded."},
            )
            assert comp_res.status_code == 200
            assert comp_res.json()["inspection_status"] == "COMPLETED"

            # Inspector cannot reopen (403)
            reopen_forb = client.post(
                f"/api/v1/inspections/{scan_id}/reopen",
                headers=insp_headers,
                json={"reason": "Unauthorized reopen"},
            )
            assert reopen_forb.status_code == 403

            # Reviewer CAN reopen
            reopen_ok = client.post(
                f"/api/v1/inspections/{scan_id}/reopen",
                headers=rev_headers,
                json={"reason": "Reopened for missing MRP tax clause enforcement."},
            )
            assert reopen_ok.status_code == 200
            assert reopen_ok.json()["inspection_status"] == "REOPENED"
            assert reopen_ok.json()["reopen_count"] == 1

            # 5. Paginated search, sorting & multi-filter on /inspections/manage
            today_str = date.today().isoformat()
            mgmt = client.get(
                f"/api/v1/inspections/manage?search={scan_id}&category=biscuits_bakery"
                f"&inspection_status=REOPENED&issue_type=POTENTIAL_ISSUE&date_from={today_str}&sort_by=product_name&sort_dir=asc&page=1&page_size=5",
                headers=insp_headers,
            )
            assert mgmt.status_code == 200
            mdata = mgmt.json()
            assert mdata["total"] == 1
            assert mdata["items"][0]["scan_id"] == scan_id
            assert mdata["items"][0]["reviewer_email"] is None or isinstance(mdata["items"][0]["reviewer_email"], str)

            # Audit trail includes all actions
            audit = client.get(f"/api/v1/inspections/{scan_id}/audit-trail", headers=insp_headers)
            assert audit.status_code == 200
            act_types = {a["action_type"] for a in audit.json()["review_history"]}
            assert {"INSPECTION_CREATED", "OCR_EXTRACTION_RUN", "EVIDENCE_EVALUATED", "INSPECTION_NOTE_ADDED", "INSPECTION_COMPLETED", "INSPECTION_REOPENED"}.issubset(act_types)

            # 5b. Reviewer returns -> Inspector CAN reopen RETURNED inspection; Viewer cannot create products (403)
            ret_res = client.post(
                f"/api/v1/inspections/{scan_id}/return",
                headers=rev_headers,
                json={"reason": "Please re-verify consumer care label visibility."},
            )
            assert ret_res.status_code == 200
            assert ret_res.json()["inspection_status"] == "RETURNED"

            insp_reopen_ret = client.post(
                f"/api/v1/inspections/{scan_id}/reopen",
                headers=insp_headers,
                json={"reason": "Inspector addressing reviewer return feedback."},
            )
            assert insp_reopen_ret.status_code == 200
            assert insp_reopen_ret.json()["inspection_status"] == "REOPENED"
            assert insp_reopen_ret.json()["reopen_count"] == 2

            view_token = _login(client, "viewer@nyayavision.in", "Viewer@2026!")
            view_prod = client.post(
                "/api/v1/products",
                headers={"Authorization": f"Bearer {view_token}"},
                json={"product_name": "Unauthorized Product", "category": "edible_oils", "is_test_record": True},
            )
            assert view_prod.status_code == 403

            # 6. Live Dashboard Analytics incremented from real MongoDB data
            after_dash = client.get("/api/v1/analytics/overview", headers=insp_headers)
            assert after_dash.status_code == 200
            adata = after_dash.json()
            assert adata["kpis"]["total_inspections"] == base_kpis["total_inspections"] + 1
            assert adata["kpis"]["potential_issues"] > base_kpis["potential_issues"]
            assert "not_detected_checks" in adata["kpis"]
            assert "not_applicable_checks" in adata["kpis"]
            assert any(c["category"] == "biscuits_bakery" for c in adata["product_category_distribution"])
            assert len(adata["compliance_trends"]) >= 1
            assert len(adata["recent_inspections"]) >= 1
        finally:
            for sid in created_scans:
                client.delete(f"/api/v1/inspections/{sid}", headers=admin_headers)
            if created_product_id:
                MongoClient(settings.MONGODB_URI)[settings.MONGODB_DB]["products"].delete_one(
                    {"product_id": created_product_id}
                )


def test_dashboard_five_status_aggregation_and_test_exclusion():
    """Verify all 5 compliance statuses aggregate separately and TEST records are strictly excluded."""
    temp_db_name = f"nyaya_vision_dash_test_{int(time.time())}"

    async def _run():
        client = AsyncIOMotorClient(settings.MONGODB_URI)
        try:
            tdb = client[temp_db_name]
            now = datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)
            await tdb.products.insert_many([
                {"product_id": "PRD-REAL-1", "product_name": "Real Product", "category": "retail_food", "is_test_record": False},
                {"product_id": "PRD-TEST-1", "product_name": "Test Product", "category": "electronics", "is_test_record": True},
            ])
            await tdb.inspections.insert_many([
                {
                    "scan_id": "NYV-REAL-1",
                    "inspection_id": "INSP-REAL-1",
                    "product_id": "PRD-REAL-1",
                    "status": "EVIDENCE_EVALUATED",
                    "inspection_status": "IN_REVIEW",
                    "rule_set_snapshot_id": "RS-TEST",
                    "product_context": {"product_name": "Real Product", "category": "retail_food"},
                    "images": [{"side": "front"}],
                    "overall_image_quality_score": 88.0,
                    "overall_readability_status": "GOOD",
                    "is_test_record": False,
                    "created_by": "inspector@nyayavision.in",
                    "created_at": now,
                    "evidence_findings": [
                        {"visual_indicator": "PASS"},
                        {"visual_indicator": "PASS"},
                        {"visual_indicator": "POTENTIAL_ISSUE"},
                        {"visual_indicator": "REVIEW_REQUIRED"},
                        {"visual_indicator": "REVIEW_REQUIRED"},
                        {"visual_indicator": "NOT_DETECTED"},
                        {"visual_indicator": "NOT_DETECTED"},
                        {"visual_indicator": "NOT_DETECTED"},
                        {"visual_indicator": "NOT_APPLICABLE"},
                    ],
                },
                {
                    "scan_id": "NYV-TEST-ONLY",
                    "inspection_id": "INSP-TEST-ONLY",
                    "product_id": "PRD-TEST-1",
                    "status": "EVIDENCE_EVALUATED",
                    "inspection_status": "OPEN",
                    "rule_set_snapshot_id": "RS-TEST",
                    "product_context": {"product_name": "Test Product", "category": "electronics"},
                    "images": [{"side": "front"}],
                    "overall_image_quality_score": 95.0,
                    "overall_readability_status": "GOOD",
                    "is_test_record": True,
                    "created_by": "inspector@nyayavision.in",
                    "created_at": now,
                    "evidence_findings": [
                        {"visual_indicator": "PASS"},
                        {"visual_indicator": "POTENTIAL_ISSUE"},
                        {"visual_indicator": "REVIEW_REQUIRED"},
                        {"visual_indicator": "NOT_DETECTED"},
                        {"visual_indicator": "NOT_APPLICABLE"},
                    ],
                },
            ])

            overview = await analytics_service.get_dashboard_overview(tdb)
            kpis = overview.kpis
            assert kpis.total_products_scanned == 1
            assert kpis.total_inspections == 1
            assert kpis.passed_checks == 2
            assert kpis.potential_issues == 1
            assert kpis.review_required == 2  # MUST NOT include NOT_DETECTED (3)
            assert kpis.not_detected_checks == 3
            assert kpis.not_applicable_checks == 1
            assert len(overview.recent_inspections) == 1
            assert overview.recent_inspections[0].scan_id == "NYV-REAL-1"
            assert [c.category for c in overview.product_category_distribution] == ["retail_food"]

            assert len(overview.compliance_trends) == 1
            pt = overview.compliance_trends[0]
            assert pt.passed_checks == 2
            assert pt.potential_issues == 1
            assert pt.review_required == 2
            assert pt.not_detected_checks == 3
            assert pt.not_applicable_checks == 1

            # Verify evidence_availability, manual_review_queue, and date range filtering
            assert overview.evidence_availability.scans_with_images == 1
            assert len(overview.manual_review_queue) == 1
            assert overview.manual_review_queue[0].scan_id == "NYV-REAL-1"

            empty_range = await analytics_service.get_dashboard_overview(tdb, date_from="2020-01-01", date_to="2020-01-02")
            assert empty_range.kpis.total_inspections == 0
            assert empty_range.kpis.total_products_scanned == 0
        finally:
            await client.drop_database(temp_db_name)
            client.close()

    asyncio.run(_run())


def test_weekly_inspection_activity_accuracy_and_api():
    """Verify weekly created/submitted/completed event bucketing, dedup, reviewer exclusion, and API."""
    from datetime import date

    anchor = date(2026, 12, 16)  # Wednesday; W1=Nov23..29, W2=Nov30..Dec06, W3=Dec07..13, W4=Dec14..16
    docs = [
        # Created W2, Submitted twice in W2 & W3 (only earliest W2 counts!), Completed W3, Reviewer Approved W4 (must NOT add to created/submitted/completed!)
        {
            "scan_id": "NYV-W-1",
            "inspection_status": "APPROVED",
            "is_test_record": False,
            "created_at": datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
            "review_history": [
                {"action_type": "INSPECTION_CREATED", "actor_role": "inspector", "timestamp": datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)},
                {"action_type": "EVIDENCE_EVALUATED", "actor_role": "inspector", "timestamp": datetime(2026, 12, 3, 11, 0, tzinfo=timezone.utc)},
                {"action_type": "EVIDENCE_EVALUATED", "actor_role": "inspector", "timestamp": datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)},
                {"action_type": "INSPECTION_COMPLETED", "actor_role": "inspector", "timestamp": datetime(2026, 12, 10, 14, 0, tzinfo=timezone.utc)},
                {"action_type": "INSPECTION_APPROVED", "actor_role": "reviewer", "timestamp": datetime(2026, 12, 15, 16, 0, tzinfo=timezone.utc)},
            ],
        },
        # Created W4, Reviewer evaluated only (edge guard), still OPEN (submitted=0, completed=0)
        {
            "scan_id": "NYV-W-2",
            "inspection_status": "OPEN",
            "is_test_record": False,
            "created_at": datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc),
            "review_history": [
                {"action_type": "EVIDENCE_EVALUATED", "actor_role": "reviewer", "timestamp": datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)},
                {"action_type": "INSPECTION_APPROVED", "actor_role": "reviewer", "timestamp": datetime(2026, 12, 15, 11, 0, tzinfo=timezone.utc)},
            ],
        },
        # Created W4, Submitted W4
        {
            "scan_id": "NYV-W-3",
            "inspection_status": "IN_REVIEW",
            "is_test_record": False,
            "created_at": datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc),
            "review_history": [
                {"action_type": "EVIDENCE_EVALUATED", "actor_role": "inspector", "timestamp": datetime(2026, 12, 16, 6, 15, tzinfo=timezone.utc)},
            ],
        },
        # TEST record MUST be excluded completely
        {
            "scan_id": "NYV-W-TEST",
            "inspection_status": "COMPLETED",
            "is_test_record": True,
            "created_at": datetime(2026, 12, 16, 8, 0, tzinfo=timezone.utc),
            "review_history": [
                {"action_type": "INSPECTION_COMPLETED", "actor_role": "inspector", "timestamp": datetime(2026, 12, 16, 8, 5, tzinfo=timezone.utc)},
            ],
        },
    ]

    res4 = analytics_service.compute_weekly_inspection_activity(docs, weeks=4, today_date=anchor)
    assert res4.window_weeks == 4
    assert len(res4.weeks) == 4
    w1, w2, w3, w4 = res4.weeks
    assert (w1.created, w1.submitted, w1.completed) == (0, 0, 0)
    assert (w2.created, w2.submitted, w2.completed) == (1, 1, 0)
    assert (w3.created, w3.submitted, w3.completed) == (0, 0, 1)
    assert (w4.created, w4.submitted, w4.completed) == (2, 1, 0)
    assert res4.totals.created == 3
    assert res4.totals.submitted == 2
    assert res4.totals.completed == 1
    assert res4.earliest_recorded_date == "2026-12-02"
    assert res4.has_sufficient_history is False
    assert res4.supports_eight_weeks is False
    assert res4.history_notice is not None

    with TestClient(app) as client:
        insp_token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        headers = {"Authorization": f"Bearer {insp_token}"}
        w_resp = client.get("/api/v1/analytics/weekly-activity?weeks=4", headers=headers)
        assert w_resp.status_code == 200, w_resp.text
        w_json = w_resp.json()
        assert w_json["window_weeks"] == 4
        assert len(w_json["weeks"]) == 4
        assert w_json["totals"]["created"] == sum(w["created"] for w in w_json["weeks"])
        assert w_json["totals"]["submitted"] == sum(w["submitted"] for w in w_json["weeks"])
        assert w_json["totals"]["completed"] == sum(w["completed"] for w in w_json["weeks"])

        ov_resp = client.get("/api/v1/analytics/overview", headers=headers)
        assert ov_resp.status_code == 200
        assert ov_resp.json()["weekly_activity"]["totals"] == w_json["totals"]
