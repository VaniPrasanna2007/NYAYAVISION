from datetime import datetime, timezone
import json

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import settings
from app.core.security import hash_password
from app.services.rule_kb_service import create_rule_set_snapshot


DEFAULT_USERS = [
    ("admin@nyayavision.in", "Nyaya Admin", "Admin@2026!", "admin", "System Administration"),
    ("reviewer@nyayavision.in", "Legal Metrology Reviewer", "Reviewer@2026!", "reviewer", "Legal Compliance Review"),
    ("inspector@nyayavision.in", "Field Inspector", "Inspector@2026!", "inspector", "Field Enforcement"),
    ("viewer@nyayavision.in", "Compliance Observer", "Viewer@2026!", "viewer", "Audit & Oversight"),
]


async def seed_knowledge_base(db: AsyncIOMotorDatabase) -> None:
    """Idempotently seed official source docs, initial MVP Legal Metrology rules, settings, and default RBAC users."""
    now = datetime.now(timezone.utc)

    # 1. Seed default development RBAC users ONLY when explicitly opted-in outside production/staging
    allow_dev_seed = (
        bool(settings.ENABLE_DEV_USER_SEED)
        and settings.APP_ENV.strip().lower() not in {"production", "prod", "staging"}
    )
    if allow_dev_seed:
        for email, full_name, pwd, role, dept in DEFAULT_USERS:
            existing_user = await db.users.find_one({"email": email})
            if not existing_user:
                await db.users.insert_one({
                    "email": email,
                    "full_name": full_name,
                    "password_hash": hash_password(pwd),
                    "role": role,
                    "department": dept,
                    "is_active": True,
                    "created_at": now,
                    "last_login_at": None,
                })

    # 2. Seed system settings if missing (public self-registration disabled by default)
    if not await db.system_settings.find_one({"_id": "global"}):
        await db.system_settings.insert_one({
            "_id": "global",
            "allow_self_registration": False,
            "self_registration_role": "viewer",
            "max_image_size_mb": settings.MAX_IMAGE_SIZE_BYTES // (1024 * 1024),
            "ocr_low_confidence_threshold": settings.OCR_LOW_CONFIDENCE_THRESHOLD,
            "session_expire_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
            "updated_at": now,
            "updated_by": "system_seeder",
        })

    # 3. Seed official source documents manifest
    manifest_path = settings.KNOWLEDGE_BASE_DIR / "sources_manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for doc in manifest.get("documents", []):
            await db.source_documents.update_one(
                {"local_filename": doc["local_filename"]},
                {"$set": doc},
                upsert=True,
            )

    # 4. Seed initial MVP rules only if legal_rules collection is empty
    existing_rule_count = await db.legal_rules.count_documents({})
    if existing_rule_count == 0:
        mvp_path = settings.KNOWLEDGE_BASE_DIR / "mvp_rules_subset.json"
        if mvp_path.exists():
            mvp_data = json.loads(mvp_path.read_text(encoding="utf-8"))
            for rule in mvp_data.get("rules", []):
                rule_doc = {
                    **rule,
                    "version": rule.get("version", 1),
                    "updated_at": now,
                    "updated_by": "system_seeder",
                }
                await db.legal_rules.insert_one(dict(rule_doc))
                await db.rule_versions.insert_one({
                    "rule_id": rule_doc["rule_id"],
                    "version": rule_doc["version"],
                    "rule_snapshot": rule_doc,
                    "change_reason": f"Initial MVP seed ({mvp_data.get('rule_set_version', 'mvp-v1')})",
                    "changed_by": "system_seeder",
                    "changed_at": now,
                })
            await create_rule_set_snapshot(
                db,
                actor_email="system_seeder",
                reason=f"Initial MVP Legal Metrology KB Snapshot ({mvp_data.get('rule_set_version', 'mvp-v1')})",
            )
