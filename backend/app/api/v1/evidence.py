from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, require_roles
from app.core.database import get_database
from app.schemas.auth import UserPublic, UserRole
from app.schemas.evidence import (
    EvidenceWorkspaceResponse,
    FindingStatusUpdateRequest,
    InspectorCommentCreateRequest,
)
from app.services import evidence_service, inspection_service

router = APIRouter(prefix="/inspections", tags=["Evidence Viewer & Review"])


@router.post("/{scan_id}/evaluate", response_model=EvidenceWorkspaceResponse)
async def evaluate_evidence(
    scan_id: str,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> EvidenceWorkspaceResponse:
    await inspection_service.require_scan_access(db, scan_id, current_user)
    return await evidence_service.evaluate_scan_evidence(
        db=db,
        scan_id=scan_id,
        actor_email=current_user.email,
        actor_role=current_user.role.value,
    )


@router.get("/{scan_id}/evidence", response_model=EvidenceWorkspaceResponse)
async def get_evidence(
    scan_id: str,
    current_user: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> EvidenceWorkspaceResponse:
    await inspection_service.require_scan_access(db, scan_id, current_user)
    return await evidence_service.get_evidence_workspace(db=db, scan_id=scan_id)


@router.patch("/{scan_id}/findings/{finding_id}", response_model=EvidenceWorkspaceResponse)
async def update_finding_status(
    scan_id: str,
    finding_id: str,
    payload: FindingStatusUpdateRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> EvidenceWorkspaceResponse:
    await inspection_service.require_scan_access(db, scan_id, current_user)
    return await evidence_service.update_finding_manual_status(
        db=db,
        scan_id=scan_id,
        finding_id=finding_id,
        payload=payload,
        actor_email=current_user.email,
        actor_role=current_user.role.value,
    )


@router.post("/{scan_id}/comments", response_model=EvidenceWorkspaceResponse)
async def post_inspector_comment(
    scan_id: str,
    payload: InspectorCommentCreateRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> EvidenceWorkspaceResponse:
    await inspection_service.require_scan_access(db, scan_id, current_user)
    return await evidence_service.add_inspector_comment(
        db=db,
        scan_id=scan_id,
        payload=payload,
        actor_email=current_user.email,
        actor_role=current_user.role.value,
    )
