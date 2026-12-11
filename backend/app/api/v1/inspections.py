import json
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import ValidationError

from app.api.deps import get_current_user, require_roles
from app.core.database import get_database
from app.schemas.auth import UserPublic, UserRole
from app.schemas.inspection import (
    InspectionListItem,
    InspectionNoteRequest,
    InspectionScanResponse,
    InspectionStatusEnum,
    InspectionTransitionRequest,
    PaginatedInspectionsResponse,
    ScanCreateMetadata,
)
from app.services import inspection_service, storage_service

router = APIRouter(prefix="/inspections", tags=["Product Scanning & Inspections"])


@router.post("/scan", response_model=InspectionScanResponse, status_code=status.HTTP_201_CREATED)
async def upload_and_scan_product(
    metadata_json: str = Form(...),
    files: List[UploadFile] = File(...),
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    try:
        raw_meta = json.loads(metadata_json)
        metadata = ScanCreateMetadata(**raw_meta)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Invalid metadata_json: {exc}")

    return await inspection_service.create_product_scan(
        db=db,
        metadata=metadata,
        files=files,
        actor_user=current_user,
    )


@router.get("", response_model=List[InspectionListItem])
async def list_scans(
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    include_test: bool = Query(default=False),
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> List[InspectionListItem]:
    return await inspection_service.list_inspections(db=db, search=search, limit=limit, include_test=include_test)


@router.get("/manage", response_model=PaginatedInspectionsResponse)
async def manage_inspections(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    inspection_status: Optional[str] = Query(default=None),
    issue_type: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    sort_by: Optional[str] = Query(default="created_at"),
    sort_dir: Optional[str] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    include_test: bool = Query(default=False),
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> PaginatedInspectionsResponse:
    return await inspection_service.list_inspections_paginated(
        db=db,
        search=search,
        category=category,
        inspection_status=inspection_status,
        issue_type=issue_type,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
        include_test=include_test,
    )


@router.get("/{scan_id}", response_model=InspectionScanResponse)
async def get_scan(
    scan_id: str,
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.get_inspection_by_scan_id(db=db, scan_id=scan_id)


@router.post("/{scan_id}/notes", response_model=InspectionScanResponse)
async def add_note(
    scan_id: str,
    payload: InspectionNoteRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.add_inspection_note(db=db, scan_id=scan_id, note_text=payload.text, actor_user=current_user)


@router.post("/{scan_id}/complete", response_model=InspectionScanResponse)
async def complete_inspection(
    scan_id: str,
    payload: InspectionTransitionRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.complete_inspection(db=db, scan_id=scan_id, reason=payload.reason, actor_user=current_user)


@router.post("/{scan_id}/reopen", response_model=InspectionScanResponse)
async def reopen_inspection(
    scan_id: str,
    payload: InspectionTransitionRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.reopen_inspection(db=db, scan_id=scan_id, reason=payload.reason, actor_user=current_user)


@router.post("/{scan_id}/approve", response_model=InspectionScanResponse)
async def approve_inspection(
    scan_id: str,
    payload: InspectionTransitionRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.approve_or_return_inspection(
        db=db, scan_id=scan_id, target_status=InspectionStatusEnum.APPROVED, reason=payload.reason, actor_user=current_user
    )


@router.post("/{scan_id}/return", response_model=InspectionScanResponse)
async def return_inspection(
    scan_id: str,
    payload: InspectionTransitionRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.approve_or_return_inspection(
        db=db, scan_id=scan_id, target_status=InspectionStatusEnum.RETURNED, reason=payload.reason, actor_user=current_user
    )


@router.get("/{scan_id}/audit-trail")
async def get_audit_trail(
    scan_id: str,
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await inspection_service.get_inspection_audit_trail(db=db, scan_id=scan_id)


@router.delete("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_scan(
    scan_id: str,
    current_user: UserPublic = Depends(require_roles([UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> None:
    await inspection_service.delete_inspection(db=db, scan_id=scan_id, actor_email=current_user.email)


@router.get("/{scan_id}/images/{image_id}/{variant}")
async def get_scan_image_variant(
    scan_id: str,
    image_id: str,
    variant: str,
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> FileResponse:
    if variant not in {"raw", "cropped", "preprocessed"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Variant must be raw, cropped, or preprocessed")

    scan = await inspection_service.get_inspection_by_scan_id(db=db, scan_id=scan_id)
    img_rec = next((img for img in scan.images if img.image_id == image_id), None)
    if img_rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Image '{image_id}' not found in scan '{scan_id}'")

    rel_map = {
        "raw": img_rec.raw_rel_path,
        "cropped": img_rec.cropped_rel_path,
        "preprocessed": img_rec.preprocessed_rel_path,
    }
    media_type = img_rec.mime_type if variant == "raw" else "image/png"
    target = storage_service.resolve_stored_path(rel_map[variant])
    return FileResponse(path=target, media_type=media_type)
