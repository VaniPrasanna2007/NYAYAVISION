import io
import json
import shutil
import time
import uuid

from PIL import Image
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.core.config import settings
from app.core.security import hash_password
from app.main import app


def _tiny_png(rgb=(245, 246, 248)) -> bytes:
    # Use a readable control for reviewer workflow tests. Blank images must stop before OCR.
    from PIL import ImageDraw, ImageFont
    img = Image.new("RGB", (480, 360), rgb)
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=22)
    for idx, line in enumerate(("Review QA", "Net quantity 100 g", "MRP Rs 25.00",
                                "Packed on 10/2025", "Lot A123", "Reviewer workflow control")):
        draw.text((25, 25+idx*48), line, font=font, fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_reviewer_rbacs_assignment_isolation_return_resubmit_and_batch_independence():
    created_scans = []
    created_batches = []
    temp_rev2_email = f"temp_rev2_{uuid.uuid4().hex[:6]}@nyayavision.in"
    mongo = MongoClient(settings.MONGODB_URI)
    db = mongo[settings.MONGODB_DB]

    try:
        with TestClient(app) as client:
            admin_tok = _login(client, "admin@nyayavision.in", "Admin@2026!")
            insp_tok = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
            rev1_tok = _login(client, "reviewer@nyayavision.in", "Reviewer@2026!")

            admin_h = {"Authorization": f"Bearer {admin_tok}"}
            insp_h = {"Authorization": f"Bearer {insp_tok}"}
            rev1_h = {"Authorization": f"Bearer {rev1_tok}"}

            # Provision isolated second Reviewer account to verify assignment isolation
            now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
            db.users.insert_one({
                "email": temp_rev2_email,
                "full_name": "Second Reviewer",
                "password_hash": hash_password("RevTwoPass@2026"),
                "role": "reviewer",
                "department": "Review Unit B",
                "is_active": True,
                "created_at": now,
                "last_login_at": None,
            })
            rev2_tok = _login(client, temp_rev2_email, "RevTwoPass@2026")
            rev2_h = {"Authorization": f"Bearer {rev2_tok}"}

            # 1. Reviewer CANNOT create official inspections, live scans, batches, or overwrite OCR
            meta_official = {
                "product_context": {"product_name": "Unauthorized Reviewer Official", "category": "biscuits_bakery"},
                "is_test_record": False,
                "allow_duplicate_across_scans": True,
                "assignments": [{"side": "front"}],
            }
            assert client.post(
                "/api/v1/inspections/scan",
                headers=rev1_h,
                data={"metadata_json": json.dumps(meta_official)},
                files=[("files", ("f.png", _tiny_png(), "image/png"))],
            ).status_code == 403

            assert client.post(
                "/api/v1/inspections/live-scan/init",
                headers=rev1_h,
                data={"metadata_json": json.dumps({**meta_official, "is_test_record": True})},
                files=[("files", ("f.png", _tiny_png(), "image/png"))],
            ).status_code == 403

            assert client.post(
                "/api/v1/inspections/batches",
                headers=rev1_h,
                json={"batch_name": "Forbidden Rev Batch", "is_sample_batch": True, "planned_count": 1},
            ).status_code == 403

            # 2. Inspector creates a 2-product batch (isolated TEST records)
            batch_res = client.post(
                "/api/v1/inspections/batches",
                headers=insp_h,
                json={"batch_name": "Reviewer Independent Batch", "is_sample_batch": True, "planned_count": 2},
            )
            assert batch_res.status_code == 201, batch_res.text
            batch_id = batch_res.json()["batch_id"]
            created_batches.append(batch_id)

            batch_scans = []
            for pos in (1, 2):
                m = {
                    "product_context": {"product_name": f"Batch Rev Item {pos}", "category": "chips_snacks"},
                    "is_test_record": True,
                    "allow_duplicate_across_scans": True,
                    "submission_mode": "batch",
                    "batch_id": batch_id,
                    "batch_position": pos,
                    "batch_name": "Reviewer Independent Batch",
                    "is_sample_batch": True,
                    "assignments": [{"side": "front"}],
                }
                sr = client.post(
                    "/api/v1/inspections/scan",
                    headers=insp_h,
                    data={"metadata_json": json.dumps(m)},
                    files=[("files", (f"b{pos}.png", _tiny_png((240 + pos, 240, 245)), "image/png"))],
                )
                assert sr.status_code == 201, sr.text
                sid = sr.json()["scan_id"]
                created_scans.append(sid)
                batch_scans.append(sid)
                assert client.post(f"/api/v1/inspections/{sid}/ocr", headers=insp_h).status_code == 200
                assert client.post(f"/api/v1/inspections/{sid}/evaluate", headers=insp_h).status_code == 200

            s1, s2 = batch_scans

            # Unauthenticated access rejected cleanly (401)
            assert client.get("/api/v1/analytics/reviewer-overview").status_code == 401
            assert client.get("/api/v1/inspections/manage").status_code == 401
            assert client.get(f"/api/v1/inspections/{s1}").status_code == 401

            # Reviewer cannot trigger OCR re-scan, overwrite declarations, alter metadata, submit completion, or attach photos
            assert client.post(f"/api/v1/inspections/{s1}/ocr", headers=rev1_h).status_code == 403
            assert client.patch(
                f"/api/v1/inspections/{s1}/declarations/correct",
                headers=rev1_h,
                json={"corrections": [{"field_key": "product_name", "corrected_value": "Tampered", "reason": "No"}]},
            ).status_code == 403
            assert client.patch(
                f"/api/v1/inspections/{s1}/metadata",
                headers=rev1_h,
                json={"product_context": {"product_name": "Tampered"}},
            ).status_code == 403
            assert client.post(
                f"/api/v1/inspections/{s1}/complete",
                headers=rev1_h,
                json={"reason": "Unauthorized completion attempt"},
            ).status_code == 403
            assert client.post(
                f"/api/v1/reports/{s1}/attachments",
                headers=rev1_h,
                data={"caption": "Unauthorized attachment"},
                files={"file": ("sup.png", _tiny_png(), "image/png")},
            ).status_code == 403

            # 3. Claim / assignment isolation between Reviewer 1 and Reviewer 2
            claim_res = client.post(f"/api/v1/inspections/{s1}/claim", headers=rev1_h)
            assert claim_res.status_code == 200, claim_res.text
            assert claim_res.json()["assigned_reviewer_email"] == "reviewer@nyayavision.in"

            # Reviewer 2 gets 403 on Reviewer 1's assigned inspection
            assert client.get(f"/api/v1/inspections/{s1}", headers=rev2_h).status_code == 403
            assert client.get(f"/api/v1/inspections/{s1}/evidence", headers=rev2_h).status_code == 403
            assert client.post(f"/api/v1/inspections/{s1}/claim", headers=rev2_h).status_code == 403
            assert client.post(f"/api/v1/inspections/{s1}/approve", headers=rev2_h, json={"reason": "Hijack"}).status_code == 403

            rev2_list = client.get(f"/api/v1/inspections/manage?include_test=true&search={s1}", headers=rev2_h).json()["items"]
            assert all(it["scan_id"] != s1 for it in rev2_list)

            # 4. Return validation & Returned -> Reopen -> Resubmit -> Approve workflow
            bad_ret = client.post(f"/api/v1/inspections/{s1}/return", headers=rev1_h, json={"reason": "No"})
            assert bad_ret.status_code == 422  # Reason must be meaningful (>= 5 chars)

            ret_res = client.post(
                f"/api/v1/inspections/{s1}/return",
                headers=rev1_h,
                json={"reason": "MRP declaration blurred; please recapture back label."},
            )
            assert ret_res.status_code == 200
            assert ret_res.json()["inspection_status"] == "RETURNED"

            # Returned inspection disappears from default Pending & Active Queue, stays searchable under Returned/History
            q_after_ret = client.get(
                f"/api/v1/inspections/manage?include_test=true&reviewer_scope=queue&search={s1}",
                headers=rev1_h,
            ).json()["items"]
            assert all(it["scan_id"] != s1 for it in q_after_ret)

            ret_list = client.get(
                f"/api/v1/inspections/manage?include_test=true&reviewer_scope=all&inspection_status=RETURNED&search={s1}",
                headers=rev1_h,
            ).json()["items"]
            assert any(it["scan_id"] == s1 for it in ret_list)

            # Cannot directly approve a RETURNED inspection without Inspector resubmission
            bypass_app = client.post(
                f"/api/v1/inspections/{s1}/approve",
                headers=rev1_h,
                json={"reason": "Bypass attempt"},
            )
            assert bypass_app.status_code == 400

            # Inspector receives RETURNED inspection, reopens & resubmits
            assert client.post(
                f"/api/v1/inspections/{s1}/reopen",
                headers=insp_h,
                json={"reason": "Recaptured label details"},
            ).status_code == 200
            assert client.post(
                f"/api/v1/inspections/{s1}/complete",
                headers=insp_h,
                json={"reason": "Resubmitted after fixing declaration"},
            ).status_code == 200

            # Reviewer 1 now approves s1 cleanly
            app_res = client.post(
                f"/api/v1/inspections/{s1}/approve",
                headers=rev1_h,
                json={"reason": "Verified corrected evidence and declarations."},
            )
            assert app_res.status_code == 200
            assert app_res.json()["inspection_status"] == "APPROVED"

            # Duplicate approval strictly blocked (409)
            dup_app = client.post(
                f"/api/v1/inspections/{s1}/approve",
                headers=rev1_h,
                json={"reason": "Duplicate approval attempt"},
            )
            assert dup_app.status_code == 409

            # 5. Batch independence: approving s1 did NOT auto-approve sibling s2
            s2_doc = client.get(f"/api/v1/inspections/{s2}", headers=rev1_h).json()
            assert s2_doc["inspection_status"] != "APPROVED"
            assert s2_doc["batch_id"] == batch_id

            # 6. Admin can reassign s2 to Reviewer 2
            reass = client.post(
                f"/api/v1/inspections/{s2}/assign-reviewer",
                headers=admin_h,
                json={"reviewer_email": temp_rev2_email},
            )
            assert reass.status_code == 200
            assert reass.json()["assigned_reviewer_email"] == temp_rev2_email

            # Reviewer overview endpoint returns structured real KPIs
            rov = client.get("/api/v1/analytics/reviewer-overview", headers=rev1_h)
            assert rov.status_code == 200
            assert "assigned_to_me" in rov.json()["kpis"]
            assert "approved_by_me" in rov.json()["kpis"]
    finally:
        for sid in created_scans:
            db.inspections.delete_one({"scan_id": sid})
            db.audit_logs.delete_many({"resource_id": sid})
            sdir = settings.STORAGE_ROOT / "inspections" / sid
            if sdir.exists():
                shutil.rmtree(sdir, ignore_errors=True)
        for bid in created_batches:
            db.batches.delete_one({"batch_id": bid})
        db.users.delete_many({"email": temp_rev2_email})
        mongo.close()


def test_reviewer_queue_scopes_inspector_filters_lifo_and_date_validation():
    from datetime import datetime, timedelta, timezone

    created_scans = []
    temp_rev2_email = f"temp_rev_filter_{uuid.uuid4().hex[:6]}@nyayavision.in"
    mongo = MongoClient(settings.MONGODB_URI)
    db = mongo[settings.MONGODB_DB]

    try:
        with TestClient(app) as client:
            insp_tok = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
            rev1_tok = _login(client, "reviewer@nyayavision.in", "Reviewer@2026!")
            insp_h = {"Authorization": f"Bearer {insp_tok}"}
            rev1_h = {"Authorization": f"Bearer {rev1_tok}"}

            now = datetime.now(timezone.utc)
            db.users.insert_one({
                "email": temp_rev2_email,
                "full_name": "Filter Isolation Reviewer",
                "password_hash": hash_password("RevFilter@2026!"),
                "role": "reviewer",
                "department": "Review Unit C",
                "is_active": True,
                "created_at": now,
                "last_login_at": None,
            })

            def _make_scan(name: str, cat: str, rgb) -> str:
                m = {
                    "product_context": {"product_name": name, "category": cat},
                    "is_test_record": True,
                    "allow_duplicate_across_scans": True,
                    "assignments": [{"side": "front"}],
                }
                sr = client.post(
                    "/api/v1/inspections/scan",
                    headers=insp_h,
                    data={"metadata_json": json.dumps(m)},
                    files=[("files", ("item.png", _tiny_png(rgb), "image/png"))],
                )
                assert sr.status_code == 201, sr.text
                sid = sr.json()["scan_id"]
                created_scans.append(sid)
                return sid

            # 1. Draft (unsubmitted)
            s_draft = _make_scan("LIFO Draft Test", "biscuits_bakery", (241, 241, 241))
            # 2. Unassigned IN_REVIEW (older submitted_at)
            s_pool = _make_scan("LIFO Pool Older", "chips_snacks", (242, 242, 242))
            assert client.post(f"/api/v1/inspections/{s_pool}/ocr", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_pool}/evaluate", headers=insp_h).status_code == 200
            # 3. Assigned to rev1 IN_REVIEW (newest submitted_at)
            s_assigned = _make_scan("LIFO Assigned Newest", "biscuits_bakery", (243, 243, 243))
            assert client.post(f"/api/v1/inspections/{s_assigned}/ocr", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_assigned}/evaluate", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_assigned}/claim", headers=rev1_h).status_code == 200
            # 4. Approved by rev1
            s_approved = _make_scan("LIFO Approved Historical", "cereals_grains", (244, 244, 244))
            assert client.post(f"/api/v1/inspections/{s_approved}/ocr", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_approved}/evaluate", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_approved}/approve", headers=rev1_h, json={"reason": "Approved check"}).status_code == 200
            # 5. Completed by inspector
            s_completed = _make_scan("LIFO Completed Historical", "edible_oils", (245, 245, 245))
            assert client.post(f"/api/v1/inspections/{s_completed}/complete", headers=insp_h, json={"reason": "Completed check"}).status_code == 200
            # 6. Assigned to ANOTHER reviewer (must NEVER appear for rev1)
            s_other_rev = _make_scan("Restricted Other Reviewer", "packaged_drinking_water", (246, 246, 246))
            assert client.post(f"/api/v1/inspections/{s_other_rev}/ocr", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_other_rev}/evaluate", headers=insp_h).status_code == 200
            db.inspections.update_one({"scan_id": s_other_rev}, {"$set": {"assigned_reviewer_email": temp_rev2_email}})

            # Ensure explicit distinct timestamps on test-only docs for deterministic LIFO assertion
            db.inspections.update_one({"scan_id": s_pool}, {"$set": {"submitted_at": now - timedelta(minutes=20)}})
            db.inspections.update_one({"scan_id": s_assigned}, {"$set": {"submitted_at": now - timedelta(minutes=5)}})
            db.inspections.update_one({"scan_id": s_draft}, {"$set": {"created_at": now - timedelta(minutes=30)}})
            db.inspections.update_one({"scan_id": s_completed}, {"$set": {"created_at": now - timedelta(minutes=1)}})

            # A. Reviewer 'Pending & Active Queue': active only, NO APPROVED/COMPLETED/DRAFT/other-reviewer, LIFO submitted_at DESC
            q_res = client.get(
                "/api/v1/inspections/manage?include_test=true&reviewer_scope=queue&date_field=submitted_at&sort_by=submitted_at&sort_dir=desc&page_size=50",
                headers=rev1_h,
            )
            assert q_res.status_code == 200, q_res.text
            q_ids = [it["scan_id"] for it in q_res.json()["items"]]
            assert s_assigned in q_ids and s_pool in q_ids
            assert q_ids.index(s_assigned) < q_ids.index(s_pool)  # LIFO newest submitted first!
            assert s_approved not in q_ids
            assert s_completed not in q_ids
            assert s_draft not in q_ids
            assert s_other_rev not in q_ids

            # Attempt to bypass Pending & Active Queue with inspection_status=APPROVED must return 0 matches
            q_bypass = client.get(
                f"/api/v1/inspections/manage?include_test=true&reviewer_scope=queue&inspection_status=APPROVED&search={s_approved}",
                headers=rev1_h,
            )
            assert q_bypass.status_code == 200 and q_bypass.json()["total"] == 0

            # B. Reviewer 'Assigned to Me': ONLY assigned active (NO pool, NO approved, NO other reviewer)
            a_res = client.get(
                "/api/v1/inspections/manage?include_test=true&reviewer_scope=assigned&page_size=50",
                headers=rev1_h,
            )
            assert a_res.status_code == 200
            a_ids = [it["scan_id"] for it in a_res.json()["items"]]
            assert s_assigned in a_ids
            assert s_pool not in a_ids
            assert s_approved not in a_ids
            assert s_other_rev not in a_ids

            # C. Reviewer 'All Accessible': includes active + pool + accessible historical APPROVED/COMPLETED, NEVER other reviewer
            all_res = client.get(
                "/api/v1/inspections/manage?include_test=true&reviewer_scope=all&page_size=50",
                headers=rev1_h,
            )
            assert all_res.status_code == 200
            all_ids = [it["scan_id"] for it in all_res.json()["items"]]
            assert {s_assigned, s_pool, s_approved, s_completed}.issubset(set(all_ids))
            assert s_other_rev not in all_ids

            # D. Reviewer search by inspector email + category + submitted date combined
            from app.core.datetime_utils import IST_TZ
            today_str = now.astimezone(IST_TZ).date().isoformat()
            comb_res = client.get(
                f"/api/v1/inspections/manage?include_test=true&reviewer_scope=queue&search=inspector@nyayavision.in"
                f"&category=biscuits_bakery&date_field=submitted_at&date_from={today_str}&date_to={today_str}&page_size=50",
                headers=rev1_h,
            )
            assert comb_res.status_code == 200
            comb_ids = [it["scan_id"] for it in comb_res.json()["items"]]
            assert s_assigned in comb_ids and s_pool not in comb_ids

            # Invalid date range (From > To) returns 422
            bad_dates = client.get(
                "/api/v1/inspections/manage?date_from=2026-12-20&date_to=2026-12-10",
                headers=rev1_h,
            )
            assert bad_dates.status_code == 422

            # E. Inspector LIFO newest first & distinct SUBMITTED vs IN_REVIEW status filters
            insp_lifo = client.get(
                "/api/v1/inspections/manage?include_test=true&sort_by=created_at&sort_dir=desc&page_size=50",
                headers=insp_h,
            )
            assert insp_lifo.status_code == 200
            i_ids = [it["scan_id"] for it in insp_lifo.json()["items"]]
            assert i_ids.index(s_completed) < i_ids.index(s_draft)  # newest created_at first!

            sub_only = client.get(
                "/api/v1/inspections/manage?include_test=true&inspection_status=SUBMITTED&page_size=50",
                headers=insp_h,
            )
            sub_ids = {it["scan_id"] for it in sub_only.json()["items"]}
            assert s_completed in sub_ids
            assert s_assigned not in sub_ids  # IN_REVIEW does NOT leak into SUBMITTED!

            # F. Supported categories endpoint
            cats = client.get("/api/v1/inspections/categories", headers=rev1_h)
            assert cats.status_code == 200
            cat_vals = {c["value"] for c in cats.json()}
            assert cat_vals == {
                "biscuits_bakery",
                "chips_snacks",
                "cereals_grains",
                "packaged_drinking_water",
                "edible_oils",
            }

            # G. Full Return -> Reopen -> Resubmit lifecycle + Queue Reappearance + Lifecycle UTC Timestamps
            s_cycle = _make_scan("Resubmit Lifecycle Check", "biscuits_bakery", (247, 247, 247))
            assert client.post(f"/api/v1/inspections/{s_cycle}/ocr", headers=insp_h).status_code == 200
            assert client.post(f"/api/v1/inspections/{s_cycle}/evaluate", headers=insp_h).status_code == 200
            claim_r = client.post(f"/api/v1/inspections/{s_cycle}/claim", headers=rev1_h)
            assert claim_r.status_code == 200
            claim_body = claim_r.json()
            assert claim_body.get("submitted_at", "").endswith("Z")
            assert claim_body.get("reviewer_assigned_at", "").endswith("Z")
            assert claim_body.get("review_started_at", "").endswith("Z")

            ret_r = client.post(
                f"/api/v1/inspections/{s_cycle}/return",
                headers=rev1_h,
                json={"reason": "Need clearer back label photo before approval."},
            )
            assert ret_r.status_code == 200
            assert ret_r.json()["inspection_status"] == "RETURNED"

            reop_r = client.post(
                f"/api/v1/inspections/{s_cycle}/reopen",
                headers=insp_h,
                json={"reason": "Captured clearer package image and verified OCR text."},
            )
            assert reop_r.status_code == 200
            assert reop_r.json()["inspection_status"] == "REOPENED"

            resub_r = client.post(
                f"/api/v1/inspections/{s_cycle}/resubmit",
                headers=insp_h,
                json={"reason": "Updated declaration evidence ready for final review."},
            )
            assert resub_r.status_code == 200
            resub_body = resub_r.json()
            assert resub_body["inspection_status"] == "IN_REVIEW"
            assert resub_body.get("resubmitted_at", "").endswith("Z")

            # Duplicate resubmit while already IN_REVIEW must return clean HTTP 409 conflict
            dup_resub = client.post(
                f"/api/v1/inspections/{s_cycle}/resubmit",
                headers=insp_h,
                json={"reason": "Duplicate submit check"},
            )
            assert dup_resub.status_code == 409

            # Resubmitted inspection MUST appear in BOTH Assigned to Me and All Accessible queues
            q_after = client.get("/api/v1/inspections/manage?include_test=true&reviewer_scope=queue&page_size=50", headers=rev1_h)
            a_after = client.get("/api/v1/inspections/manage?include_test=true&reviewer_scope=assigned&page_size=50", headers=rev1_h)
            assert s_cycle in [it["scan_id"] for it in q_after.json()["items"]]
            assert s_cycle in [it["scan_id"] for it in a_after.json()["items"]]

            app_r = client.post(
                f"/api/v1/inspections/{s_cycle}/approve",
                headers=rev1_h,
                json={"reason": "Verified resubmitted evidence cleanly."},
            )
            assert app_r.status_code == 200
            assert app_r.json()["inspection_status"] == "APPROVED"

            dup_app = client.post(
                f"/api/v1/inspections/{s_cycle}/approve",
                headers=rev1_h,
                json={"reason": "Duplicate approval attempt"},
            )
            assert dup_app.status_code == 409

            # H. Pending vs In Review assignment semantics, combined filters & atomic claim isolation
            pend_res = client.get(
                "/api/v1/inspections/manage?include_test=true&reviewer_scope=all&inspection_status=PENDING&page_size=50",
                headers=rev1_h,
            )
            assert pend_res.status_code == 200
            pend_ids = [it["scan_id"] for it in pend_res.json()["items"]]
            assert s_pool in pend_ids
            assert s_assigned not in pend_ids
            assert s_approved not in pend_ids
            assert s_completed not in pend_ids
            assert s_draft not in pend_ids
            assert s_other_rev not in pend_ids

            # Pending + category + search combined
            pend_comb = client.get(
                "/api/v1/inspections/manage?include_test=true&reviewer_scope=all&inspection_status=PENDING&category=chips_snacks&search=LIFO%20Pool",
                headers=rev1_h,
            )
            assert pend_comb.status_code == 200
            assert [it["scan_id"] for it in pend_comb.json()["items"]] == [s_pool]

            # In Review returns ONLY logged-in Reviewer's active assigned inspections
            inrev_res = client.get(
                "/api/v1/inspections/manage?include_test=true&reviewer_scope=all&inspection_status=IN_REVIEW&page_size=50",
                headers=rev1_h,
            )
            assert inrev_res.status_code == 200
            inrev_ids = [it["scan_id"] for it in inrev_res.json()["items"]]
            assert s_assigned in inrev_ids
            assert s_pool not in inrev_ids
            assert s_approved not in inrev_ids
            assert s_other_rev not in inrev_ids

            # Claiming s_pool atomically moves it from Pending to In Review / Assigned to Me
            c_pool = client.post(f"/api/v1/inspections/{s_pool}/claim", headers=rev1_h)
            assert c_pool.status_code == 200
            assert c_pool.json()["assigned_reviewer_email"] == "reviewer@nyayavision.in"

            pend_after = client.get(
                f"/api/v1/inspections/manage?include_test=true&reviewer_scope=all&inspection_status=PENDING&search={s_pool}",
                headers=rev1_h,
            ).json()["items"]
            assert all(it["scan_id"] != s_pool for it in pend_after)

            inrev_after = client.get(
                f"/api/v1/inspections/manage?include_test=true&reviewer_scope=all&inspection_status=IN_REVIEW&search={s_pool}",
                headers=rev1_h,
            ).json()["items"]
            assert [it["scan_id"] for it in inrev_after] == [s_pool]

            # Second reviewer cannot claim already-claimed s_pool
            rev2_tok = _login(client, temp_rev2_email, "RevFilter@2026!")
            rev2_h = {"Authorization": f"Bearer {rev2_tok}"}
            c_pool_rev2 = client.post(f"/api/v1/inspections/{s_pool}/claim", headers=rev2_h)
            assert c_pool_rev2.status_code in (403, 409)
    finally:
        for sid in created_scans:
            db.inspections.delete_one({"scan_id": sid})
            db.audit_logs.delete_many({"resource_id": sid})
            sdir = settings.STORAGE_ROOT / "inspections" / sid
            if sdir.exists():
                shutil.rmtree(sdir, ignore_errors=True)
        db.users.delete_many({"email": temp_rev2_email})
        mongo.close()
