import json
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import ValidationError

from app.api.deps import get_current_user, require_roles
from app.core.config import settings
from app.core.database import get_database
from app.core.rate_limit import rate_limit_dependency
from app.schemas.auth import UserPublic, UserRole
from app.schemas.inspection import (
    AssignReviewerRequest,
    InspectionListItem,
    InspectionNoteRequest,
    InspectionScanResponse,
    InspectionStatusEnum,
    InspectionTransitionRequest,
    PaginatedInspectionsResponse,
    ScanCreateMetadata,
    ScanMetadataUpdateRequest,
    ScanProgressResponse,
)
from app.schemas.live_pipeline import BatchCreateRequest, BatchRecordResponse, LiveScanInitResponse
from app.services import inspection_service, live_pipeline_service, storage_service

router = APIRouter(prefix="/inspections", tags=["Product Scanning & Inspections"])


@router.get("/r1-summary")
def r1_summary(current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN]))):
    from pathlib import Path
    from hashlib import sha256
    from app.services.r1_metrics import summarize
    folder = Path(__file__).resolve().parents[3] / "eval"
    try:
        raw = (folder / "r1_dataset_manifest.json").read_bytes()
        report = json.loads((folder / "r1_eval_report.json").read_bytes())
        if sha256(raw).hexdigest() != report.get("manifest_sha256"):
            return {"status": "NOT VERIFIED"}
        summary = summarize(json.loads(raw), report["products"])
        return summary if summary == report.get("summary") else {"status": "NOT VERIFIED"}
    except (OSError, ValueError, TypeError, KeyError):
        return {"status": "NOT VERIFIED"}


@router.post("/quality")
async def check_quality(file: UploadFile = File(...), side: str = Form(...),
                        current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
                        db: AsyncIOMotorDatabase = Depends(get_database)):
    import asyncio
    from datetime import datetime, timezone
    from app.core.config import settings
    from app.schemas.inspection import PackageSide
    from app.services.preprocessing_service import preprocess_package_image
    if side not in {s.value for s in PackageSide}:
        raise HTTPException(422, "Invalid package side")
    data = await file.read(settings.MAX_IMAGE_SIZE_BYTES + 1)

    def assess():
        digest, *_ = storage_service.validate_and_inspect_upload(data, file.filename)
        quality = preprocess_package_image(data)[2]
        return dict(status="RETAKE_REQUIRED" if quality.retake_required else "READY",
                    image_id=digest, side=side, issue=quality.quality_condition.value,
                    reason=quality.retake_reason, action=quality.retake_guidance)
    result = await asyncio.to_thread(assess)
    if result["status"] == "READY":
        from app.services import paddle_bridge
        await asyncio.to_thread(paddle_bridge.warmup)
    if result["status"] == "RETAKE_REQUIRED":
        await db.quality_attempts.insert_one({**result, "actor": current_user.email, "at": datetime.now(timezone.utc)})
    return result


@router.post(
    "/scan",
    response_model=InspectionScanResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("scan_upload", lambda: settings.RATE_LIMIT_SCAN_PER_MIN))],
)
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

    if current_user.role == UserRole.REVIEWER and not metadata.is_test_record:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reviewers cannot create new official inspections or upload inspection products.",
        )

    return await inspection_service.create_product_scan(
        db=db,
        metadata=metadata,
        files=files,
        actor_user=current_user,
    )


@router.post(
    "/live-scan/init",
    response_model=LiveScanInitResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("live_scan_init", lambda: settings.RATE_LIMIT_SCAN_PER_MIN))],
)
async def init_live_product_scan(
    metadata_json: str = Form(...),
    files: List[UploadFile] = File(...),
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> LiveScanInitResponse:
    try:
        raw_meta = json.loads(metadata_json)
        metadata = ScanCreateMetadata(**raw_meta)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Invalid metadata_json: {exc}")

    return await live_pipeline_service.init_live_scan(
        db=db,
        metadata=metadata,
        files=files,
        actor_user=current_user,
    )


@router.post("/{scan_id}/live-scan/stream")
async def stream_live_product_scan(
    scan_id: str,
    retry_failed_only: bool = Query(default=True),
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> StreamingResponse:
    await inspection_service.require_scan_access(db, scan_id, current_user)
    return StreamingResponse(
        live_pipeline_service.stream_live_pipeline(
            db=db,
            scan_id=scan_id,
            actor_user=current_user,
            retry_failed_only=retry_failed_only,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("", response_model=List[InspectionListItem])
async def list_scans(
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    include_test: bool = Query(default=False),
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> List[InspectionListItem]:
    return await inspection_service.list_inspections(
        db=db, search=search, limit=limit, include_test=include_test, actor_user=current_user
    )


@router.get("/categories")
async def list_inspection_categories(
    include_test: bool = Query(default=False),
    current_user: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> List[dict]:
    return await inspection_service.list_supported_categories(
        db=db, include_test=include_test, actor_user=current_user
    )


@router.get("/manage", response_model=PaginatedInspectionsResponse)
async def manage_inspections(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    inspection_status: Optional[str] = Query(default=None),
    issue_type: Optional[str] = Query(default=None),
    reviewer_scope: Optional[str] = Query(default=None),
    reviewer_assignment: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    date_field: Optional[str] = Query(default=None),
    sort_by: Optional[str] = Query(default=None),
    sort_dir: Optional[str] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    include_test: bool = Query(default=False),
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> PaginatedInspectionsResponse:
    return await inspection_service.list_inspections_paginated(
        db=db,
        search=search,
        category=category,
        inspection_status=inspection_status,
        issue_type=issue_type,
        reviewer_scope=reviewer_scope,
        reviewer_assignment=reviewer_assignment,
        date_from=date_from,
        date_to=date_to,
        date_field=date_field,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
        include_test=include_test,
        actor_user=current_user,
    )


@router.post("/batches", response_model=BatchRecordResponse, status_code=status.HTTP_201_CREATED)
async def create_batch_record(
    payload: BatchCreateRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> BatchRecordResponse:
    return await live_pipeline_service.create_batch(db=db, payload=payload, actor_user=current_user)


@router.get("/batches", response_model=List[BatchRecordResponse])
async def list_batch_records(
    limit: int = Query(default=20, ge=1, le=100),
    include_sample: bool = Query(default=True),
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> List[BatchRecordResponse]:
    return await live_pipeline_service.list_batches(
        db=db, actor_user=current_user, limit=limit, include_sample=include_sample
    )


@router.get("/batches/{batch_id}", response_model=BatchRecordResponse)
async def get_batch_record(
    batch_id: str,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> BatchRecordResponse:
    return await live_pipeline_service.get_batch_by_id(db=db, batch_id=batch_id, actor_user=current_user)


@router.post("/batches/{batch_id}/start", response_model=BatchRecordResponse)
async def start_batch_processing(
    batch_id: str,
    retry_failed_only: bool = Query(default=True),
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> BatchRecordResponse:
    return await live_pipeline_service.start_batch_background(
        db=db, batch_id=batch_id, actor_user=current_user, retry_failed_only=retry_failed_only
    )


@router.get("/{scan_id}/progress", response_model=ScanProgressResponse)
async def get_scan_progress(
    scan_id: str,
    current_user: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ScanProgressResponse:
    return await inspection_service.get_scan_progress(db=db, scan_id=scan_id, actor_user=current_user)


@router.patch("/{scan_id}/metadata", response_model=InspectionScanResponse)
async def update_scan_metadata(
    scan_id: str,
    payload: ScanMetadataUpdateRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.update_scan_metadata(
        db=db, scan_id=scan_id, payload=payload, actor_user=current_user
    )


@router.get("/{scan_id}", response_model=InspectionScanResponse)
async def get_scan(
    scan_id: str,
    current_user: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.get_inspection_by_scan_id(db=db, scan_id=scan_id, actor_user=current_user)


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
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.complete_inspection(db=db, scan_id=scan_id, reason=payload.reason, actor_user=current_user)


@router.post("/{scan_id}/resubmit", response_model=InspectionScanResponse)
async def resubmit_inspection(
    scan_id: str,
    payload: InspectionTransitionRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.resubmit_inspection(db=db, scan_id=scan_id, reason=payload.reason, actor_user=current_user)


@router.post("/{scan_id}/reopen", response_model=InspectionScanResponse)
async def reopen_inspection(
    scan_id: str,
    payload: InspectionTransitionRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.reopen_inspection(db=db, scan_id=scan_id, reason=payload.reason, actor_user=current_user)


@router.post("/{scan_id}/claim", response_model=InspectionScanResponse)
async def claim_inspection(
    scan_id: str,
    current_user: UserPublic = Depends(require_roles([UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.claim_inspection_for_review(db=db, scan_id=scan_id, actor_user=current_user)


@router.post("/{scan_id}/assign-reviewer", response_model=InspectionScanResponse)
async def assign_reviewer(
    scan_id: str,
    payload: AssignReviewerRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> InspectionScanResponse:
    return await inspection_service.assign_reviewer_to_inspection(
        db=db,
        scan_id=scan_id,
        reviewer_email=payload.reviewer_email,
        actor_user=current_user,
    )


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
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await inspection_service.get_inspection_audit_trail(db=db, scan_id=scan_id, actor_user=current_user)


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
    current_user: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> FileResponse:
    if variant not in {"raw", "cropped", "preprocessed"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Variant must be raw, cropped, or preprocessed")

    scan = await inspection_service.get_inspection_by_scan_id(db=db, scan_id=scan_id, actor_user=current_user)
    img_rec = next((img for img in scan.images if img.image_id == image_id), None)
    if img_rec is not None:
        rel_map = {
            "raw": img_rec.raw_rel_path,
            "cropped": img_rec.cropped_rel_path,
            "preprocessed": img_rec.preprocessed_rel_path,
        }
        media_type = img_rec.mime_type if variant == "raw" else "image/png"
        target = storage_service.resolve_stored_path(rel_map[variant])
        return FileResponse(path=target, media_type=media_type)

    if variant == "raw":
        raw_doc = await db.inspections.find_one({"scan_id": scan_id}, {"live_staged_sides": 1})
        staged = next((s for s in (raw_doc or {}).get("live_staged_sides", []) if s.get("image_id") == image_id), None)
        if staged:
            target = storage_service.resolve_stored_path(staged["raw_rel_path"])
            return FileResponse(path=target, media_type=staged.get("mime_type", "image/png"))

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Image '{image_id}' not found in scan '{scan_id}'")
