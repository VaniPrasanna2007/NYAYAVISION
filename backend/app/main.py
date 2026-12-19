from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.v1 import admin, analytics, auth, evidence, inspections, ocr, products, reports, rules, sahayak
from app.core.config import settings
from app.core.database import close_mongo_connection, connect_to_mongo, get_database
from app.knowledge_base.seeder import seed_knowledge_base


@asynccontextmanager
async def lifespan(_: FastAPI):
    db = await connect_to_mongo()
    await seed_knowledge_base(db)
    yield
    await close_mongo_connection()


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

v1_router = APIRouter(prefix=settings.API_V1_PREFIX)
v1_router.include_router(auth.router)
v1_router.include_router(rules.router)
v1_router.include_router(inspections.router)
v1_router.include_router(ocr.router)
v1_router.include_router(evidence.router)
v1_router.include_router(products.router)
v1_router.include_router(analytics.router)
v1_router.include_router(admin.router)
v1_router.include_router(reports.router)
v1_router.include_router(sahayak.router)


@v1_router.get("/health", tags=["System"])
async def health(db: AsyncIOMotorDatabase = Depends(get_database)):
    await db.command("ping")
    rule_count = await db.legal_rules.count_documents({})
    source_count = await db.source_documents.count_documents({})
    return {
        "status": "ok",
        "database": "connected",
        "legal_rules_count": rule_count,
        "source_documents_count": source_count,
    }


app.include_router(v1_router)
