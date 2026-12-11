from datetime import date
import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.core.config import settings
from app.main import app
from app.core.database import get_database
from app.schemas.compliance import ComplianceFinding, ComplianceStatus
from app.services.rule_kb_service import (
    build_finding_source_reference,
    get_rules_for_snapshot,
    is_rule_currently_effective,
)


def test_knowledge_base_seeded_and_versioning_e2e():
    with TestClient(app) as client:
        # 1. Health endpoint verifies MongoDB + seeded rules & sources
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        hdata = health.json()
        assert hdata["status"] == "ok"
        assert hdata["legal_rules_count"] >= 14
        assert hdata["source_documents_count"] == 14

        # 2. Authenticate as Admin & Inspector
        admin_login = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@nyayavision.in", "password": "Admin@2026!"},
        )
        assert admin_login.status_code == 200
        admin_token = admin_login.json()["access_token"]

        insp_login = client.post(
            "/api/v1/auth/login",
            json={"email": "inspector@nyayavision.in", "password": "Inspector@2026!"},
        )
        assert insp_login.status_code == 200
        insp_token = insp_login.json()["access_token"]

        # 3. Verify effective-date filtering on 2026-12-09
        rules_res = client.get("/api/v1/rules", headers={"Authorization": f"Bearer {admin_token}"})
        assert rules_res.status_code == 200
        rules_map = {r["rule_id"]: r for r in rules_res.json()}

        # Deferred 2027 rule & omitted Rule 5 must NOT be currently effective
        assert rules_map["LM-PCR-R6-10A"]["currently_effective"] is False
        assert rules_map["LM-PCR-R5-OMITTED"]["currently_effective"] is False
        assert rules_map["LM-PCR-R6-1E"]["currently_effective"] is True
        assert rules_map["LM-PCR-R7-FONT"]["currently_effective"] is True

        # Verify optional vs statutory separation
        assert rules_map["LM-PCR-R6-4A"]["requirement_type"] == "OPTIONAL_PERMISSIBLE"
        assert rules_map["LM-PCR-R6-4A"]["validation_condition"]["statutory"] is False

        # 4. Inspector cannot edit rules (RBAC 403)
        forbidden = client.patch(
            "/api/v1/rules/LM-PCR-R6-1E",
            json={"verification_status": "LEGALLY_VERIFIED", "change_reason": "Unauthorized attempt"},
            headers={"Authorization": f"Bearer {insp_token}"},
        )
        assert forbidden.status_code == 403

        # 5. Record initial snapshot before update & clean up test snapshots/versions afterwards
        mdb = MongoClient(settings.MONGODB_URI)[settings.MONGODB_DB]
        pre_snap_ids = {d["snapshot_id"] for d in mdb.rule_set_snapshots.find({}, {"snapshot_id": 1})}
        pre_rule = mdb.legal_rules.find_one({"rule_id": "LM-PCR-R6-1B"}, {"_id": 0})
        pre_version = pre_rule["version"]

        snaps_before = client.get("/api/v1/rules/snapshots", headers={"Authorization": f"Bearer {admin_token}"}).json()
        old_snap_id = snaps_before[0]["snapshot_id"]
        old_version = rules_map["LM-PCR-R6-1B"]["version"]

        try:
            # 6. Admin updates a rule -> bumps version and creates new snapshot
            upd = client.patch(
                "/api/v1/rules/LM-PCR-R6-1B",
                json={
                    "verification_status": "LEGALLY_VERIFIED",
                    "change_reason": "Reviewed against Principal Rules 2011 PDF p. 43",
                },
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert upd.status_code == 200
            assert upd.json()["version"] == old_version + 1
            assert upd.json()["verification_status"] == "LEGALLY_VERIFIED"

            # 7. Old snapshot MUST retain old_version & old verification_status
            old_snap_detail = client.get(
                f"/api/v1/rules/snapshots/{old_snap_id}",
                headers={"Authorization": f"Bearer {admin_token}"},
            ).json()
            old_r6_1b = next(r for r in old_snap_detail["rules"] if r["rule_id"] == "LM-PCR-R6-1B")
            assert old_r6_1b["version"] == old_version

            # Revert verification_status back cleanly via another versioned update so API path is verified
            revert = client.patch(
                "/api/v1/rules/LM-PCR-R6-1B",
                json={
                    "verification_status": "PENDING_LEGAL_REVIEW",
                    "change_reason": "Automated test cleanup restoring pre-review status",
                },
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert revert.status_code == 200

            # 8. Source reference binding on ComplianceFinding
            src_ref = build_finding_source_reference(old_r6_1b, old_snap_id)
            finding = ComplianceFinding(
                rule_id=old_r6_1b["rule_id"],
                rule_version=old_r6_1b["version"],
                status=ComplianceStatus.PASS,
                message="Generic commodity name declared.",
                observed_value="Biscuits",
                source_reference=src_ref,
            )
            assert finding.source_reference.source_page_number == "p. 43"
            assert finding.source_reference.rule_set_snapshot_id == old_snap_id

            # 9. Preserved PDF download endpoint works
            pdf_res = client.get(
                "/api/v1/rules/sources/download/03_PCR_2017_Corrigendum.pdf",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert pdf_res.status_code == 200
            assert pdf_res.headers["content-type"] == "application/pdf"
        finally:
            if pre_rule is not None:
                mdb.legal_rules.replace_one({"rule_id": "LM-PCR-R6-1B"}, dict(pre_rule))
                mdb.rule_versions.delete_many({"rule_id": "LM-PCR-R6-1B", "version": {"$gt": pre_version}})
            mdb.rule_set_snapshots.delete_many({"snapshot_id": {"$nin": list(pre_snap_ids)}})


def test_effective_date_helper_boundary():
    deferred = {
        "effective_from_date": "2027-07-01",
        "effective_until_date": None,
        "verification_status": "NOT_YET_EFFECTIVE",
        "is_active": False,
    }
    assert is_rule_currently_effective(deferred, on_date=date(2026, 12, 9)) is False
