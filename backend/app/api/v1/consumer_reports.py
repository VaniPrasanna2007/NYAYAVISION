import json
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import ValidationError

from app.api.deps import get_current_user, require_roles
from app.core.config import settings
from app.core.database import get_database
from app.core.rate_limit import rate_limit_dependency
from app.schemas.auth import UserPublic, UserRole
from app.schemas.consumer_report import (
    ConsumerReportResponse,
    ConsumerReportStatusUpdateRequest,
)
from app.schemas.inspection import LocationCapture
from app.services import consumer_report_service, storage_service

router = APIRouter(prefix="/consumer-reports", tags=["Consumer Suspicious Product Reporting"])


@router.post(
    "",
    response_model=ConsumerReportResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("consumer_report", lambda: settings.RATE_LIMIT_CONSUMER_PER_MIN))],
)
async def submit_consumer_report(
    product_name: str = Form(..., min_length=2, max_length=200),
    brand: Optional[str] = Form(default=None, max_length=120),
    category: Optional[str] = Form(default="biscuits_bakery", max_length=80),
    purchase_location: Optional[str] = Form(default=None, max_length=240),
    purchase_date: Optional[str] = Form(default=None, max_length=40),
    price_paid: Optional[float] = Form(default=None, ge=0.0, le=1000000.0),
    mrp_printed: Optional[float] = Form(default=None, ge=0.0, le=1000000.0),
    issue_type: str = Form(default="suspected_labeling_issue", max_length=64),
    issue_description: str = Form(..., min_length=10, max_length=2000),
    location_json: Optional[str] = Form(default=None),
    is_test_record: bool = Form(default=False),
    files: List[UploadFile] = File(...),
    current_user: UserPublic = Depends(require_roles([UserRole.CONSUMER, UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ConsumerReportResponse:
    loc_obj: Optional[LocationCapture] = None
    if location_json and location_json.strip():
        try:
            loc_obj = LocationCapture(**json.loads(location_json))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Invalid location_json: {exc}")

    return await consumer_report_service.create_consumer_report(
        db=db,
        product_name=product_name,
        brand=brand,
        category=category,
        purchase_location=purchase_location,
        purchase_date=purchase_date,
        price_paid=price_paid,
        mrp_printed=mrp_printed,
        issue_type=issue_type,
        issue_description=issue_description,
        location=loc_obj,
        files=files,
        actor_user=current_user,
        is_test_record=is_test_record,
    )


@router.get("", response_model=List[ConsumerReportResponse])
async def list_consumer_reports(
    status_filter: Optional[str] = Query(default=None),
    include_test: bool = Query(default=False),
    current_user: UserPublic = Depends(require_roles([UserRole.CONSUMER, UserRole.VIEWER, UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> List[ConsumerReportResponse]:
    return await consumer_report_service.list_consumer_reports(
        db=db,
        actor_user=current_user,
        status_filter=status_filter,
        include_test=include_test,
    )


@router.get("/{report_id}", response_model=ConsumerReportResponse)
async def get_consumer_report_detail(
    report_id: str,
    current_user: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ConsumerReportResponse:
    if current_user.role == UserRole.REVIEWER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Reviewers do not triage raw consumer reports directly.")
    return await consumer_report_service.get_consumer_report(db=db, report_id=report_id, actor_user=current_user)


@router.get("/{report_id}/images/{image_id}")
async def get_consumer_report_image(
    report_id: str,
    image_id: str,
    current_user: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> FileResponse:
    if current_user.role == UserRole.REVIEWER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to view consumer report images.")
    report = await consumer_report_service.get_consumer_report(db=db, report_id=report_id, actor_user=current_user)
    img = next((m for m in report.images if m.image_id == image_id), None)
    if not img:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report image not found")
    target = storage_service.resolve_stored_path(img.rel_path)
    return FileResponse(path=target, media_type=img.mime_type)


@router.patch("/{report_id}/status", response_model=ConsumerReportResponse)
async def update_consumer_report_status(
    report_id: str,
    payload: ConsumerReportStatusUpdateRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ConsumerReportResponse:
    return await consumer_report_service.update_consumer_report_status(
        db=db,
        report_id=report_id,
        payload=payload,
        actor_user=current_user,
    )
