from datetime import datetime, timezone
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.categories import normalize_active_food_category
from app.core.config import settings
from app.schemas.auth import UserPublic, UserRole
from app.schemas.consumer_report import (
    ConsumerReportImageItem,
    ConsumerReportResponse,
    ConsumerReportStatus,
    ConsumerReportStatusUpdateRequest,
)
from app.schemas.inspection import LocationCapture
from app.services import storage_service


def _generate_report_ref() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    suffix = uuid.uuid4().hex[:6].upper()
    rid = f"CR-{now.strftime('%Y%m%d')}-{suffix}"
    return rid, rid


def _consumer_report_dir(report_id: str) -> Path:
    base = (settings.STORAGE_ROOT / "consumer_reports" / report_id).resolve()
    root = (settings.STORAGE_ROOT / "consumer_reports").resolve()
    if not base.is_relative_to(root):
        raise ValueError("Invalid consumer report storage path")
    base.mkdir(parents=True, exist_ok=True)
    return base


def _ensure_report_access(doc: Dict[str, Any], actor_user: UserPublic) -> None:
    if actor_user.role in (UserRole.ADMIN, UserRole.INSPECTOR):
        return
    owner = str(doc.get("submitted_by") or "").strip().lower()
    if owner != actor_user.email.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you can only view your own submitted suspicious-product reports.",
        )


async def create_consumer_report(
    db: AsyncIOMotorDatabase,
    *,
    product_name: str,
    brand: Optional[str],
    category: Optional[str],
    purchase_location: Optional[str],
    purchase_date: Optional[str],
    price_paid: Optional[float],
    mrp_printed: Optional[float],
    issue_type: str,
    issue_description: str,
    location: Optional[LocationCapture],
    files: List[UploadFile],
    actor_user: UserPublic,
    is_test_record: bool = False,
) -> ConsumerReportResponse:
    if not files or len(files) > 4:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please attach between 1 and 4 product photographs.",
        )

    clean_name = (product_name or "").strip()
    clean_desc = (issue_description or "").strip()
    if len(clean_name) < 2:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Product name is required (min 2 chars).")
    if len(clean_desc) < 10:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Issue description must be at least 10 characters.")

    report_id, ref_code = _generate_report_ref()
    target_dir = _consumer_report_dir(report_id)
    saved_images: List[ConsumerReportImageItem] = []

    try:
        for upload in files:
            raw_bytes = await upload.read(settings.MAX_IMAGE_SIZE_BYTES + 1)
            sha256, mime_type, ext, width, height, safe_name = storage_service.validate_and_inspect_upload(
                raw_bytes, upload.filename or "evidence.jpg"
            )
            img_id = f"CRIMG-{uuid.uuid4().hex[:8].upper()}"
            rel_path = storage_service.save_bytes_confined(target_dir / f"{img_id}{ext}", raw_bytes)
            saved_images.append(
                ConsumerReportImageItem(
                    image_id=img_id,
                    original_filename=safe_name,
                    mime_type=mime_type,
                    file_size_bytes=len(raw_bytes),
                    sha256=sha256,
                    width_px=width,
                    height_px=height,
                    rel_path=rel_path,
                )
            )
    except Exception:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise

    now = datetime.now(timezone.utc)
    norm_cat = normalize_active_food_category(category)
    doc: Dict[str, Any] = {
        "report_id": report_id,
        "reference_code": ref_code,
        "product_name": clean_name,
        "brand": brand.strip() if brand and brand.strip() else None,
        "category": norm_cat,
        "purchase_location": purchase_location.strip() if purchase_location and purchase_location.strip() else None,
        "purchase_date": purchase_date.strip() if purchase_date and purchase_date.strip() else None,
        "price_paid": price_paid,
        "mrp_printed": mrp_printed,
        "issue_type": (issue_type or "suspected_labeling_issue").strip()[:64],
        "issue_description": clean_desc,
        "location": location.model_dump(mode="json") if location else None,
        "images": [im.model_dump(mode="json") for im in saved_images],
        "status": ConsumerReportStatus.SUBMITTED.value,
        "review_note": None,
        "reviewed_by": None,
        "reviewed_at": None,
        "linked_scan_id": None,
        "submitted_by": actor_user.email,
        "submitted_by_name": actor_user.full_name,
        "is_test_record": is_test_record,
        "created_at": now,
        "updated_at": now,
    }
    await db.consumer_reports.insert_one(dict(doc))
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "actor_role": actor_user.role.value,
        "action": "CONSUMER_REPORT_SUBMITTED",
        "resource_type": "consumer_report",
        "resource_id": report_id,
        "details": {"reference_code": ref_code, "product_name": clean_name, "image_count": len(saved_images)},
        "timestamp": now,
    })
    return ConsumerReportResponse(**doc)


async def list_consumer_reports(
    db: AsyncIOMotorDatabase,
    actor_user: UserPublic,
    status_filter: Optional[str] = None,
    include_test: bool = False,
) -> List[ConsumerReportResponse]:
    query: Dict[str, Any] = {}
    if not include_test:
        query["is_test_record"] = {"$ne": True}
    if actor_user.role in (UserRole.CONSUMER, UserRole.VIEWER):
        query["submitted_by"] = actor_user.email
    elif actor_user.role not in (UserRole.INSPECTOR, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Role not authorized to list consumer reports.")

    if status_filter and status_filter.strip():
        query["status"] = status_filter.strip().upper()

    docs = await db.consumer_reports.find(query, {"_id": 0}).sort("created_at", -1).to_list(length=200)
    return [ConsumerReportResponse(**d) for d in docs]


async def get_consumer_report(
    db: AsyncIOMotorDatabase,
    report_id: str,
    actor_user: UserPublic,
) -> ConsumerReportResponse:
    doc = await db.consumer_reports.find_one({"report_id": report_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Consumer report '{report_id}' not found.")
    _ensure_report_access(doc, actor_user)
    return ConsumerReportResponse(**doc)


async def update_consumer_report_status(
    db: AsyncIOMotorDatabase,
    report_id: str,
    payload: ConsumerReportStatusUpdateRequest,
    actor_user: UserPublic,
) -> ConsumerReportResponse:
    doc = await db.consumer_reports.find_one({"report_id": report_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Consumer report '{report_id}' not found.")

    now = datetime.now(timezone.utc)
    updates: Dict[str, Any] = {
        "status": payload.status.value,
        "reviewed_by": actor_user.email,
        "reviewed_at": now,
        "updated_at": now,
    }
    if payload.review_note is not None:
        updates["review_note"] = payload.review_note.strip() or None
    if payload.linked_scan_id is not None:
        updates["linked_scan_id"] = payload.linked_scan_id.strip() or None

    await db.consumer_reports.update_one({"report_id": report_id}, {"$set": updates})
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "actor_role": actor_user.role.value,
        "action": "CONSUMER_REPORT_STATUS_UPDATED",
        "resource_type": "consumer_report",
        "resource_id": report_id,
        "details": {"status": payload.status.value, "linked_scan_id": updates.get("linked_scan_id")},
        "timestamp": now,
    })
    updated = await db.consumer_reports.find_one({"report_id": report_id}, {"_id": 0})
    return ConsumerReportResponse(**updated)  # type: ignore[arg-type]


async def delete_consumer_report(
    db: AsyncIOMotorDatabase,
    report_id: str,
) -> None:
    await db.consumer_reports.delete_one({"report_id": report_id})
    target_dir = (settings.STORAGE_ROOT / "consumer_reports" / report_id).resolve()
    root = (settings.STORAGE_ROOT / "consumer_reports").resolve()
    if target_dir.is_relative_to(root) and target_dir.exists():
        shutil.rmtree(target_dir, ignore_errors=True)
