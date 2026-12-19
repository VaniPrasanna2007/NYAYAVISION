import io
import json
from pathlib import Path
import shutil
import uuid

from PIL import Image, ImageDraw, ImageFont
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.core.config import settings
from app.main import app
from app.services import ocr_service


def _font(size: int = 30):
    for p in [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def _render_label(lines: list[str], size=(1100, 800)) -> bytes:
    img = Image.new("RGB", size, (250, 248, 240))
    draw = ImageDraw.Draw(img)
    draw.rectangle([25, 25, size[0] - 25, size[1] - 25], fill=(255, 255, 255), outline=(15, 30, 54), width=12)
    f = _font(32)
    y = 100
    for ln in lines:
        draw.text((80, y), ln, fill=(10, 15, 25), font=f)
        y += 85
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _parse_sse(raw_text: str) -> list[dict]:
    events = []
    for frame in raw_text.split("\n\n"):
        lines = [ln[5:].strip() for ln in frame.splitlines() if ln.startswith("data:")]
        if lines:
            events.append(json.loads("\n".join(lines)))
    return events


def test_live_pipeline_sequential_order_omitted_side_and_retry(monkeypatch):
    created_scans = []
    created_products = []
    sync_client = MongoClient(settings.MONGODB_URI)
    sync_db = sync_client[settings.MONGODB_DB]

    try:
        with TestClient(app) as client:
            token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
            headers = {"Authorization": f"Bearer {token}"}

            front_bytes = _render_label([
                "Product: Live Oats Biscuit",
                "Net Quantity: 150 g",
            ])
            back_bytes = _render_label([
                "MRP Rs. 40.00 (Incl. of all taxes)",
                "Mfd by: FreshBake India Pvt Ltd, Pune 411001",
            ])

            # Intentionally upload BACK before FRONT to verify canonical FRONT -> BACK ordering & SIDE = NOT_PROVIDED
            meta = {
                "product_context": {
                    "product_name": "Live Pipeline Test Pack",
                    "category": "biscuits_bakery",
                },
                "assignments": [{"side": "back"}, {"side": "front"}],
                "allow_duplicate_across_scans": True,
                "is_test_record": True,
            }
            init_res = client.post(
                "/api/v1/inspections/live-scan/init",
                headers=headers,
                data={"metadata_json": json.dumps(meta)},
                files=[
                    ("files", ("back.png", back_bytes, "image/png")),
                    ("files", ("front.png", front_bytes, "image/png")),
                ],
            )
            assert init_res.status_code == 201, init_res.text
            init_data = init_res.json()
            scan_id = init_data["scan_id"]
            created_scans.append(scan_id)
            created_products.append(init_data["product_id"])

            assert init_data["ordered_sides"] == ["front", "back"]
            assert init_data["sides_state"]["front"] == "PENDING"
            assert init_data["sides_state"]["back"] == "PENDING"
            assert init_data["sides_state"]["side"] == "NOT_PROVIDED"

            # Verify raw variant accessible immediately after init before preprocessing
            front_img_id = next(s["image_id"] for s in init_data["staged_images"] if s["side"] == "front")
            assert client.get(f"/api/v1/inspections/{scan_id}/images/{front_img_id}/raw", headers=headers).status_code == 200

            # Simulate transient OCR failure on BACK only so FRONT is preserved cleanly
            real_extract = ocr_service.extract_ocr_for_image
            failed_once = {"flag": False}

            def flaky_ocr(img_rec):
                if img_rec.side.value == "back" and not failed_once["flag"]:
                    failed_once["flag"] = True
                    raise RuntimeError("Simulated BACK OCR engine timeout")
                return real_extract(img_rec)

            monkeypatch.setattr(ocr_service, "extract_ocr_for_image", flaky_ocr)

            fail_stream = client.post(
                f"/api/v1/inspections/{scan_id}/live-scan/stream?retry_failed_only=true",
                headers=headers,
            )
            assert fail_stream.status_code == 200, fail_stream.text
            fail_events = _parse_sse(fail_stream.text)
            types = [e["type"] for e in fail_events]
            assert "side_ocr_completed" in types
            assert "side_completed" in types
            assert "pipeline_failed" in types
            assert "pipeline_completed" not in types

            fail_ev = next(e for e in fail_events if e["type"] == "pipeline_failed")
            assert fail_ev["failed_side"] == "back"
            assert fail_ev["completed_sides"] == ["front"]

            # Retry with real OCR restored -> must emit side_restored for FRONT, execute BACK, then rule_engine -> pipeline_completed
            retry_stream = client.post(
                f"/api/v1/inspections/{scan_id}/live-scan/stream?retry_failed_only=true",
                headers=headers,
            )
            assert retry_stream.status_code == 200, retry_stream.text
            retry_events = _parse_sse(retry_stream.text)
            retry_types = [e["type"] for e in retry_events]
            assert "side_restored" in retry_types
            restored = next(e for e in retry_events if e["type"] == "side_restored")
            assert restored["side"] == "front"

            # Verify rule_engine runs strictly AFTER back OCR completed
            back_ocr_idx = next(i for i, e in enumerate(retry_events) if e["type"] == "side_ocr_completed" and e.get("side") == "back")
            rule_run_idx = next(i for i, e in enumerate(retry_events) if e["type"] == "stage_update" and e.get("stage_key") == "rule_engine" and e.get("status") == "RUNNING")
            assert rule_run_idx > back_ocr_idx

            assert retry_events[-1]["type"] == "pipeline_completed"
            term = retry_events[-1]
            assert term["overall_percent"] == 100
            assert len(term["ocr"]["per_image_ocr"]) == 2
            assert all(len(o["lines"]) > 0 for o in term["ocr"]["per_image_ocr"])
            assert term["evidence"]["summary"]["total_findings"] >= 10
    finally:
        for sid in created_scans:
            sync_db.inspections.delete_one({"scan_id": sid})
            sync_db.audit_logs.delete_many({"resource_id": sid})
            sdir = settings.STORAGE_ROOT / "inspections" / sid
            if sdir.exists():
                shutil.rmtree(sdir, ignore_errors=True)
        for pid in created_products:
            sync_db.products.delete_one({"product_id": pid})
        sync_client.close()

        sync_client.close()


def test_live_pipeline_three_sides_sequence_per_side_stages_and_front_only():
    created_scans = []
    created_products = []
    sync_client = MongoClient(settings.MONGODB_URI)
    sync_db = sync_client[settings.MONGODB_DB]

    try:
        with TestClient(app) as client:
            token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
            headers = {"Authorization": f"Bearer {token}"}

            # Case 1: 3-side scan (Front + Back + Side uploaded out of order -> canonical front -> back -> side)
            front_bytes = _render_label(["Product: Trio Crunch", "Net Quantity: 200 g"])
            back_bytes = _render_label(["MRP Rs. 60.00 (Incl. of all taxes)", "Mfd: 10/2026"])
            side_bytes = _render_label(["Consumer Care: care@triocrunch.in", "Origin: India"])

            meta3 = {
                "product_context": {"product_name": "Trio Crunch Pack", "category": "chips_snacks"},
                "assignments": [{"side": "side"}, {"side": "back"}, {"side": "front"}],
                "allow_duplicate_across_scans": True,
                "is_test_record": True,
            }
            init3 = client.post(
                "/api/v1/inspections/live-scan/init",
                headers=headers,
                data={"metadata_json": json.dumps(meta3)},
                files=[
                    ("files", ("side.png", side_bytes, "image/png")),
                    ("files", ("back.png", back_bytes, "image/png")),
                    ("files", ("front.png", front_bytes, "image/png")),
                ],
            )
            assert init3.status_code == 201, init3.text
            d3 = init3.json()
            created_scans.append(d3["scan_id"])
            created_products.append(d3["product_id"])
            assert d3["ordered_sides"] == ["front", "back", "side"]

            stream3 = client.post(
                f"/api/v1/inspections/{d3['scan_id']}/live-scan/stream?retry_failed_only=true",
                headers=headers,
            )
            assert stream3.status_code == 200, stream3.text
            evs3 = _parse_sse(stream3.text)

            # Verify run_id and strictly monotonic seq across all SSE frames
            run_ids = {e.get("run_id") for e in evs3}
            assert len(run_ids) == 1 and None not in run_ids
            seqs = [e.get("seq") for e in evs3]
            assert seqs == list(range(1, len(evs3) + 1))

            # Verify automatic sequential transition order: FRONT -> BACK -> SIDE
            active_order = [e["side"] for e in evs3 if e["type"] == "side_active"]
            assert active_order == ["front", "back", "side"]
            completed_order = [e["side"] for e in evs3 if e["type"] == "side_completed"]
            assert completed_order == ["front", "back", "side"]

            # Verify per_side_stages tracks independent Stage 1-4 completion for each of the 3 sides
            term3 = evs3[-1]
            assert term3["type"] == "pipeline_completed"
            per_side = term3.get("per_side_stages") or {}
            assert set(["front", "back", "side"]).issubset(per_side.keys())
            for side_key in ("front", "back", "side"):
                stages_for_side = per_side[side_key]
                assert len(stages_for_side) >= 4
                assert all(st["status"] == "COMPLETED" for st in stages_for_side[:4])

            # Case 3: Front-only scan (BACK & SIDE = NOT_PROVIDED)
            front_only_bytes = _render_label(["Single Front Pack", "Net Weight: 100 g", "MRP Rs. 25.00"])
            meta1 = {
                "product_context": {"product_name": "Front Only Pack", "category": "cereals_grains"},
                "assignments": [{"side": "front"}],
                "allow_duplicate_across_scans": True,
                "is_test_record": True,
            }
            init1 = client.post(
                "/api/v1/inspections/live-scan/init",
                headers=headers,
                data={"metadata_json": json.dumps(meta1)},
                files=[("files", ("front_only.png", front_only_bytes, "image/png"))],
            )
            assert init1.status_code == 201, init1.text
            d1 = init1.json()
            created_scans.append(d1["scan_id"])
            created_products.append(d1["product_id"])
            assert d1["ordered_sides"] == ["front"]
            assert d1["sides_state"]["back"] == "NOT_PROVIDED"
            assert d1["sides_state"]["side"] == "NOT_PROVIDED"

            stream1 = client.post(
                f"/api/v1/inspections/{d1['scan_id']}/live-scan/stream?retry_failed_only=true",
                headers=headers,
            )
            assert stream1.status_code == 200, stream1.text
            evs1 = _parse_sse(stream1.text)
            assert [e["side"] for e in evs1 if e["type"] == "side_active"] == ["front"]
            assert evs1[-1]["type"] == "pipeline_completed"
            assert evs1[-1]["sides_state"]["back"] == "NOT_PROVIDED"
            assert evs1[-1]["sides_state"]["side"] == "NOT_PROVIDED"
    finally:
        for sid in created_scans:
            sync_db.inspections.delete_one({"scan_id": sid})
            sync_db.audit_logs.delete_many({"resource_id": sid})
            sdir = settings.STORAGE_ROOT / "inspections" / sid
            if sdir.exists():
                shutil.rmtree(sdir, ignore_errors=True)
        for pid in created_products:
            sync_db.products.delete_one({"product_id": pid})
        sync_client.close()


def test_sample_batch_isolation_and_accessibility():
    """Verify sample_batch_id & is_sample_batch remain isolated from real KPIs/lists while View Results works."""
    created_scans = []
    created_products = []
    sync_client = MongoClient(settings.MONGODB_URI)
    sync_db = sync_client[settings.MONGODB_DB]

    try:
        with TestClient(app) as client:
            token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
            headers = {"Authorization": f"Bearer {token}"}

            base_ov = client.get("/api/v1/analytics/overview", headers=headers).json()
            base_weekly = client.get("/api/v1/analytics/weekly-activity?weeks=4", headers=headers).json()
            base_list = client.get("/api/v1/inspections", headers=headers).json()

            front_bytes = _render_label(["Parle-G Original Gluco Biscuits", "Net Quantity: 45 g", "MRP Rs. 5.00"])
            back_bytes = _render_label(["Parle Products Pvt. Ltd., Mumbai", "Product of India"])
            meta = {
                "product_context": {
                    "product_name": "Sample Batch Parle-G Check",
                    "brand": "Parle",
                    "category": "biscuits_bakery",
                    "package_type": "Wrapper / Strip",
                    "manufacturer_or_packer": "Parle Products Pvt. Ltd., Mumbai",
                    "country_of_origin": "India",
                },
                "assignments": [{"side": "front"}, {"side": "back"}],
                "allow_duplicate_across_scans": True,
                "is_sample_batch": True,
                "sample_batch_id": "SB-UNIT-TEST",
            }
            init_res = client.post(
                "/api/v1/inspections/live-scan/init",
                headers=headers,
                data={"metadata_json": json.dumps(meta)},
                files=[
                    ("files", ("parleg_front.png", front_bytes, "image/png")),
                    ("files", ("parleg_back.png", back_bytes, "image/png")),
                ],
            )
            assert init_res.status_code == 201, init_res.text
            d = init_res.json()
            sid = d["scan_id"]
            created_scans.append(sid)
            created_products.append(d["product_id"])

            stream_res = client.post(
                f"/api/v1/inspections/{sid}/live-scan/stream?retry_failed_only=true",
                headers=headers,
            )
            assert stream_res.status_code == 200
            evs = _parse_sse(stream_res.text)
            assert evs[-1]["type"] == "pipeline_completed"

            # Verify MongoDB isolation flags & sample_batch_id
            doc = sync_db.inspections.find_one({"scan_id": sid}, {"_id": 0})
            assert doc["is_test_record"] is True
            assert doc["is_sample_batch"] is True
            assert doc["sample_batch_id"] == "SB-UNIT-TEST"
            assert doc["record_classification"] == "SAMPLE_BATCH"

            prod = sync_db.products.find_one({"product_id": d["product_id"]}, {"_id": 0})
            assert prod["is_test_record"] is True

            # Verify View Results endpoints still return full OCR + rule evidence by scan_id
            assert client.get(f"/api/v1/inspections/{sid}/ocr", headers=headers).status_code == 200
            assert client.get(f"/api/v1/inspections/{sid}/evidence", headers=headers).status_code == 200

            # Verify Dashboard, Weekly 3D Activity, and Official Inspections/Products exclude this sample batch record
            assert client.get("/api/v1/analytics/overview", headers=headers).json()["kpis"] == base_ov["kpis"]
            assert client.get("/api/v1/analytics/weekly-activity?weeks=4", headers=headers).json()["totals"] == base_weekly["totals"]
            after_list = client.get("/api/v1/inspections", headers=headers).json()
            assert [it["scan_id"] for it in after_list] == [it["scan_id"] for it in base_list]
            manage_list = client.get("/api/v1/inspections/manage", headers=headers).json()["items"]
            assert all(it["scan_id"] != sid for it in manage_list)
            prod_list = client.get("/api/v1/products", headers=headers).json()["items"]
            assert all(p["product_id"] != d["product_id"] for p in prod_list)
    finally:
        for sid in created_scans:
            sync_db.inspections.delete_one({"scan_id": sid})
            sync_db.audit_logs.delete_many({"resource_id": sid})
            sdir = settings.STORAGE_ROOT / "inspections" / sid
            if sdir.exists():
                shutil.rmtree(sdir, ignore_errors=True)
        for pid in created_products:
            sync_db.products.delete_one({"product_id": pid})
        sync_db.batches.delete_one({"batch_id": "SB-UNIT-TEST"})
        sync_client.close()


def test_permanent_batch_storage_two_products_and_change_password():
    """Verify real 2-product permanent batch storage in db.batches + db.inspections and /auth/change-password."""
    created_scans = []
    created_products = []
    created_batch_id = None
    temp_user_email = f"temp_pw_{uuid.uuid4().hex[:8]}@nyayavision.in"
    sync_client = MongoClient(settings.MONGODB_URI)
    sync_db = sync_client[settings.MONGODB_DB]

    try:
        with TestClient(app) as client:
            insp_token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
            insp_headers = {"Authorization": f"Bearer {insp_token}"}

            # 1. Create permanent batch record
            batch_res = client.post(
                "/api/v1/inspections/batches",
                headers=insp_headers,
                json={"batch_name": "E2E Permanent Batch Verify", "is_sample_batch": False, "planned_count": 2},
            )
            assert batch_res.status_code == 201, batch_res.text
            batch_doc = batch_res.json()
            created_batch_id = batch_doc["batch_id"]
            assert created_batch_id.startswith("BAT-")
            assert batch_doc["is_sample_batch"] is False

            # 2. Initialize & run 2 genuine-mode batch products (is_test_record=False)
            for pos, (pname, lines) in enumerate(
                [
                    ("Batch Soap Unit 1", ["Batch Soap 125g", "Net Weight: 125 g", "MRP Rs. 40.00"]),
                    ("Batch Biscuit Unit 2", ["Batch Biscuit 100g", "Net Quantity: 100 g", "MRP Rs. 20.00"]),
                ],
                start=1,
            ):
                img_bytes = _render_label(lines)
                meta = {
                    "product_context": {"product_name": pname, "category": "biscuits_bakery"},
                    "assignments": [{"side": "front"}],
                    "allow_duplicate_across_scans": True,
                    "submission_mode": "batch",
                    "batch_id": created_batch_id,
                    "batch_position": pos,
                    "batch_name": "E2E Permanent Batch Verify",
                    "is_sample_batch": False,
                    "is_test_record": False,
                }
                init_res = client.post(
                    "/api/v1/inspections/live-scan/init",
                    headers=insp_headers,
                    data={"metadata_json": json.dumps(meta)},
                    files=[("files", (f"batch_{pos}.png", img_bytes, "image/png"))],
                )
                assert init_res.status_code == 201, init_res.text
                d = init_res.json()
                assert d["batch_id"] == created_batch_id
                assert d["batch_position"] == pos
                sid = d["scan_id"]
                created_scans.append(sid)
                created_products.append(d["product_id"])

                stream_res = client.post(
                    f"/api/v1/inspections/{sid}/live-scan/stream?retry_failed_only=true",
                    headers=insp_headers,
                )
                assert stream_res.status_code == 200, stream_res.text
                evs = _parse_sse(stream_res.text)
                assert evs[-1]["type"] == "pipeline_completed"

            # 3. Verify batch retrieval & inspection management show both batch items permanently
            get_batch = client.get(f"/api/v1/inspections/batches/{created_batch_id}", headers=insp_headers)
            assert get_batch.status_code == 200, get_batch.text
            bdata = get_batch.json()
            assert bdata["completed_count"] == 2
            assert bdata["total_items"] == 2
            assert bdata["failed_count"] == 0
            assert bdata["processing_count"] == 0
            assert [it["batch_position"] for it in bdata["items"]] == [1, 2]

            list_batches = client.get("/api/v1/inspections/batches", headers=insp_headers)
            assert list_batches.status_code == 200
            assert any(b["batch_id"] == created_batch_id for b in list_batches.json())

            manage_res = client.get(
                f"/api/v1/inspections/manage?search={created_scans[0]}",
                headers=insp_headers,
            )
            assert manage_res.status_code == 200
            items = manage_res.json()["items"]
            assert len(items) == 1
            assert items[0]["submission_mode"] == "batch"
            assert items[0]["batch_id"] == created_batch_id
            assert items[0]["batch_position"] == 1

            # 4. Verify Admin creates isolated user & user changes own password securely
            admin_token = _login(client, "admin@nyayavision.in", "Admin@2026!")
            admin_headers = {"Authorization": f"Bearer {admin_token}"}
            cu = client.post(
                "/api/v1/admin/users",
                headers=admin_headers,
                json={
                    "email": temp_user_email,
                    "full_name": "Temp Password Verifier",
                    "password": "InitPass@2026!",
                    "role": "viewer",
                },
            )
            assert cu.status_code == 201, cu.text

            utoken = _login(client, temp_user_email, "InitPass@2026!")
            uheaders = {"Authorization": f"Bearer {utoken}"}

            bad_pw = client.post(
                "/api/v1/auth/change-password",
                headers=uheaders,
                json={"current_password": "WrongPassword!", "new_password": "NewPass@2026!"},
            )
            assert bad_pw.status_code == 400

            good_pw = client.post(
                "/api/v1/auth/change-password",
                headers=uheaders,
                json={"current_password": "InitPass@2026!", "new_password": "NewPass@2026!"},
            )
            assert good_pw.status_code == 200
            assert good_pw.json()["status"] == "password_updated"

            new_login = _login(client, temp_user_email, "NewPass@2026!")
            assert len(new_login) > 20
    finally:
        for sid in created_scans:
            sync_db.inspections.delete_one({"scan_id": sid})
            sync_db.audit_logs.delete_many({"resource_id": sid})
            sdir = settings.STORAGE_ROOT / "inspections" / sid
            if sdir.exists():
                shutil.rmtree(sdir, ignore_errors=True)
        for pid in created_products:
            sync_db.products.delete_one({"product_id": pid})
        if created_batch_id:
            sync_db.batches.delete_one({"batch_id": created_batch_id})
        sync_db.users.delete_one({"email": temp_user_email})
        sync_db.audit_logs.delete_many({"actor_email": temp_user_email})
        sync_client.close()
