from typing import Optional
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

from app.core.config import settings


class MongoDB:
    client: Optional[AsyncIOMotorClient] = None
    db: Optional[AsyncIOMotorDatabase] = None


db_state = MongoDB()


async def connect_to_mongo() -> AsyncIOMotorDatabase:
    db_state.client = AsyncIOMotorClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
    )
    db_state.db = db_state.client[settings.MONGODB_DB]
    await ensure_indexes(db_state.db)
    return db_state.db


async def close_mongo_connection() -> None:
    if db_state.client is not None:
        db_state.client.close()
        db_state.client = None
        db_state.db = None


def get_database() -> AsyncIOMotorDatabase:
    if db_state.db is None:
        raise RuntimeError("MongoDB connection is not initialized.")
    return db_state.db


async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    await db.users.create_index([("email", ASCENDING)], unique=True)
    await db.source_documents.create_index([("local_filename", ASCENDING)], unique=True)
    await db.legal_rules.create_index([("rule_id", ASCENDING)], unique=True)
    await db.legal_rules.create_index([("verification_status", ASCENDING), ("is_active", ASCENDING)])
    await db.legal_rules.create_index([("effective_from_date", ASCENDING), ("effective_until_date", ASCENDING)])
    await db.rule_versions.create_index([("rule_id", ASCENDING), ("version", DESCENDING)], unique=True)
    await db.rule_set_snapshots.create_index([("snapshot_id", ASCENDING)], unique=True)
    await db.rule_set_snapshots.create_index([("created_at", DESCENDING)])
    existing_insp_indexes = await db.inspections.index_information()
    if "inspection_code_1" in existing_insp_indexes:
        await db.inspections.drop_index("inspection_code_1")
    await db.inspections.create_index([("scan_id", ASCENDING)], unique=True)
    await db.inspections.create_index([("inspection_id", ASCENDING)], unique=True, sparse=True)
    await db.inspections.create_index([("product_id", ASCENDING)])
    await db.inspections.create_index([("inspection_status", ASCENDING)])
    await db.inspections.create_index([("created_at", DESCENDING)])
    await db.inspections.create_index([("images.sha256", ASCENDING)])
    await db.inspections.create_index([("rule_set_snapshot_id", ASCENDING)])
    await db.products.create_index([("product_id", ASCENDING)], unique=True)
    await db.products.create_index([("product_name", ASCENDING), ("brand", ASCENDING), ("category", ASCENDING)])
    await db.revoked_tokens.create_index([("jti", ASCENDING)], unique=True)
    await db.revoked_tokens.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)
    await db.audit_logs.create_index([("timestamp", DESCENDING)])
    await db.sahayak_conversations.create_index([("chat_id", ASCENDING)], unique=True)
    await db.sahayak_conversations.create_index([("user_email", ASCENDING), ("updated_at", DESCENDING)])
    await db.consumer_reports.create_index([("report_id", ASCENDING)], unique=True)
    await db.consumer_reports.create_index([("submitted_by", ASCENDING), ("created_at", DESCENDING)])
    await db.consumer_reports.create_index([("status", ASCENDING), ("created_at", DESCENDING)])
