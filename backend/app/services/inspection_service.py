from datetime import datetime, time, timezone
import math
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import settings
from app.schemas.auth import UserPublic, UserRole
from app.schemas.inspection import (
    InspectionListItem,
    InspectionNoteItem,
    InspectionScanResponse,
    InspectionStatusEnum,
    InspectorInfo,
    PaginatedInspectionsResponse,
    ReadabilityStatus,
    ScanCreateMetadata,
    ScanImageRecord,
)
from app.services import product_service, rule_kb_service, storage_service
from app.services.preprocessing_service import preprocess_package_image


def _generate_scan_id() -> str:
    now = datetime.now(timezone.utc)
    return f"NYV-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _generate_inspection_id() -> str:
    now = datetime.now(timezone.utc)
    return f"INSP-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


async def create_product_scan(
    db: AsyncIOMotorDatabase,
    metadata: ScanCreateMetadata,
    files: List[UploadFile],
    actor_user: UserPublic,
) -> InspectionScanResponse:
    actor_email = actor_user.email
    if len(files) == 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="At least one product image is required.")
    if len(files) > settings.MAX_IMAGES_PER_SCAN:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Maximum {settings.MAX_IMAGES_PER_SCAN} images allowed per scan.",
        )
    if len(files) != len(metadata.assignments):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Number of uploaded image files must match package side assignments.",
        )

    assigned_sides = [a.side for a in metadata.assignments]
    if len(set(assigned_sides)) != len(assigned_sides):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Each uploaded image in a scan must be assigned to a distinct package side (front, back, left, right, top, bottom).",
        )

    scan_id = _generate_scan_id()
    inspection_id = _generate_inspection_id()
    seen_hashes_in_scan: Dict[str, str] = {}
    validated_uploads: List[Dict[str, Any]] = []
    duplicate_warnings: List[str] = []

    for upload, assignment in zip(files, metadata.assignments):
        raw_bytes = await upload.read()
        sha256, mime_type, canonical_ext, width, height, safe_name = storage_service.validate_and_inspect_upload(
            raw_bytes, upload.filename or "image.jpg"
        )

        if sha256 in seen_hashes_in_scan:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Duplicate image detected within this submission: '{safe_name}' ({assignment.side.value}) "
                    f"is byte-identical to '{seen_hashes_in_scan[sha256]}'."
                ),
            )
        seen_hashes_in_scan[sha256] = safe_name

        prior_scan = await db.inspections.find_one(
            {"images.sha256": sha256},
            {"scan_id": 1, "created_at": 1},
        )
        if prior_scan:
            if not metadata.allow_duplicate_across_scans:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Duplicate image '{safe_name}' was already uploaded in scan {prior_scan['scan_id']}. "
                        f"Enable 'Allow re-scan of previously uploaded image' if intentional."
                    ),
                )
            duplicate_warnings.append(
                f"Image '{safe_name}' ({assignment.side.value}) matches previous scan {prior_scan['scan_id']}."
            )

        validated_uploads.append({
            "raw_bytes": raw_bytes,
            "sha256": sha256,
            "mime_type": mime_type,
            "canonical_ext": canonical_ext,
            "safe_name": safe_name,
            "assignment": assignment,
        })

    product_id = await product_service.find_or_create_product_for_scan(
        db=db,
        product_name=metadata.product_context.product_name,
        brand=metadata.product_context.brand,
        category=metadata.product_context.category,
        actor_email=actor_email,
        explicit_product_id=metadata.product_id,
        is_test_record=metadata.is_test_record,
    )

    dirs = storage_service.get_scan_dirs(scan_id)
    image_records: List[ScanImageRecord] = []

    try:
        for item in validated_uploads:
            image_id = f"IMG-{uuid.uuid4().hex[:8].upper()}"
            assignment = item["assignment"]
            raw_bytes: bytes = item["raw_bytes"]

            cropped_png, preprocessed_png, quality, geometry = preprocess_package_image(
                raw_bytes=raw_bytes,
                crop=assignment.crop,
            )

            raw_rel = storage_service.save_bytes_confined(
                dirs["raw"] / f"{image_id}_{assignment.side.value}{item['canonical_ext']}",
                raw_bytes,
            )
            cropped_rel = storage_service.save_bytes_confined(
                dirs["cropped"] / f"{image_id}_{assignment.side.value}_crop.png",
                cropped_png,
            )
            preproc_rel = storage_service.save_bytes_confined(
                dirs["preprocessed"] / f"{image_id}_{assignment.side.value}_proc.png",
                preprocessed_png,
            )

            img_prov = assignment.provenance or metadata.provenance
            image_records.append(
                ScanImageRecord(
                    image_id=image_id,
                    side=assignment.side,
                    original_filename=item["safe_name"],
                    mime_type=item["mime_type"],
                    file_size_bytes=len(raw_bytes),
                    sha256=item["sha256"],
                    raw_rel_path=raw_rel,
                    cropped_rel_path=cropped_rel,
                    preprocessed_rel_path=preproc_rel,
                    quality=quality,
                    geometry=geometry,
                    provenance=img_prov,
                )
            )
    except Exception:
        storage_service.delete_scan_storage(scan_id)
        raise

    scores = [r.quality.quality_score for r in image_records]
    overall_score = round(sum(scores) / len(scores), 1)
    statuses = {r.quality.readability_status for r in image_records}
    if ReadabilityStatus.POOR in statuses:
        overall_readability = ReadabilityStatus.POOR
        scan_status = "QUALITY_WARNING"
    elif ReadabilityStatus.FAIR in statuses:
        overall_readability = ReadabilityStatus.FAIR
        scan_status = "PREPROCESSED_WITH_WARNINGS"
    else:
        overall_readability = ReadabilityStatus.GOOD
        scan_status = "PREPROCESSED_AWAITING_OCR"

    snapshot_id = await rule_kb_service.get_latest_snapshot_id(db)
    now = datetime.now(timezone.utc)
    inspector_obj = InspectorInfo(
        email=actor_user.email,
        full_name=actor_user.full_name,
        role=actor_user.role.value,
    ).model_dump(mode="json")

    doc = {
        "scan_id": scan_id,
        "inspection_id": inspection_id,
        "product_id": product_id,
        "rule_set_snapshot_id": snapshot_id,
        "status": scan_status,
        "inspection_status": InspectionStatusEnum.OPEN.value,
        "inspector": inspector_obj,
        "inspection_date": now,
        "reopen_count": 0,
        "inspection_notes": [],
        "product_context": metadata.product_context.model_dump(mode="json"),
        "calibration": metadata.calibration.model_dump(mode="json"),
        "provenance": metadata.provenance.model_dump(mode="json") if metadata.provenance else None,
        "images": [r.model_dump(mode="json") for r in image_records],
        "overall_image_quality_score": overall_score,
        "overall_readability_status": overall_readability.value,
        "duplicate_warnings": duplicate_warnings,
        "is_test_record": metadata.is_test_record,
        "record_classification": "TEST" if metadata.is_test_record else "REAL",
        "review_history": [
            {
                "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
                "action_type": "INSPECTION_CREATED",
                "summary": f"Inspection {inspection_id} created with {len(image_records)} uploaded side(s).",
                "actor_email": actor_email,
                "actor_role": actor_user.role.value,
                "details": {"scan_id": scan_id, "product_id": product_id},
                "timestamp": now,
            }
        ],
        "created_by": actor_email,
        "created_at": now,
    }

    await db.inspections.insert_one(dict(doc))
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "SCAN_UPLOADED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"inspection_id": inspection_id, "product_id": product_id, "image_count": len(image_records)},
        "timestamp": now,
    })

    return InspectionScanResponse(**doc)


def _extract_latest_reviewer_email(d: Dict[str, Any]) -> Optional[str]:
    history = d.get("review_history") or []
    for entry in reversed(history):
        if entry.get("action_type") in ("INSPECTION_APPROVED", "INSPECTION_RETURNED", "FINDING_STATUS_UPDATED") or entry.get("actor_role") == "reviewer":
            if entry.get("actor_email"):
                return entry.get("actor_email")
    return None


def _doc_to_list_item(d: Dict[str, Any]) -> InspectionListItem:
    findings = d.get("evidence_findings") or []
    inspector = d.get("inspector") or {}
    return InspectionListItem(
        scan_id=d["scan_id"],
        inspection_id=d.get("inspection_id"),
        product_id=d.get("product_id"),
        status=d["status"],
        inspection_status=d.get("inspection_status", InspectionStatusEnum.OPEN.value),
        product_name=d["product_context"]["product_name"],
        brand=d["product_context"].get("brand"),
        category=d["product_context"]["category"],
        image_count=len(d.get("images", [])),
        sides=[img["side"] for img in d.get("images", [])],
        overall_image_quality_score=d["overall_image_quality_score"],
        overall_readability_status=d["overall_readability_status"],
        verified_count=sum(1 for f in findings if str(f.get("visual_indicator", "")).upper() in ("PASS", "VERIFIED")),
        potential_issue_count=sum(1 for f in findings if f.get("visual_indicator") == "POTENTIAL_ISSUE"),
        unreadable_count=0,
        review_required_count=sum(1 for f in findings if str(f.get("visual_indicator", "")).upper() in ("REVIEW_REQUIRED", "UNREADABLE")),
        not_detected_count=sum(1 for f in findings if f.get("visual_indicator") == "NOT_DETECTED"),
        not_applicable_count=sum(1 for f in findings if f.get("visual_indicator") == "NOT_APPLICABLE"),
        inspector_email=inspector.get("email") or d.get("created_by"),
        inspector_name=inspector.get("full_name"),
        reviewer_email=_extract_latest_reviewer_email(d),
        reopen_count=int(d.get("reopen_count", 0)),
        rule_set_snapshot_id=d["rule_set_snapshot_id"],
        is_test_record=bool(d.get("is_test_record", False)),
        record_classification=d.get("record_classification", "TEST" if d.get("is_test_record") else "REAL"),
        created_by=d["created_by"],
        created_at=d["created_at"],
    )


async def list_inspections(
    db: AsyncIOMotorDatabase,
    search: Optional[str] = None,
    limit: int = 50,
    include_test: bool = False,
) -> List[InspectionListItem]:
    query: Dict[str, Any] = {}
    if not include_test:
        query["is_test_record"] = {"$ne": True}
    if search:
        query["$or"] = [
            {"scan_id": {"$regex": search, "$options": "i"}},
            {"inspection_id": {"$regex": search, "$options": "i"}},
            {"product_context.product_name": {"$regex": search, "$options": "i"}},
            {"product_context.brand": {"$regex": search, "$options": "i"}},
        ]
    docs = await db.inspections.find(query, {"_id": 0}).sort("created_at", -1).to_list(length=limit)
    return [_doc_to_list_item(d) for d in docs]


async def list_inspections_paginated(
    db: AsyncIOMotorDatabase,
    search: Optional[str] = None,
    category: Optional[str] = None,
    inspection_status: Optional[str] = None,
    issue_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    sort_by: Optional[str] = "created_at",
    sort_dir: Optional[str] = "desc",
    page: int = 1,
    page_size: int = 10,
    include_test: bool = False,
) -> PaginatedInspectionsResponse:
    query: Dict[str, Any] = {}
    if not include_test:
        query["is_test_record"] = {"$ne": True}
    if search:
        query["$or"] = [
            {"scan_id": {"$regex": search, "$options": "i"}},
            {"inspection_id": {"$regex": search, "$options": "i"}},
            {"product_context.product_name": {"$regex": search, "$options": "i"}},
            {"product_context.brand": {"$regex": search, "$options": "i"}},
        ]
    if category:
        query["product_context.category"] = category
    if inspection_status:
        query["inspection_status"] = inspection_status
    if issue_type:
        query["evidence_findings.visual_indicator"] = issue_type

    if date_from or date_to:
        date_q: Dict[str, Any] = {}
        if date_from:
            dt_from = datetime.combine(datetime.fromisoformat(date_from).date(), time.min, tzinfo=timezone.utc)
            date_q["$gte"] = dt_from
        if date_to:
            dt_to = datetime.combine(datetime.fromisoformat(date_to).date(), time.max, tzinfo=timezone.utc)
            date_q["$lte"] = dt_to
        query["created_at"] = date_q

    sort_field_map = {
        "created_at": "created_at",
        "product_name": "product_context.product_name",
        "inspection_status": "inspection_status",
        "quality": "overall_image_quality_score",
    }
    sort_field = sort_field_map.get(sort_by or "created_at", "created_at")
    sort_direction = 1 if (sort_dir or "desc").lower() == "asc" else -1

    total = await db.inspections.count_documents(query)
    total_pages = max(1, math.ceil(total / page_size))
    skip = (page - 1) * page_size
    docs = (
        await db.inspections.find(query, {"_id": 0})
        .sort(sort_field, sort_direction)
        .skip(skip)
        .limit(page_size)
        .to_list(length=page_size)
    )
    return PaginatedInspectionsResponse(
        items=[_doc_to_list_item(d) for d in docs],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def get_inspection_by_scan_id(db: AsyncIOMotorDatabase, scan_id: str) -> InspectionScanResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    return InspectionScanResponse(**doc)


async def add_inspection_note(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    note_text: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    now = datetime.now(timezone.utc)
    note = InspectionNoteItem(
        note_id=f"NOTE-{uuid.uuid4().hex[:8].upper()}",
        text=note_text.strip(),
        author_email=actor_user.email,
        author_role=actor_user.role.value,
        created_at=now,
    ).model_dump(mode="json")

    history_entry = {
        "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
        "action_type": "INSPECTION_NOTE_ADDED",
        "summary": f"Note added: \"{note_text.strip()[:90]}\"",
        "actor_email": actor_user.email,
        "actor_role": actor_user.role.value,
        "details": {"note_id": note["note_id"]},
        "timestamp": now,
    }

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {"$push": {"inspection_notes": note, "review_history": history_entry}},
    )
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "action": "INSPECTION_NOTE_ADDED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"note_id": note["note_id"]},
        "timestamp": now,
    })
    return await get_inspection_by_scan_id(db, scan_id)


async def complete_inspection(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    reason: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    now = datetime.now(timezone.utc)
    history_entry = {
        "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
        "action_type": "INSPECTION_COMPLETED",
        "summary": f"Inspection marked COMPLETED: {reason.strip()}",
        "actor_email": actor_user.email,
        "actor_role": actor_user.role.value,
        "details": {"reason": reason.strip()},
        "timestamp": now,
    }
    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$set": {"inspection_status": InspectionStatusEnum.COMPLETED.value},
            "$push": {"review_history": history_entry},
        },
    )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "action": "INSPECTION_COMPLETED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"reason": reason.strip()},
        "timestamp": now,
    })
    return await get_inspection_by_scan_id(db, scan_id)


async def reopen_inspection(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    reason: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    current_status = doc.get("inspection_status")
    if current_status not in (
        InspectionStatusEnum.COMPLETED.value,
        InspectionStatusEnum.APPROVED.value,
        InspectionStatusEnum.RETURNED.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only COMPLETED, APPROVED, or RETURNED inspections can be reopened (current status: {current_status}).",
        )

    if actor_user.role == UserRole.INSPECTOR and current_status != InspectionStatusEnum.RETURNED.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inspectors can only reopen RETURNED inspections. Only Reviewers or Administrators may reopen COMPLETED or APPROVED inspections.",
        )

    now = datetime.now(timezone.utc)
    history_entry = {
        "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
        "action_type": "INSPECTION_REOPENED",
        "summary": f"Inspection REOPENED by {actor_user.role.value}: {reason.strip()}",
        "actor_email": actor_user.email,
        "actor_role": actor_user.role.value,
        "details": {"reason": reason.strip()},
        "timestamp": now,
    }
    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$set": {"inspection_status": InspectionStatusEnum.REOPENED.value},
            "$inc": {"reopen_count": 1},
            "$push": {"review_history": history_entry},
        },
    )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "action": "INSPECTION_REOPENED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"reason": reason.strip()},
        "timestamp": now,
    })
    return await get_inspection_by_scan_id(db, scan_id)


async def approve_or_return_inspection(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    target_status: InspectionStatusEnum,
    reason: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    creator_email = (doc.get("created_by") or "").strip().lower()
    actor_email = actor_user.email.strip().lower()
    if target_status == InspectionStatusEnum.APPROVED and creator_email and creator_email == actor_email:
        await db.audit_logs.insert_one({
            "actor_email": actor_user.email,
            "action": "SELF_APPROVAL_BLOCKED",
            "resource_type": "inspection",
            "resource_id": scan_id,
            "details": {"actor_role": actor_user.role.value, "created_by": doc.get("created_by")},
            "timestamp": datetime.now(timezone.utc),
        })
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-approval denied: the creator of an inspection cannot approve their own inspection.",
        )

    now = datetime.now(timezone.utc)
    action_name = "INSPECTION_APPROVED" if target_status == InspectionStatusEnum.APPROVED else "INSPECTION_RETURNED"
    history_entry = {
        "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
        "action_type": action_name,
        "summary": f"Inspection {target_status.value} by {actor_user.role.value}: {reason.strip()}",
        "actor_email": actor_user.email,
        "actor_role": actor_user.role.value,
        "details": {"reason": reason.strip()},
        "timestamp": now,
    }
    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$set": {"inspection_status": target_status.value},
            "$push": {"review_history": history_entry},
        },
    )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "action": action_name,
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"reason": reason.strip()},
        "timestamp": now,
    })
    return await get_inspection_by_scan_id(db, scan_id)


async def get_inspection_audit_trail(db: AsyncIOMotorDatabase, scan_id: str) -> Dict[str, Any]:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0, "scan_id": 1, "inspection_id": 1, "review_history": 1})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    audit_entries = await db.audit_logs.find({"resource_id": scan_id}, {"_id": 0}).sort("timestamp", -1).to_list(length=200)
    return {
        "scan_id": doc["scan_id"],
        "inspection_id": doc.get("inspection_id"),
        "review_history": list(reversed(doc.get("review_history") or [])),
        "system_audit_logs": audit_entries,
    }


async def delete_inspection(db: AsyncIOMotorDatabase, scan_id: str, actor_email: str) -> None:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0, "product_id": 1, "is_test_record": 1})
    res = await db.inspections.delete_one({"scan_id": scan_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    storage_service.delete_scan_storage(scan_id)
    if doc and doc.get("product_id"):
        # Clean deleted scan from product history, and remove orphaned auto-created product records cleanly
        prod = await db.products.find_one({"product_id": doc["product_id"]}, {"_id": 0})
        if prod:
            new_hist = [h for h in prod.get("scan_history", []) if h["scan_id"] != scan_id]
            new_imgs = [im for im in prod.get("attached_images", []) if im["scan_id"] != scan_id]
            new_reports = [r for r in prod.get("reports", []) if r.get("scan_id") != scan_id]
            if len(new_hist) == 0 and (doc.get("is_test_record") or prod.get("is_test_record") or not prod.get("manually_registered")):
                await db.products.delete_one({"product_id": doc["product_id"]})
            else:
                await db.products.update_one(
                    {"product_id": doc["product_id"]},
                    {"$set": {"scan_history": new_hist, "attached_images": new_imgs, "reports": new_reports, "scan_count": len(new_hist)}},
                )
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "SCAN_DELETED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {},
        "timestamp": datetime.now(timezone.utc),
    })
