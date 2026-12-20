"""R4 Security Tests: Consumer RBAC isolation, HTTP 429 rate limiting, controlled Admin script & audit logs."""
from __future__ import annotations

import time
import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.core.config import settings
from app.core.rate_limit import rate_limiter
from app.main import app
from scripts.create_admin import provision_admin


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_r4_consumer_isolation_rate_limiting_and_audit_logs(monkeypatch):
    rate_limiter.reset()
    created_emails: list[str] = []

    with TestClient(app) as client:
        admin_h = _login(client, "admin@nyayavision.in", "Admin@2026!")
        insp_h = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        rev_h = _login(client, "reviewer@nyayavision.in", "Reviewer@2026!")

        cons_email = f"r4cons_{int(time.time())}@nyayavision.in"
        created_emails.append(cons_email)
        res = client.post(
            "/api/v1/admin/users",
            headers=admin_h,
            json={"email": cons_email, "full_name": "R4 Consumer", "password": "ConsumerPass@2026", "role": "consumer"},
        )
        assert res.status_code == 201, res.text
        cons_h = _login(client, cons_email, "ConsumerPass@2026")

        try:
            # 1. Consumer role cannot access internal inspections, analytics, products, or admin audit logs (403)
            assert client.get("/api/v1/inspections", headers=cons_h).status_code == 403
            assert client.get("/api/v1/analytics/overview", headers=cons_h).status_code == 403
            assert client.get("/api/v1/products", headers=cons_h).status_code == 403
            assert client.get("/api/v1/admin/audit-logs", headers=cons_h).status_code == 403
            assert client.get("/api/v1/admin/audit-logs", headers=insp_h).status_code == 403
            assert client.get("/api/v1/admin/audit-logs", headers=rev_h).status_code == 403

            # Consumer CAN access Sahayak, Consumer Reports, and Legal Rules
            assert client.get("/api/v1/sahayak/conversations", headers=cons_h).status_code == 200
            assert client.get("/api/v1/consumer-reports", headers=cons_h).status_code == 200
            assert client.get("/api/v1/rules", headers=cons_h).status_code == 200

            # 2. Admin can inspect complete audit logs and verify real recorded events
            logs = client.get("/api/v1/admin/audit-logs?action=ADMIN_USER_CREATED&page=1&page_size=10", headers=admin_h)
            assert logs.status_code == 200
            assert logs.json()["total"] >= 1
            assert any(item.get("actor_role") == "admin" for item in logs.json()["items"])

            # 3. Real HTTP 429 rate limiting enforcement
            rate_limiter.reset()
            monkeypatch.setattr(settings, "RATE_LIMIT_AUTH_PER_MIN", 3)
            for _ in range(3):
                r_ok = client.post("/api/v1/auth/login", json={"email": cons_email, "password": "wrong-password"})
                assert r_ok.status_code == 401
            r_429 = client.post("/api/v1/auth/login", json={"email": cons_email, "password": "wrong-password"})
            assert r_429.status_code == 429
            assert "retry-after" in {k.lower(): v for k, v in r_429.headers.items()}
            assert "traceback" not in r_429.text.lower()
        finally:
            rate_limiter.reset()
            db = MongoClient(settings.MONGODB_URI)[settings.MONGODB_DB]
            db["users"].delete_many({"email": {"$in": created_emails}})


def test_r4_controlled_admin_provisioning_never_promotes_reviewer():
    import asyncio

    with pytest.raises(SystemExit) as exc:
        asyncio.run(
            provision_admin(
                email="reviewer@nyayavision.in",
                full_name="Should Fail",
                password="StrongAdminPass@2026",
                department="Audit",
            )
        )
    assert "reviewer" in str(exc.value).lower()
