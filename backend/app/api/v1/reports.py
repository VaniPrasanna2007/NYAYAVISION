from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, require_roles
from app.core.database import get_database
from app.schemas.auth import UserPublic, UserRole
from app.schemas.report import (
    GeneratedReportRecord,
    ReportGenerateRequest,
    ScanReportsOverviewResponse,
)
from app.services import report_service

router = APIRouter(prefix="/reports", tags=["Compliance Reports (PDF & DOCX)"])


@router.get("/{scan_id}", response_model=ScanReportsOverviewResponse)
async def get_scan_reports(
    scan_id: str,
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ScanReportsOverviewResponse:
    return await report_service.list_scan_reports(db, scan_id)


@router.post("/{scan_id}/generate", response_model=GeneratedReportRecord)
async def generate_report(
    scan_id: str,
    payload: ReportGenerateRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> GeneratedReportRecord:
    return await report_service.generate_compliance_report(db, scan_id, payload, current_user)


@router.post("/{scan_id}/attachments", response_model=ScanReportsOverviewResponse)
async def attach_supporting_photo(
    scan_id: str,
    caption: str = Form(..., min_length=2, max_length=300),
    file: UploadFile = File(...),
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ScanReportsOverviewResponse:
    return await report_service.attach_supporting_photograph(db, scan_id, file, caption, current_user)


@router.get("/{scan_id}/{report_id}/download")
async def download_report(
    scan_id: str,
    report_id: str,
    format: str = Query(default="pdf", pattern="^(pdf|docx)$"),
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> FileResponse:
    path, media_type, filename = await report_service.resolve_report_file(db, scan_id, report_id, format)
    return FileResponse(path=path, media_type=media_type, filename=filename)
