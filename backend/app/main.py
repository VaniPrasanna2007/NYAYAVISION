from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import PyMongoError

from app.api.v1 import admin, analytics, auth, consumer_reports, evidence, inspections, ocr, products, reports, rules, sahayak
from app.core.config import settings
from app.core.database import close_mongo_connection, connect_to_mongo, get_database
from app.knowledge_base.seeder import seed_knowledge_base
from app.services.llm_provider_service import get_llm_health_status, log_llm_startup_status
from app.services import paddle_bridge


@asynccontextmanager
async def lifespan(_: FastAPI):
    db = await connect_to_mongo()
    await seed_knowledge_base(db)
    log_llm_startup_status()
    paddle_bridge.warmup()
    try:
        yield
    finally:
        paddle_bridge.close()
        await close_mongo_connection()


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    lifespan=lifespan,
)


@app.exception_handler(PyMongoError)
async def pymongo_exception_handler(_request: Request, _exc: PyMongoError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Database service is temporarily unavailable. Please verify MongoDB is running."},
    )


@app.exception_handler(RuntimeError)
async def runtime_db_exception_handler(_request: Request, exc: RuntimeError) -> JSONResponse:
    if "mongodb" in str(exc).lower():
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Database connection is not initialized. Please try again shortly."},
        )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Unexpected server error occurred."},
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
v1_router.include_router(consumer_reports.router)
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
        "llm_provider": get_llm_health_status(),
    }


app.include_router(v1_router)
