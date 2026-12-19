import asyncio
import io
import json
import time
import jwt
from PIL import Image
import pytest
from fastapi.testclient import TestClient
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import MongoClient

from app.core.config import Settings, settings
from app.knowledge_base.seeder import seed_knowledge_base
from app.main import app


def _login(client: TestClient, email: str, password: str) -> tuple[str, dict]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    return data["access_token"], data["user"]


def test_rbac_all_four_roles_registration_logout_expiry_and_admin():
    created_emails = []
    with TestClient(app) as client:
        # 1. Unauthenticated requests blocked (401)
        assert client.get("/api/v1/analytics/overview").status_code == 401
        assert client.get("/api/v1/inspections").status_code == 401
        assert client.get("/api/v1/admin/users").status_code == 401

        # 2. All 4 roles authenticate cleanly & never expose password_hash
        admin_tok, admin_user = _login(client, "admin@nyayavision.in", "Admin@2026!")
        insp_tok, insp_user = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        rev_tok, rev_user = _login(client, "reviewer@nyayavision.in", "Reviewer@2026!")
        view_tok, view_user = _login(client, "viewer@nyayavision.in", "Viewer@2026!")

        assert admin_user["role"] == "admin"
        assert insp_user["role"] == "inspector"
        assert rev_user["role"] == "reviewer"
        assert view_user["role"] == "viewer"
        assert "password_hash" not in admin_user

        admin_h = {"Authorization": f"Bearer {admin_tok}"}
        insp_h = {"Authorization": f"Bearer {insp_tok}"}
        rev_h = {"Authorization": f"Bearer {rev_tok}"}
        view_h = {"Authorization": f"Bearer {view_tok}"}

        # 3. Viewer is strictly read-only (200 on GET, 403 on all mutations)
        assert client.get("/api/v1/analytics/overview", headers=view_h).status_code == 200
        assert client.get("/api/v1/products", headers=view_h).status_code == 200
        assert client.get("/api/v1/rules", headers=view_h).status_code == 200
        assert client.post("/api/v1/products", headers=view_h, json={"product_name": "Nope", "category": "chips_snacks"}).status_code == 403
        assert client.get("/api/v1/admin/users", headers=view_h).status_code == 403

        # 4. Inspector cannot manage users, rules, settings, or approve/return/override findings
        assert client.get("/api/v1/admin/users", headers=insp_h).status_code == 403
        assert client.get("/api/v1/admin/settings", headers=insp_h).status_code == 403
        assert client.patch("/api/v1/rules/LM-PCR-R6-1E", headers=insp_h, json={"verification_status": "LEGALLY_VERIFIED", "change_reason": "no"}).status_code == 403
        assert client.post("/api/v1/inspections/NONEXISTENT/approve", headers=insp_h, json={"reason": "no"}).status_code == 403

        # 5. Reviewer cannot manage users, rules, settings, or upload scans
        assert client.get("/api/v1/admin/users", headers=rev_h).status_code == 403
        assert client.patch("/api/v1/rules/LM-PCR-R6-1E", headers=rev_h, json={"verification_status": "LEGALLY_VERIFIED", "change_reason": "no"}).status_code == 403

        init_self_reg = client.get("/api/v1/admin/settings", headers=admin_h).json().get("allow_self_registration", False)
        try:
            # 6. Admin disables self-registration -> 403 on /register
            assert client.patch("/api/v1/admin/settings", headers=admin_h, json={"allow_self_registration": False}).status_code == 200
            assert client.get("/api/v1/auth/registration-status").json()["allow_self_registration"] is False
            blocked_reg = client.post(
                "/api/v1/auth/register",
                json={"email": "blocked@nyayavision.in", "full_name": "Blocked", "password": "Password123!"},
            )
            assert blocked_reg.status_code == 403

            # 7. When Admin explicitly enables self-registration, creates Viewer ONLY
            assert client.patch("/api/v1/admin/settings", headers=admin_h, json={"allow_self_registration": True}).status_code == 200
            reg_email = f"viewer_reg_{int(time.time())}@nyayavision.in"
            created_emails.append(reg_email)
            reg_res = client.post(
                "/api/v1/auth/register",
                json={
                    "email": reg_email,
                    "full_name": "Public Observer",
                    "password": "StrongPass@2026",
                    "department": "Consumer Forum",
                },
            )
            assert reg_res.status_code == 201, reg_res.text
            reg_data = reg_res.json()
            assert reg_data["user"]["role"] == "viewer"  # Never escalates
            reg_h = {"Authorization": f"Bearer {reg_data['access_token']}"}

            # Profile update & password change work without allowing role tampering
            prof = client.patch("/api/v1/auth/me", headers=reg_h, json={"full_name": "Updated Observer", "role": "admin"})
            assert prof.status_code == 200
            assert prof.json()["full_name"] == "Updated Observer"
            assert prof.json()["role"] == "viewer"

            chpwd = client.post(
                "/api/v1/auth/change-password",
                headers=reg_h,
                json={"current_password": "StrongPass@2026", "new_password": "NewStrongPass@2026"},
            )
            assert chpwd.status_code == 200

            # Logout revokes JWT jti immediately
            out = client.post("/api/v1/auth/logout", headers=reg_h)
            assert out.status_code == 200
            assert client.get("/api/v1/auth/me", headers=reg_h).status_code == 401

            # 8. Admin creates user, changes role, disables user -> disabled user blocked
            adm_email = f"managed_{int(time.time())}@nyayavision.in"
            created_emails.append(adm_email)
            cu = client.post(
                "/api/v1/admin/users",
                headers=admin_h,
                json={"email": adm_email, "full_name": "Managed User", "password": "UserPass@2026", "role": "inspector"},
            )
            assert cu.status_code == 201
            uid = cu.json()["id"]
            assert client.patch(f"/api/v1/admin/users/{uid}", headers=admin_h, json={"is_active": False}).status_code == 200
            assert client.post("/api/v1/auth/login", json={"email": adm_email, "password": "UserPass@2026"}).status_code == 403

            # 9. Expired JWT rejected (401)
            expired_tok = jwt.encode(
                {"sub": "admin@nyayavision.in", "role": "admin", "jti": "exp123", "exp": int(time.time()) - 60},
                settings.JWT_SECRET_KEY,
                algorithm=settings.JWT_ALGORITHM,
            )
            assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401

            # 10. Admin audit logs contain auth & admin events
            logs = client.get("/api/v1/admin/audit-logs?page=1&page_size=20", headers=admin_h)
            assert logs.status_code == 200
            assert logs.json()["total"] > 0
            assert all("password_hash" not in str(item) for item in logs.json()["items"])
        finally:
            client.patch("/api/v1/admin/settings", headers=admin_h, json={"allow_self_registration": init_self_reg})
            db = MongoClient(settings.MONGODB_URI)[settings.MONGODB_DB]
            db["users"].delete_many({"email": {"$in": created_emails}})
            db["revoked_tokens"].delete_many({"actor_email": {"$in": created_emails}})


def _tiny_test_png() -> bytes:
    img = Image.new("RGB", (400, 300), (245, 245, 245))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_creator_self_approval_restriction_for_all_roles():
    created_scans = []
    with TestClient(app) as client:
        admin_tok, _ = _login(client, "admin@nyayavision.in", "Admin@2026!")
        insp_tok, _ = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        rev_tok, _ = _login(client, "reviewer@nyayavision.in", "Reviewer@2026!")

        admin_h = {"Authorization": f"Bearer {admin_tok}"}
        insp_h = {"Authorization": f"Bearer {insp_tok}"}
        rev_h = {"Authorization": f"Bearer {rev_tok}"}

        def _create_test_scan(creator_headers: dict, tag: str) -> str:
            meta = {
                "product_context": {
                    "product_name": f"Self Approval Audit {tag}",
                    "category": "chips_snacks",
                },
                "is_test_record": True,
                "allow_duplicate_across_scans": True,
                "assignments": [{"side": "front"}],
            }
            res = client.post(
                "/api/v1/inspections/scan",
                headers=creator_headers,
                data={"metadata_json": json.dumps(meta)},
                files=[("files", (f"test_{tag}.png", _tiny_test_png(), "image/png"))],
            )
            assert res.status_code == 201, res.text
            sid = res.json()["scan_id"]
            created_scans.append(sid)
            return sid

        try:
            # 1. Inspector scan: Inspector cannot approve (403); Reviewer CAN approve (200)
            s_insp = _create_test_scan(insp_h, "insp")
            r_insp_self = client.post(f"/api/v1/inspections/{s_insp}/approve", headers=insp_h, json={"reason": "Cannot self approve"})
            assert r_insp_self.status_code == 403
            r_rev_ok = client.post(f"/api/v1/inspections/{s_insp}/approve", headers=rev_h, json={"reason": "Independent reviewer approval"})
            assert r_rev_ok.status_code == 200
            assert r_rev_ok.json()["inspection_status"] == "APPROVED"

            # 2. Reviewer scan: Reviewer cannot self-approve own scan (403); Admin CAN approve (200)
            s_rev = _create_test_scan(rev_h, "rev")
            r_rev_self = client.post(f"/api/v1/inspections/{s_rev}/approve", headers=rev_h, json={"reason": "Self-approval attempt"})
            assert r_rev_self.status_code == 403
            assert "cannot approve their own inspection" in r_rev_self.json()["detail"].lower()

            r_adm_ok = client.post(f"/api/v1/inspections/{s_rev}/approve", headers=admin_h, json={"reason": "Independent admin approval"})
            assert r_adm_ok.status_code == 200
            assert r_adm_ok.json()["inspection_status"] == "APPROVED"

            # 3. Admin scan: Admin cannot self-approve own scan (403); Reviewer CAN approve (200)
            s_adm = _create_test_scan(admin_h, "adm")
            r_adm_self = client.post(f"/api/v1/inspections/{s_adm}/approve", headers=admin_h, json={"reason": "Admin self-approval attempt"})
            assert r_adm_self.status_code == 403
            assert "cannot approve their own inspection" in r_adm_self.json()["detail"].lower()

            r_rev_adm_ok = client.post(f"/api/v1/inspections/{s_adm}/approve", headers=rev_h, json={"reason": "Independent reviewer approval"})
            assert r_rev_adm_ok.status_code == 200
            assert r_rev_adm_ok.json()["inspection_status"] == "APPROVED"
        finally:
            for sid in created_scans:
                client.delete(f"/api/v1/inspections/{sid}", headers=admin_h)


def test_fresh_install_security_hardening_and_config(monkeypatch):
    # 1. Production requires non-placeholder >=32-char JWT_SECRET_KEY and forbids ENABLE_DEV_USER_SEED / ENABLE_DEMO_LOGIN_HINT
    with pytest.raises(ValueError):
        Settings(_env_file=None, APP_ENV="production", JWT_SECRET_KEY="")
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            APP_ENV="production",
            JWT_SECRET_KEY="replace-with-a-random-64-char-local-secret-before-deployment",
        )
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            APP_ENV="production",
            JWT_SECRET_KEY="nyaya-vision-local-dev-secret-change-in-prod",
        )
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            APP_ENV="production",
            JWT_SECRET_KEY="A" * 40,
            ENABLE_DEV_USER_SEED=True,
        )
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            APP_ENV="production",
            JWT_SECRET_KEY="A" * 40,
            ENABLE_DEMO_LOGIN_HINT=True,
        )

    # 2. Development mode without configured secret does not use a static literal and defaults dev seeding OFF
    dev_a = Settings(_env_file=None, APP_ENV="development", JWT_SECRET_KEY="")
    dev_b = Settings(_env_file=None, APP_ENV="development", JWT_SECRET_KEY="")
    assert dev_a.ENABLE_DEV_USER_SEED is False
    assert dev_a.JWT_SECRET_KEY and dev_a.JWT_SECRET_KEY != dev_b.JWT_SECRET_KEY
    assert dev_a.JWT_SECRET_KEY != "nyaya-vision-local-dev-secret-change-in-prod"

    # 3. Fresh DB seeding: disabled dev users + self-registration OFF by default; preserves existing password hashes
    temp_db_name = f"nyaya_vision_seed_test_{int(time.time())}"

    async def _verify_seed():
        client = AsyncIOMotorClient(settings.MONGODB_URI)
        try:
            tdb = client[temp_db_name]
            monkeypatch.setattr("app.knowledge_base.seeder.settings.ENABLE_DEV_USER_SEED", False)
            monkeypatch.setattr("app.knowledge_base.seeder.settings.APP_ENV", "production")
            await seed_knowledge_base(tdb)

            assert await tdb.users.count_documents({}) == 0
            sys_cfg = await tdb.system_settings.find_one({"_id": "global"})
            assert sys_cfg is not None
            assert sys_cfg["allow_self_registration"] is False

            # Preserve existing legitimate user password_hash even when ENABLE_DEV_USER_SEED=True in dev
            await tdb.users.insert_one({
                "email": "admin@nyayavision.in",
                "full_name": "Legitimate Admin",
                "password_hash": "preserved-argon2-hash-do-not-overwrite",
                "role": "admin",
                "is_active": True,
            })
            monkeypatch.setattr("app.knowledge_base.seeder.settings.ENABLE_DEV_USER_SEED", True)
            monkeypatch.setattr("app.knowledge_base.seeder.settings.APP_ENV", "development")
            await seed_knowledge_base(tdb)

            preserved = await tdb.users.find_one({"email": "admin@nyayavision.in"})
            assert preserved is not None
            assert preserved["password_hash"] == "preserved-argon2-hash-do-not-overwrite"
            assert await tdb.users.count_documents({}) == 4
        finally:
            await client.drop_database(temp_db_name)
            client.close()

    asyncio.run(_verify_seed())


def test_role_scoped_login_viewer_registration_validation_and_demo_hint(monkeypatch):
    created_emails = []
    with TestClient(app) as client:
        # 1. Inspector cannot authenticate under Reviewer or Viewer role selector (403)
        mismatch_rev = client.post(
            "/api/v1/auth/login",
            json={"email": "inspector@nyayavision.in", "password": "Inspector@2026!", "expected_role": "reviewer"},
        )
        assert mismatch_rev.status_code == 403
        assert "cannot sign in under 'reviewer'" in mismatch_rev.json()["detail"].lower()

        mismatch_view = client.post(
            "/api/v1/auth/login",
            json={"email": "reviewer@nyayavision.in", "password": "Reviewer@2026!", "expected_role": "inspector"},
        )
        assert mismatch_view.status_code == 403

        # 2. Matching expected_role succeeds
        ok_insp = client.post(
            "/api/v1/auth/login",
            json={"email": "inspector@nyayavision.in", "password": "Inspector@2026!", "expected_role": "inspector"},
        )
        assert ok_insp.status_code == 200
        assert ok_insp.json()["user"]["role"] == "inspector"

        # 3. Unregistered email / wrong password strictly rejected (401)
        assert client.post(
            "/api/v1/auth/login",
            json={"email": "unregistered_user@nyayavision.in", "password": "SomePassword1", "expected_role": "viewer"},
        ).status_code == 401
        assert client.post(
            "/api/v1/auth/login",
            json={"email": "viewer@nyayavision.in", "password": "WrongPassword99", "expected_role": "viewer"},
        ).status_code == 401

        # 4. Demo hint disabled when production or ENABLE_DEMO_LOGIN_HINT=False
        monkeypatch.setattr("app.api.v1.auth.settings.ENABLE_DEMO_LOGIN_HINT", False)
        assert client.get("/api/v1/auth/demo-credentials").json() == {"enabled": False, "roles": {}}

        monkeypatch.setattr("app.api.v1.auth.settings.ENABLE_DEMO_LOGIN_HINT", True)
        monkeypatch.setattr("app.api.v1.auth.settings.APP_ENV", "production")
        assert client.get("/api/v1/auth/demo-credentials").json() == {"enabled": False, "roles": {}}

        # 5. Viewer registration: duplicate rejection (409) & weak password rejection (422) & strict Viewer assignment
        admin_tok, _ = _login(client, "admin@nyayavision.in", "Admin@2026!")
        admin_h = {"Authorization": f"Bearer {admin_tok}"}
        init_reg = client.get("/api/v1/admin/settings", headers=admin_h).json().get("allow_self_registration", False)
        try:
            client.patch("/api/v1/admin/settings", headers=admin_h, json={"allow_self_registration": True})
            weak_pw = client.post(
                "/api/v1/auth/register",
                json={"email": "weak@nyayavision.in", "full_name": "Weak Pass", "password": "onlyletters"},
            )
            assert weak_pw.status_code == 422

            new_email = f"viewer_login_test_{int(time.time())}@nyayavision.in"
            created_emails.append(new_email)
            r1 = client.post(
                "/api/v1/auth/register",
                json={"email": new_email, "full_name": "Viewer Reg Test", "password": "ViewerPass2026", "role": "admin"},
            )
            assert r1.status_code == 201
            assert r1.json()["user"]["role"] == "viewer"

            # Duplicate email returns 409
            r_dup = client.post(
                "/api/v1/auth/register",
                json={"email": new_email, "full_name": "Viewer Dup", "password": "ViewerPass2026"},
            )
            assert r_dup.status_code == 409

            # Registered Viewer can sign in with expected_role='viewer' but NOT as 'inspector'
            assert client.post(
                "/api/v1/auth/login",
                json={"email": new_email, "password": "ViewerPass2026", "expected_role": "viewer"},
            ).status_code == 200
            assert client.post(
                "/api/v1/auth/login",
                json={"email": new_email, "password": "ViewerPass2026", "expected_role": "inspector"},
            ).status_code == 403
        finally:
            client.patch("/api/v1/admin/settings", headers=admin_h, json={"allow_self_registration": init_reg})
            db = MongoClient(settings.MONGODB_URI)[settings.MONGODB_DB]
            db["users"].delete_many({"email": {"$in": created_emails}})


def test_db_outage_returns_503_json_instead_of_500_and_all_three_roles_login():
    from pymongo.errors import PyMongoError

    with TestClient(app) as client:
        for role_email, role_pw, role_name in [
            ("inspector@nyayavision.in", "Inspector@2026!", "inspector"),
            ("reviewer@nyayavision.in", "Reviewer@2026!", "reviewer"),
            ("viewer@nyayavision.in", "Viewer@2026!", "viewer"),
        ]:
            login_res = client.post(
                "/api/v1/auth/login",
                json={"email": role_email, "password": role_pw, "expected_role": role_name},
            )
            assert login_res.status_code == 200, login_res.text
            token = login_res.json()["access_token"]
            me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert me_res.status_code == 200
            assert me_res.json()["role"] == role_name

    class _BrokenUsers:
        async def find_one(self, *_args, **_kwargs):
            raise PyMongoError("simulated outage")

    class _BrokenDB:
        users = _BrokenUsers()

    app.dependency_overrides[__import__("app.core.database", fromlist=["get_database"]).get_database] = lambda: _BrokenDB()
    try:
        with TestClient(app, raise_server_exceptions=False) as err_client:
            res = err_client.post(
                "/api/v1/auth/login",
                json={"email": "viewer@nyayavision.in", "password": "Viewer@2026!", "expected_role": "viewer"},
            )
            assert res.status_code == 503
            assert "database" in res.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()
