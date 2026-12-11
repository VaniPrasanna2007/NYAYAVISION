from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, require_roles
from app.core.config import settings
from app.core.database import get_database
from app.schemas.auth import UserPublic, UserRole
from app.schemas.rule import (
    LegalRuleCreate,
    LegalRuleResponse,
    LegalRuleUpdate,
    RuleSetSnapshotSummary,
    RuleVersionRecord,
    SourceDocumentResponse,
)
from app.services import rule_kb_service

router = APIRouter(prefix="/rules", tags=["Legal Metrology Knowledge Base"])


@router.get("", response_model=List[LegalRuleResponse])
async def get_rules(
    search: Optional[str] = Query(default=None),
    verification_status: Optional[str] = Query(default=None),
    requirement_type: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    only_effective: Optional[bool] = Query(default=None),
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> List[LegalRuleResponse]:
    return await rule_kb_service.list_rules(
        db,
        search=search,
        verification_status=verification_status,
        requirement_type=requirement_type,
        category=category,
        only_effective=only_effective,
    )


@router.get("/sources", response_model=List[SourceDocumentResponse])
async def get_source_documents(
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> List[SourceDocumentResponse]:
    docs = await db.source_documents.find({}, {"_id": 0}).sort("local_filename", 1).to_list(length=100)
    return [SourceDocumentResponse(**d) for d in docs]


@router.get("/sources/download/{filename}")
async def download_source_pdf(
    filename: str,
    _: UserPublic = Depends(get_current_user),
) -> FileResponse:
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename")
    target = (settings.SOURCES_DIR / filename).resolve()
    if not target.is_relative_to(settings.SOURCES_DIR.resolve()) or not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source document not found")
    return FileResponse(path=target, media_type="application/pdf", filename=filename)


@router.get("/snapshots", response_model=List[RuleSetSnapshotSummary])
async def get_snapshots(
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> List[RuleSetSnapshotSummary]:
    return await rule_kb_service.list_rule_snapshots(db)


@router.get("/snapshots/{snapshot_id}")
async def get_snapshot_detail(
    snapshot_id: str,
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    rules = await rule_kb_service.get_rules_for_snapshot(db, snapshot_id)
    return {"snapshot_id": snapshot_id, "rule_count": len(rules), "rules": rules}


@router.get("/{rule_id}", response_model=LegalRuleResponse)
async def get_rule(
    rule_id: str,
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> LegalRuleResponse:
    return await rule_kb_service.get_rule_by_id(db, rule_id)


@router.get("/{rule_id}/versions", response_model=List[RuleVersionRecord])
async def get_rule_versions(
    rule_id: str,
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> List[RuleVersionRecord]:
    return await rule_kb_service.get_rule_version_history(db, rule_id)


@router.post("", response_model=LegalRuleResponse, status_code=status.HTTP_201_CREATED)
async def create_rule(
    payload: LegalRuleCreate,
    current_user: UserPublic = Depends(require_roles([UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> LegalRuleResponse:
    return await rule_kb_service.create_rule(db, payload, actor_email=current_user.email)


@router.patch("/{rule_id}", response_model=LegalRuleResponse)
async def update_rule(
    rule_id: str,
    payload: LegalRuleUpdate,
    current_user: UserPublic = Depends(require_roles([UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> LegalRuleResponse:
    return await rule_kb_service.update_rule(db, rule_id, payload, actor_email=current_user.email)
