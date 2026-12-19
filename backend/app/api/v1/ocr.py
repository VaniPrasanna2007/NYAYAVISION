from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, require_roles
from app.core.database import get_database
from app.schemas.auth import UserPublic, UserRole
from app.schemas.ocr import DeclarationCorrectionRequest, ScanOCRResponse
from app.services import inspection_service, ocr_pipeline_service

router = APIRouter(prefix="/inspections", tags=["OCR & Declaration Extraction"])


@router.post("/{scan_id}/ocr", response_model=ScanOCRResponse)
async def trigger_ocr_extraction(
    scan_id: str,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ScanOCRResponse:
    await inspection_service.require_scan_access(db, scan_id, current_user)
    return await ocr_pipeline_service.run_ocr_and_extraction(db=db, scan_id=scan_id, actor_email=current_user.email)


@router.get("/{scan_id}/ocr", response_model=ScanOCRResponse)
async def get_ocr_results(
    scan_id: str,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ScanOCRResponse:
    await inspection_service.require_scan_access(db, scan_id, current_user)
    return await ocr_pipeline_service.get_scan_ocr(db=db, scan_id=scan_id)


@router.patch("/{scan_id}/declarations/correct", response_model=ScanOCRResponse)
async def correct_extracted_declarations(
    scan_id: str,
    payload: DeclarationCorrectionRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ScanOCRResponse:
    await inspection_service.require_scan_access(db, scan_id, current_user)
    return await ocr_pipeline_service.save_manual_corrections(
        db=db,
        scan_id=scan_id,
        payload=payload,
        actor_email=current_user.email,
    )
