"""Idempotent Legal Metrology Knowledge Base seeding & verification CLI."""
import argparse
import asyncio
from datetime import datetime, timezone
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.core.database import close_mongo_connection, connect_to_mongo
from app.knowledge_base.seeder import seed_knowledge_base
from app.services.rule_kb_service import create_rule_set_snapshot


async def run_seed(force_sync: bool = False) -> None:
    db = await connect_to_mongo()
    try:
        await db.command("ping")
        await seed_knowledge_base(db)

        if force_sync:
            now = datetime.now(timezone.utc)
            mvp_path = settings.KNOWLEDGE_BASE_DIR / "mvp_rules_subset.json"
            mvp_data = json.loads(mvp_path.read_text(encoding="utf-8"))
            added = 0
            for rule in mvp_data.get("rules", []):
                existing = await db.legal_rules.find_one({"rule_id": rule["rule_id"]})
                if not existing:
                    rule_doc = {
                        **rule,
                        "version": rule.get("version", 1),
                        "updated_at": now,
                        "updated_by": "seed_rules_cli",
                    }
                    await db.legal_rules.insert_one(dict(rule_doc))
                    await db.rule_versions.update_one(
                        {"rule_id": rule_doc["rule_id"], "version": rule_doc["version"]},
                        {
                            "$setOnInsert": {
                                "rule_id": rule_doc["rule_id"],
                                "version": rule_doc["version"],
                                "rule_snapshot": rule_doc,
                                "change_reason": "Synced missing baseline rule via seed_rules.py",
                                "changed_by": "seed_rules_cli",
                                "changed_at": now,
                            }
                        },
                        upsert=True,
                    )
                    added += 1
            if added > 0:
                snap = await create_rule_set_snapshot(
                    db,
                    actor_email="seed_rules_cli",
                    reason=f"Added {added} missing baseline rules via seed_rules.py --force",
                )
                print(f"[OK] Added {added} missing baseline rules and created snapshot {snap['snapshot_id']}.")
            else:
                print("[OK] All baseline rules already present in MongoDB; existing versions preserved.")

        rules_cnt = await db.legal_rules.count_documents({})
        docs_cnt = await db.source_documents.count_documents({})
        snaps = await db.rule_set_snapshots.find({}, {"_id": 0, "snapshot_id": 1}).sort("created_at", -1).limit(1).to_list(1)
        latest_snap = snaps[0]["snapshot_id"] if snaps else "none"
        print(f"[NYAYA VISION] Knowledge Base ready: {rules_cnt} rules, {docs_cnt} source PDFs, latest snapshot={latest_snap}")
    finally:
        await close_mongo_connection()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed NYAYA VISION Legal Metrology Knowledge Base")
    parser.add_argument("--force", action="store_true", help="Insert any missing rules from mvp_rules_subset.json without altering modified rules")
    args = parser.parse_args()
    asyncio.run(run_seed(force_sync=args.force))
