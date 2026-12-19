from datetime import date, datetime, timezone
import os
import shutil

from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.core.config import settings
from app.core.datetime_utils import (
    ensure_utc,
    format_ist_date,
    format_ist_datetime,
    to_ist,
    to_ist_date,
)
from app.core.security import hash_password
from app.main import app


def test_utc_to_ist_conversion_and_midnight_boundary():
    # 2026-12-16T18:45:00Z -> 2026-12-17 00:15:00+05:30 IST (crosses midnight!)
    naive_mongo_dt = datetime(2026, 12, 16, 18, 45, 0)
    aware_utc = ensure_utc(naive_mongo_dt)
    assert aware_utc is not None
    assert aware_utc.tzinfo == timezone.utc

    ist_dt = to_ist(naive_mongo_dt)
    assert ist_dt is not None
    assert ist_dt.date() == date(2026, 12, 17)
    assert (ist_dt.hour, ist_dt.minute) == (0, 15)
    assert format_ist_date(naive_mongo_dt) == "17 Dec 2026"
    assert "12:15:00 AM IST" in format_ist_datetime(naive_mongo_dt)

    # ISO string without offset must be treated strictly as UTC, not server local time
    iso_naive = "2026-12-17T06:53:23"
    assert "12:23:23 PM IST" in format_ist_datetime(iso_naive)


def test_date_only_values_and_invalid_timestamps():
    # Pure YYYY-MM-DD legal effective date must NEVER shift day across timezones
    assert to_ist_date("2026-12-17") == date(2026, 12, 17)
    assert format_ist_date("2026-12-17") == "17 Dec 2026"
    assert format_ist_datetime("2026-12-17") == "17 Dec 2026"

    # Missing or invalid values return clean fallback without throwing
    assert ensure_utc(None) is None
    assert ensure_utc("") is None
    assert ensure_utc("not-a-timestamp") is None
    assert format_ist_datetime(None) == "N/A"
    assert format_ist_datetime("bad-ts", fallback="—") == "—"


def test_review_queue_active_statuses_history_filters_and_utc_json_serialization():
    if os.getenv("ALLOW_E2E_AUTH_TESTS", "1") != "1":
        return

    with TestClient(app) as client:
        mongo = MongoClient(settings.MONGODB_URI)
        db = mongo[settings.MONGODB_DB]
        created_scans: list[str] = []
        temp_rev_email = "temp_tz_rev@nyayavision.in"
        try:
            db.users.update_one(
                {"email": temp_rev_email},
                {
                    "$set": {
                        "email": temp_rev_email,
                        "full_name": "Temp Timezone Reviewer",
                        "password_hash": hash_password("TempTzRev@2026!"),
                        "role": "reviewer",
                        "department": "QA",
                        "is_active": True,
                        "created_at": datetime.now(timezone.utc),
                    }
                },
                upsert=True,
            )

            insp_tok = client.post(
                "/api/v1/auth/login",
                json={"email": "inspector@nyayavision.in", "password": "Inspector@2026!", "expected_role": "inspector"},
            ).json()["access_token"]
            rev_tok = client.post(
                "/api/v1/auth/login",
                json={"email": temp_rev_email, "password": "TempTzRev@2026!", "expected_role": "reviewer"},
            ).json()["access_token"]
            insp_h = {"Authorization": f"Bearer {insp_tok}"}
            rev_h = {"Authorization": f"Bearer {rev_tok}"}

            from io import BytesIO
            from PIL import Image, ImageDraw

            def _make_scan(name: str, category: str) -> str:
                img = Image.new("RGB", (600, 400), (242, 242, 242))
                ImageDraw.Draw(img).text((20, 20), name, fill=(10, 10, 10))
                buf = BytesIO()
                img.save(buf, format="PNG")
                res = client.post(
                    "/api/v1/inspections/scan",
                    headers=insp_h,
                    data={
                        "metadata_json": __import__("json").dumps({
                            "product_context": {"product_name": name, "category": category, "is_food": True},
                            "assignments": [{"side": "front"}],
                            "is_test_record": True,
                        })
                    },
                    files=[("files", ("front.png", buf.getvalue(), "image/png"))],
                )
                assert res.status_code == 201, res.text
                sid = res.json()["scan_id"]
                created_scans.append(sid)
                return sid

            s_sub = _make_scan("TZ Active Submitted", "biscuits_bakery")
            s_inrev = _make_scan("TZ Active In Review", "chips_snacks")
            s_app = _make_scan("TZ History Approved", "cereals_grains")
            s_ret = _make_scan("TZ History Returned", "chips_snacks")

            # Verify API serializes aware UTC timestamps ending with 'Z'
            detail = client.get(f"/api/v1/inspections/{s_sub}", headers=insp_h)
            assert detail.status_code == 200
            assert detail.json()["created_at"].endswith(("Z", "+00:00"))

            client.post(f"/api/v1/inspections/{s_sub}/complete", headers=insp_h, json={"reason": "Submitted test"})
            db.inspections.update_one({"scan_id": s_sub}, {"$set": {"inspection_status": "SUBMITTED"}})

            assert client.post(f"/api/v1/inspections/{s_inrev}/ocr", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_inrev}/evaluate", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_inrev}/claim", headers=rev_h).status_code == 200

            assert client.post(f"/api/v1/inspections/{s_app}/ocr", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_app}/evaluate", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_app}/claim", headers=rev_h).status_code == 200
            assert client.post(
                f"/api/v1/inspections/{s_app}/approve",
                headers=rev_h,
                json={"reason": "Verified test approval for review history"},
            ).status_code == 200

            assert client.post(f"/api/v1/inspections/{s_ret}/ocr", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_ret}/evaluate", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_ret}/claim", headers=rev_h).status_code == 200
            assert client.post(
                f"/api/v1/inspections/{s_ret}/return",
                headers=rev_h,
                json={"reason": "Returned test case for review history"},
            ).status_code == 200

            # Review Queue ACTIVE returns only active statuses, honoring Assigned to Me vs All Accessible
            active_assigned = client.get(
                "/api/v1/inspections/manage?include_test=true&reviewer_scope=assigned&inspection_status=ACTIVE&page_size=50",
                headers=rev_h,
            ).json()["items"]
            assigned_ids = {i["scan_id"] for i in active_assigned}
            assert s_inrev in assigned_ids
            assert s_sub not in assigned_ids
            assert s_app not in assigned_ids and s_ret not in assigned_ids

            active_all = client.get(
                "/api/v1/inspections/manage?include_test=true&reviewer_scope=all&inspection_status=ACTIVE&page_size=50",
                headers=rev_h,
            ).json()["items"]
            all_ids = {i["scan_id"] for i in active_all}
            assert {s_sub, s_inrev}.issubset(all_ids)
            assert s_app not in all_ids and s_ret not in all_ids

            # Review History returns both decisions, and filters by decision & category cleanly without 500s
            hist_all = client.get(
                "/api/v1/inspections/manage?include_test=true&reviewer_scope=history&page_size=50",
                headers=rev_h,
            )
            assert hist_all.status_code == 200
            hist_ids = {i["scan_id"] for i in hist_all.json()["items"]}
            assert {s_app, s_ret}.issubset(hist_ids)
            assert all(it["created_at"].endswith(("Z", "+00:00")) for it in hist_all.json()["items"])

            hist_ret = client.get(
                "/api/v1/inspections/manage?include_test=true&reviewer_scope=history&inspection_status=RETURNED&category=chips_snacks&page_size=50",
                headers=rev_h,
            ).json()["items"]
            assert any(i["scan_id"] == s_ret for i in hist_ret)
            assert all(i["scan_id"] != s_app for i in hist_ret)
        finally:
            for sid in created_scans:
                db.inspections.delete_one({"scan_id": sid})
                db.audit_logs.delete_many({"resource_id": sid})
                sdir = settings.STORAGE_ROOT / "inspections" / sid
                if sdir.exists():
                    shutil.rmtree(sdir, ignore_errors=True)
            db.users.delete_many({"email": temp_rev_email})
            mongo.close()
