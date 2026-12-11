"""Standalone MongoDB initialization, index creation, storage setup, and OCR dependency check."""
import asyncio
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.core.database import close_mongo_connection, connect_to_mongo
from app.knowledge_base.seeder import seed_knowledge_base


async def init_database() -> None:
    print(f"[NYAYA VISION] Initializing MongoDB '{settings.MONGODB_DB}' at {settings.MONGODB_URI} ...")
    try:
        db = await connect_to_mongo()
        await db.command("ping")
    except Exception as exc:
        print(f"[ERROR] Could not connect to MongoDB at {settings.MONGODB_URI}: {exc}")
        print("Ensure MongoDB Community Edition is installed and running locally on port 27017.")
        raise SystemExit(1)

    settings.STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    (settings.STORAGE_ROOT / "inspections").mkdir(parents=True, exist_ok=True)
    await seed_knowledge_base(db)

    users_cnt = await db.users.count_documents({})
    rules_cnt = await db.legal_rules.count_documents({})
    src_cnt = await db.source_documents.count_documents({})
    snaps_cnt = await db.rule_set_snapshots.count_documents({})
    insp_cnt = await db.inspections.count_documents({})

    # Verify offline OCR runtime availability
    ocr_backend = "none"
    try:
        import rapidocr_onnxruntime  # noqa: F401
        ocr_backend = "rapidocr-onnxruntime (local ONNX)"
    except Exception:
        pass

    print(f"[OK] MongoDB indexes & collections ready.")
    print(f"     STORAGE_ROOT     : {settings.STORAGE_ROOT.resolve()}")
    print(f"     RBAC Users       : {users_cnt}")
    print(f"     Source Documents : {src_cnt}")
    print(f"     Legal Rules      : {rules_cnt}")
    print(f"     Rule Snapshots   : {snaps_cnt}")
    print(f"     Inspections      : {insp_cnt}")
    print(f"     Offline OCR      : {ocr_backend}")
    await close_mongo_connection()


if __name__ == "__main__":
    asyncio.run(init_database())
