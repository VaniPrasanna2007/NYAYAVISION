from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.rule import (
    LegalRuleCreate,
    LegalRuleResponse,
    LegalRuleUpdate,
    RuleSetSnapshotSummary,
    RuleVersionRecord,
    SourceReference,
    VerificationStatus,
)


def is_rule_currently_effective(rule_doc: Dict[str, Any], on_date: Optional[date] = None) -> bool:
    """Determine whether a rule is legally effective on the given date without combining conflicting states."""
    ref = on_date or date.today()
    v_status = rule_doc.get("verification_status", "")
    if v_status in (VerificationStatus.SUPERSEDED.value, VerificationStatus.NOT_YET_EFFECTIVE.value):
        return False

    eff_from = date.fromisoformat(rule_doc["effective_from_date"])
    if ref < eff_from:
        return False

    eff_until_raw = rule_doc.get("effective_until_date")
    if eff_until_raw:
        eff_until = date.fromisoformat(eff_until_raw)
        if ref > eff_until:
            return False

    return bool(rule_doc.get("is_active", True))


def to_rule_response(doc: Dict[str, Any], on_date: Optional[date] = None) -> LegalRuleResponse:
    clean = {k: v for k, v in doc.items() if k != "_id"}
    clean["currently_effective"] = is_rule_currently_effective(clean, on_date=on_date)
    return LegalRuleResponse(**clean)


def build_finding_source_reference(rule_doc: Dict[str, Any], snapshot_id: str) -> SourceReference:
    """Attach immutable provenance & source reference to every compliance finding."""
    return SourceReference(
        rule_id=rule_doc["rule_id"],
        rule_version=rule_doc["version"],
        rule_set_snapshot_id=snapshot_id,
        rule_number_subrule=rule_doc["rule_number_subrule"],
        rule_title=rule_doc["rule_title"],
        requirement_type=rule_doc["requirement_type"],
        notification_number=rule_doc.get("notification_number"),
        publication_date=rule_doc.get("publication_date"),
        effective_from_date=rule_doc["effective_from_date"],
        effective_until_date=rule_doc.get("effective_until_date"),
        official_source_url=rule_doc["official_source_url"],
        source_document_name=rule_doc["source_document_name"],
        source_page_number=rule_doc["source_page_number"],
        verification_status=rule_doc["verification_status"],
    )


async def create_rule_set_snapshot(
    db: AsyncIOMotorDatabase,
    actor_email: str,
    reason: str,
) -> RuleSetSnapshotSummary:
    """Persist an immutable snapshot of all current rules so old inspections keep exact versions."""
    now = datetime.now(timezone.utc)
    snapshot_id = f"RS-{now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
    cursor = db.legal_rules.find({}, {"_id": 0}).sort("rule_id", 1)
    rules = await cursor.to_list(length=500)
    rule_versions = {r["rule_id"]: r["version"] for r in rules}

    doc = {
        "snapshot_id": snapshot_id,
        "created_at": now,
        "created_by": actor_email,
        "reason": reason,
        "rule_count": len(rules),
        "rule_versions": rule_versions,
        "rules": rules,
    }
    await db.rule_set_snapshots.insert_one(doc)
    return RuleSetSnapshotSummary(
        snapshot_id=snapshot_id,
        created_at=now,
        created_by=actor_email,
        reason=reason,
        rule_count=len(rules),
        rule_versions=rule_versions,
    )


async def get_latest_snapshot_id(db: AsyncIOMotorDatabase) -> str:
    doc = await db.rule_set_snapshots.find_one({}, {"snapshot_id": 1}, sort=[("created_at", -1)])
    if not doc:
        snap = await create_rule_set_snapshot(db, "system", "Auto-created initial snapshot")
        return snap.snapshot_id
    return doc["snapshot_id"]


async def get_rules_for_snapshot(db: AsyncIOMotorDatabase, snapshot_id: str) -> List[Dict[str, Any]]:
    """Retrieve the exact frozen rule set used at the time an older inspection was executed."""
    snap = await db.rule_set_snapshots.find_one({"snapshot_id": snapshot_id}, {"_id": 0})
    if not snap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Rule snapshot {snapshot_id} not found")
    return snap.get("rules", [])


async def list_rules(
    db: AsyncIOMotorDatabase,
    search: Optional[str] = None,
    verification_status: Optional[str] = None,
    requirement_type: Optional[str] = None,
    category: Optional[str] = None,
    only_effective: Optional[bool] = None,
) -> List[LegalRuleResponse]:
    query: Dict[str, Any] = {}
    if verification_status:
        query["verification_status"] = verification_status
    if requirement_type:
        query["requirement_type"] = requirement_type
    if category:
        query["applicable_product_category"] = category
    if search:
        query["$or"] = [
            {"rule_id": {"$regex": search, "$options": "i"}},
            {"rule_number_subrule": {"$regex": search, "$options": "i"}},
            {"rule_title": {"$regex": search, "$options": "i"}},
            {"legal_requirement": {"$regex": search, "$options": "i"}},
            {"notification_number": {"$regex": search, "$options": "i"}},
        ]

    docs = await db.legal_rules.find(query, {"_id": 0}).sort("rule_id", 1).to_list(length=500)
    results = [to_rule_response(d) for d in docs]
    if only_effective is not None:
        results = [r for r in results if r.currently_effective is only_effective]
    return results


async def get_rule_by_id(db: AsyncIOMotorDatabase, rule_id: str) -> LegalRuleResponse:
    doc = await db.legal_rules.find_one({"rule_id": rule_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Rule '{rule_id}' not found")
    return to_rule_response(doc)


async def create_rule(db: AsyncIOMotorDatabase, payload: LegalRuleCreate, actor_email: str) -> LegalRuleResponse:
    existing = await db.legal_rules.find_one({"rule_id": payload.rule_id})
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Rule '{payload.rule_id}' already exists")

    now = datetime.now(timezone.utc)
    data = payload.model_dump(exclude={"change_reason"}, mode="json")
    data["version"] = 1
    data["updated_at"] = now
    data["updated_by"] = actor_email

    await db.legal_rules.insert_one(dict(data))
    await db.rule_versions.insert_one({
        "rule_id": payload.rule_id,
        "version": 1,
        "rule_snapshot": data,
        "change_reason": payload.change_reason,
        "changed_by": actor_email,
        "changed_at": now,
    })
    await create_rule_set_snapshot(db, actor_email, f"Added rule {payload.rule_id} v1: {payload.change_reason}")
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "RULE_CREATED",
        "resource_type": "legal_rule",
        "resource_id": payload.rule_id,
        "details": {"version": 1, "reason": payload.change_reason},
        "timestamp": now,
    })
    return to_rule_response(data)


async def update_rule(
    db: AsyncIOMotorDatabase,
    rule_id: str,
    payload: LegalRuleUpdate,
    actor_email: str,
) -> LegalRuleResponse:
    existing = await db.legal_rules.find_one({"rule_id": rule_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Rule '{rule_id}' not found")

    updates = payload.model_dump(exclude_unset=True, exclude={"change_reason"}, mode="json")
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields supplied to update")

    now = datetime.now(timezone.utc)
    new_version = int(existing.get("version", 1)) + 1
    merged = {**existing, **updates}
    merged["version"] = new_version
    merged["updated_at"] = now
    merged["updated_by"] = actor_email

    await db.legal_rules.replace_one({"rule_id": rule_id}, dict(merged))
    await db.rule_versions.insert_one({
        "rule_id": rule_id,
        "version": new_version,
        "rule_snapshot": merged,
        "change_reason": payload.change_reason,
        "changed_by": actor_email,
        "changed_at": now,
    })
    await create_rule_set_snapshot(db, actor_email, f"Updated {rule_id} to v{new_version}: {payload.change_reason}")
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "RULE_UPDATED",
        "resource_type": "legal_rule",
        "resource_id": rule_id,
        "details": {"version": new_version, "updated_fields": list(updates.keys()), "reason": payload.change_reason},
        "timestamp": now,
    })
    return to_rule_response(merged)


async def get_rule_version_history(db: AsyncIOMotorDatabase, rule_id: str) -> List[RuleVersionRecord]:
    docs = await db.rule_versions.find({"rule_id": rule_id}, {"_id": 0}).sort("version", -1).to_list(length=100)
    if not docs:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"No version history found for '{rule_id}'")
    return [RuleVersionRecord(**d) for d in docs]


async def list_rule_snapshots(db: AsyncIOMotorDatabase) -> List[RuleSetSnapshotSummary]:
    docs = await db.rule_set_snapshots.find(
        {},
        {"_id": 0, "rules": 0},
    ).sort("created_at", -1).to_list(length=50)
    return [RuleSetSnapshotSummary(**d) for d in docs]
