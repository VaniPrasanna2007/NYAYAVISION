from datetime import datetime, time, timezone
import math
import re
import time as _perf_time
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.core.categories import (
    DEFAULT_FOOD_CATEGORY,
    is_food_category,
    list_active_category_options,
    normalize_active_food_category,
)
from app.core.config import settings
from app.core.datetime_utils import IST_TZ, ensure_utc, utc_now
from app.schemas.auth import UserPublic, UserRole
from app.schemas.inspection import (
    InspectionListItem,
    InspectionNoteItem,
    InspectionScanResponse,
    InspectionStatusEnum,
    InspectorInfo,
    PaginatedInspectionsResponse,
    ProcessingStageItem,
    ProcessingStageStatus,
    ReadabilityStatus,
    ScanCreateMetadata,
    ScanImageRecord,
    ScanMetadataUpdateRequest,
    ScanProgressResponse,
    WorkflowExplanation,
)
from app.services import product_service, rule_kb_service, storage_service
from app.services.preprocessing_service import preprocess_package_image


STAGE_DEFINITIONS = [
    ("image_capture", "Image Capture", "Validate uploaded/captured package image files and integrity hashes."),
    ("preprocessing", "Preprocessing", "Normalize orientation, crop, denoise, enhance contrast, and score quality."),
    ("ocr_extraction", "OCR Extraction", "Run offline OCR engine across all package surfaces."),
    ("field_identification", "Field Identification", "Identify statutory declarations, dates, MRP, and cross-side conflicts."),
    ("rule_engine", "Rule Engine", "Evaluate applicable Legal Metrology (Packaged Commodities) Rules, 2011."),
    ("result_synthesis", "Result Synthesis", "Compile 3-level verification matrix, conflicts, and confidence telemetry."),
]


def build_stages_for_doc(doc: Dict[str, Any]) -> List[ProcessingStageItem]:
    existing = doc.get("processing_stages")
    if isinstance(existing, list) and len(existing) == len(STAGE_DEFINITIONS):
        return [ProcessingStageItem(**s) for s in existing]

    has_imgs = bool(doc.get("images"))
    has_ocr = bool(doc.get("ocr_results"))
    has_findings = bool(doc.get("evidence_findings"))
    poor_read = str(doc.get("overall_readability_status", "")).upper() == "POOR"

    def _mk(key: str, st: ProcessingStageStatus, pct: int, detail: Optional[str] = None) -> ProcessingStageItem:
        label, desc = next((l, d) for k, l, d in STAGE_DEFINITIONS if k == key)
        return ProcessingStageItem(key=key, label=label, description=desc, status=st, percent=pct, detail=detail)

    return [
        _mk("image_capture", ProcessingStageStatus.COMPLETED if has_imgs else ProcessingStageStatus.PENDING, 100 if has_imgs else 0),
        _mk(
            "preprocessing",
            (ProcessingStageStatus.REVIEW_REQUIRED if poor_read else ProcessingStageStatus.COMPLETED) if has_imgs else ProcessingStageStatus.PENDING,
            100 if has_imgs else 0,
        ),
        _mk("ocr_extraction", ProcessingStageStatus.COMPLETED if has_ocr else ProcessingStageStatus.PENDING, 100 if has_ocr else 0),
        _mk("field_identification", ProcessingStageStatus.COMPLETED if has_ocr else ProcessingStageStatus.PENDING, 100 if has_ocr else 0),
        _mk("rule_engine", ProcessingStageStatus.COMPLETED if has_findings else ProcessingStageStatus.PENDING, 100 if has_findings else 0),
        _mk("result_synthesis", ProcessingStageStatus.COMPLETED if has_findings else ProcessingStageStatus.PENDING, 100 if has_findings else 0),
    ]


async def update_processing_stage(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    stage_key: str,
    stage_status: ProcessingStageStatus,
    percent: int,
    detail: Optional[str] = None,
) -> None:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        return
    stages = build_stages_for_doc(doc)
    now = datetime.now(timezone.utc)
    for st in stages:
        if st.key == stage_key:
            if stage_status == ProcessingStageStatus.PROCESSING and st.started_at is None:
                st.started_at = now
            if stage_status in (
                ProcessingStageStatus.COMPLETED,
                ProcessingStageStatus.REVIEW_REQUIRED,
                ProcessingStageStatus.FAILED,
            ):
                if st.started_at is None:
                    st.started_at = now
                st.completed_at = now
            st.status = stage_status
            st.percent = max(0, min(100, percent))
            if detail is not None:
                st.detail = detail
    await db.inspections.update_one(
        {"scan_id": scan_id},
        {"$set": {"processing_stages": [s.model_dump(mode="json") for s in stages]}},
    )


def compute_overall_progress(stages: List[ProcessingStageItem]) -> int:
    if not stages:
        return 0
    return round(sum(s.percent for s in stages) / len(stages))


async def get_scan_progress(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    actor_user: Optional[UserPublic] = None,
) -> ScanProgressResponse:
    doc = await require_scan_access(db, scan_id, actor_user)
    stages = build_stages_for_doc(doc)
    current = next((s.key for s in stages if s.status == ProcessingStageStatus.PROCESSING), None)
    if not current:
        current = next((s.key for s in stages if s.status == ProcessingStageStatus.PENDING), "result_synthesis")
    return ScanProgressResponse(
        scan_id=scan_id,
        overall_percent=compute_overall_progress(stages),
        current_stage=current,
        status=doc.get("status", "OPEN"),
        stages=stages,
    )


def ensure_actor_can_access_inspection(doc: Dict[str, Any], actor_user: Optional[UserPublic]) -> None:
    """Enforce backend ownership & reviewer assignment isolation."""
    if actor_user is None:
        return
    actor_email = actor_user.email.strip().lower()
    if actor_user.role == UserRole.INSPECTOR:
        created_by = str(doc.get("created_by") or "").strip().lower()
        insp_email = str((doc.get("inspector") or {}).get("email") or "").strip().lower()
        if actor_email not in (created_by, insp_email):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Field Inspectors may only view or modify inspections they created.",
            )
    elif actor_user.role == UserRole.REVIEWER:
        assigned = str(doc.get("assigned_reviewer_email") or "").strip().lower()
        if assigned and assigned != actor_email:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: inspection is assigned to another reviewer.",
            )
    elif actor_user.role == UserRole.CONSUMER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Consumer accounts cannot access internal inspection records.",
        )


async def require_scan_access(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    actor_user: Optional[UserPublic] = None,
) -> Dict[str, Any]:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    ensure_actor_can_access_inspection(doc, actor_user)
    return doc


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
    t_upload_start = _perf_time.perf_counter()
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
            detail="Each uploaded image in a scan must be assigned to a distinct package side (front, back, side).",
        )

    scan_id = _generate_scan_id()
    inspection_id = _generate_inspection_id()

    raw_name = (metadata.product_context.product_name or "").strip()
    if len(raw_name) < 2:
        metadata.product_context.product_name = f"Unidentified Commodity ({scan_id})"
        metadata.product_context.name_auto_generated = True
    else:
        metadata.product_context.product_name = raw_name

    metadata.product_context.category = normalize_active_food_category(metadata.product_context.category)
    metadata.product_context.is_food = True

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
    upload_ms = round((_perf_time.perf_counter() - t_upload_start) * 1000.0, 1)
    total_preprocess_ms = 0.0

    try:
        for item in validated_uploads:
            image_id = f"IMG-{uuid.uuid4().hex[:8].upper()}"
            assignment = item["assignment"]
            raw_bytes: bytes = item["raw_bytes"]

            t_prep = _perf_time.perf_counter()
            cropped_png, preprocessed_png, quality, geometry = preprocess_package_image(
                raw_bytes=raw_bytes,
                crop=assignment.crop,
            )
            prep_ms = round((_perf_time.perf_counter() - t_prep) * 1000.0, 1)
            quality.preprocess_ms = prep_ms
            total_preprocess_ms += prep_ms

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
        "location": metadata.location.model_dump(mode="json") if metadata.location else None,
        "images": [r.model_dump(mode="json") for r in image_records],
        "overall_image_quality_score": overall_score,
        "overall_readability_status": overall_readability.value,
        "duplicate_warnings": duplicate_warnings,
        "is_test_record": metadata.is_test_record,
        "record_classification": "TEST" if metadata.is_test_record else "REAL",
        "submission_mode": metadata.submission_mode,
        "batch_id": metadata.batch_id,
        "batch_position": metadata.batch_position,
        "batch_name": metadata.batch_name,
        "is_sample_batch": metadata.is_sample_batch,
        "processing_stages": [
            ProcessingStageItem(
                key="image_capture",
                label="Image Capture",
                description=STAGE_DEFINITIONS[0][2],
                status=ProcessingStageStatus.COMPLETED,
                percent=100,
                detail=f"{len(image_records)} package image(s) validated.",
                started_at=now,
                completed_at=now,
            ).model_dump(mode="json"),
            ProcessingStageItem(
                key="preprocessing",
                label="Preprocessing",
                description=STAGE_DEFINITIONS[1][2],
                status=(
                    ProcessingStageStatus.REVIEW_REQUIRED
                    if overall_readability == ReadabilityStatus.POOR
                    else ProcessingStageStatus.COMPLETED
                ),
                percent=100,
                detail=f"Mean quality score {overall_score}/100 ({overall_readability.value}).",
                started_at=now,
                completed_at=now,
            ).model_dump(mode="json"),
            ProcessingStageItem(key="ocr_extraction", label="OCR Extraction", description=STAGE_DEFINITIONS[2][2]).model_dump(mode="json"),
            ProcessingStageItem(key="field_identification", label="Field Identification", description=STAGE_DEFINITIONS[3][2]).model_dump(mode="json"),
            ProcessingStageItem(key="rule_engine", label="Rule Engine", description=STAGE_DEFINITIONS[4][2]).model_dump(mode="json"),
            ProcessingStageItem(key="result_synthesis", label="Result Synthesis", description=STAGE_DEFINITIONS[5][2]).model_dump(mode="json"),
        ],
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
        "processing_timings": {
            "upload_ms": upload_ms,
            "preprocess_ms": round(total_preprocess_ms, 1),
            "ocr_ms": 0.0,
            "rule_engine_ms": 0.0,
            "total_ms": round(upload_ms + total_preprocess_ms, 1),
        },
        "created_by": actor_email,
        "created_at": now,
        "updated_at": now,
    }

    await db.inspections.insert_one(dict(doc))
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "actor_role": actor_user.role.value,
        "action": "SCAN_UPLOADED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {
            "inspection_id": inspection_id,
            "product_id": product_id,
            "image_count": len(image_records),
            "location_status": metadata.location.permission_status if metadata.location else "not_requested",
        },
        "timestamp": now,
    })

    return InspectionScanResponse(**doc)


def _extract_latest_reviewer_email(d: Dict[str, Any]) -> Optional[str]:
    if d.get("assigned_reviewer_email"):
        return d.get("assigned_reviewer_email")
    history = d.get("review_history") or []
    for entry in reversed(history):
        if entry.get("action_type") in ("INSPECTION_APPROVED", "INSPECTION_RETURNED", "FINDING_STATUS_UPDATED") or entry.get("actor_role") == "reviewer":
            if entry.get("actor_email"):
                return entry.get("actor_email")
    return None


def build_workflow_explanation(d: Dict[str, Any]) -> WorkflowExplanation:
    insp_status = str(d.get("inspection_status") or InspectionStatusEnum.OPEN.value).upper()
    scan_stage = str(d.get("status") or "PREPROCESSED_AWAITING_OCR")
    history = d.get("review_history") or []
    reviewer = _extract_latest_reviewer_email(d)
    assigned_text = reviewer if reviewer else "REVIEWER NOT ASSIGNED"

    eval_entry = next((h for h in reversed(history) if h.get("action_type") == "EVIDENCE_EVALUATED"), None)
    submitted_at = d.get("submitted_at") or (eval_entry or {}).get("timestamp") or d.get("created_at")

    ret_entry = next((h for h in reversed(history) if h.get("action_type") == "INSPECTION_RETURNED"), None)
    app_entry = next((h for h in reversed(history) if h.get("action_type") == "INSPECTION_APPROVED"), None)
    comp_entry = next((h for h in reversed(history) if h.get("action_type") == "INSPECTION_COMPLETED"), None)

    reviewer_notes = [
        f"{n.get('author_email', 'Reviewer')}: {n.get('text', '')}"
        for n in (d.get("inspection_notes") or [])
        if n.get("author_role") in ("reviewer", "admin")
    ]
    for h in history:
        if h.get("action_type") == "FINDING_STATUS_UPDATED":
            reviewer_notes.append(str(h.get("summary", "")))

    if insp_status == "IN_REVIEW":
        pending_action = (
            f"Waiting for reviewer {reviewer} to verify findings and Approve or Return."
            if reviewer
            else "Assign a Reviewer/Admin or open in Reviewer portal to Approve or Return for Correction."
        )
        summary = (
            f"Automatically placed IN_REVIEW after rule evaluation ({scan_stage}). "
            + ("No reviewer has taken final action yet." if not reviewer else f"Reviewer {reviewer} recorded preliminary updates; final approval pending.")
        )
    elif insp_status == "RETURNED":
        ret_reason = (ret_entry or {}).get("details", {}).get("reason") or (ret_entry or {}).get("summary") or "Corrections requested"
        pending_action = "Inspector must address return reason, update evidence/notes, and reopen/resubmit."
        summary = f"Returned for correction by {(ret_entry or {}).get('actor_email') or assigned_text}: {ret_reason}"
    elif insp_status == "APPROVED":
        app_reason = (app_entry or {}).get("details", {}).get("reason") or (app_entry or {}).get("summary") or "Approved"
        pending_action = "Review completed and archived."
        summary = f"Approved by {(app_entry or {}).get('actor_email') or assigned_text}: {app_reason}"
    elif insp_status == "COMPLETED":
        pending_action = "Submitted for final reviewer confirmation / approval."
        summary = (comp_entry or {}).get("summary") or "Inspection marked COMPLETED by inspector; awaiting reviewer decision."
    elif insp_status == "REOPENED":
        pending_action = "Inspection reopened; complete corrections and resubmit for review."
        summary = "Inspection reopened for additional evidence or declaration updates."
    else:
        pending_action = "Run OCR extraction and rule evaluation to advance workflow."
        summary = f"Initial upload recorded ({scan_stage}); rule evaluation not yet finalized."

    return WorkflowExplanation(
        status=insp_status,
        summary=summary,
        assigned_reviewer=assigned_text,
        reviewer_assigned=bool(reviewer),
        submitted_or_evaluated_at=submitted_at,
        pending_action=pending_action,
        workflow_stage=scan_stage,
        return_reason=(ret_entry or {}).get("details", {}).get("reason") if ret_entry else None,
        approval_date=(app_entry or {}).get("timestamp") if app_entry else None,
        reviewer_notes=reviewer_notes[:5],
    )


def _extract_confidence_scores(d: Dict[str, Any], findings: List[Dict[str, Any]]) -> Dict[str, Optional[float]]:
    from app.services.evidence_service import _compute_confidence_assessment

    ca = _compute_confidence_assessment(d, findings)
    return {
        "ocr": ca.ocr_confidence.score if ca.ocr_confidence.available else None,
        "evidence": ca.evidence_confidence.score if ca.evidence_confidence.available else None,
        "rule": ca.rule_assessment_confidence.score if ca.rule_assessment_confidence.available else None,
    }


def _doc_to_list_item(d: Dict[str, Any]) -> InspectionListItem:
    findings = d.get("evidence_findings") or []
    inspector = d.get("inspector") or {}
    images = d.get("images") or []
    front_img = next((im for im in images if im.get("side") == "front"), images[0] if images else None)
    confs = _extract_confidence_scores(d, findings)
    wf = build_workflow_explanation(d)
    return InspectionListItem(
        scan_id=d["scan_id"],
        inspection_id=d.get("inspection_id"),
        product_id=d.get("product_id"),
        status=d["status"],
        inspection_status=d.get("inspection_status", InspectionStatusEnum.OPEN.value),
        product_name=d["product_context"]["product_name"],
        brand=d["product_context"].get("brand"),
        category=d["product_context"]["category"],
        image_count=len(images),
        sides=[img["side"] for img in images],
        first_image_id=front_img.get("image_id") if front_img else None,
        first_image_side=front_img.get("side") if front_img else None,
        overall_image_quality_score=d["overall_image_quality_score"],
        overall_readability_status=d["overall_readability_status"],
        verified_count=sum(1 for f in findings if str(f.get("visual_indicator", "")).upper() in ("PASS", "VERIFIED")),
        potential_issue_count=sum(1 for f in findings if f.get("visual_indicator") == "POTENTIAL_ISSUE"),
        unreadable_count=0,
        review_required_count=sum(1 for f in findings if str(f.get("visual_indicator", "")).upper() in ("REVIEW_REQUIRED", "UNREADABLE")),
        not_detected_count=sum(1 for f in findings if f.get("visual_indicator") == "NOT_DETECTED"),
        not_applicable_count=sum(1 for f in findings if f.get("visual_indicator") == "NOT_APPLICABLE"),
        ocr_confidence_score=confs["ocr"],
        evidence_confidence_score=confs["evidence"],
        rule_assessment_confidence_score=confs["rule"],
        inspector_email=inspector.get("email") or d.get("created_by"),
        inspector_name=inspector.get("full_name"),
        reviewer_email=_extract_latest_reviewer_email(d),
        assigned_reviewer_email=d.get("assigned_reviewer_email"),
        submitted_at=d.get("submitted_at"),
        reviewer_assigned_at=d.get("reviewer_assigned_at"),
        review_started_at=d.get("review_started_at"),
        resubmitted_at=d.get("resubmitted_at"),
        total_declarations=len(d.get("extracted_declarations") or {}),
        last_decision=d.get("last_decision"),
        last_decision_by=d.get("last_decision_by"),
        last_decision_at=d.get("last_decision_at"),
        last_decision_comments=d.get("last_decision_comments"),
        workflow_explanation=wf,
        reopen_count=int(d.get("reopen_count", 0)),
        rule_set_snapshot_id=d["rule_set_snapshot_id"],
        is_test_record=bool(d.get("is_test_record", False)),
        record_classification=d.get("record_classification", "TEST" if d.get("is_test_record") else "REAL"),
        submission_mode=str(d.get("submission_mode") or "single"),
        batch_id=d.get("batch_id"),
        batch_position=d.get("batch_position"),
        batch_name=d.get("batch_name"),
        is_sample_batch=bool(d.get("is_sample_batch", False)),
        created_by=d["created_by"],
        created_at=d["created_at"],
        updated_at=d.get("updated_at") or d["created_at"],
    )


async def list_supported_categories(
    db: AsyncIOMotorDatabase,
    include_test: bool = False,
    actor_user: Optional[UserPublic] = None,
) -> List[Dict[str, str]]:
    """Return ONLY the five active food categories enabled for the current release."""
    _ = (db, include_test, actor_user)
    return list_active_category_options()


async def list_inspections(
    db: AsyncIOMotorDatabase,
    search: Optional[str] = None,
    limit: int = 50,
    include_test: bool = False,
    actor_user: Optional[UserPublic] = None,
) -> List[InspectionListItem]:
    query: Dict[str, Any] = {}
    and_clauses: List[Dict[str, Any]] = []
    if not include_test:
        query["is_test_record"] = {"$ne": True}
    if actor_user is not None and actor_user.role == UserRole.INSPECTOR:
        and_clauses.append({"$or": [{"created_by": actor_user.email}, {"inspector.email": actor_user.email}]})
    elif actor_user is not None and actor_user.role == UserRole.REVIEWER:
        actor_email = actor_user.email.strip().lower()
        and_clauses.append(
            {
                "$or": [
                    {"assigned_reviewer_email": actor_email},
                    {"assigned_reviewer_email": None},
                    {"assigned_reviewer_email": {"$exists": False}},
                    {"assigned_reviewer_email": ""},
                ]
            }
        )
    if search and search.strip():
        pat = re.escape(search.strip())
        and_clauses.append(
            {
                "$or": [
                    {"scan_id": {"$regex": pat, "$options": "i"}},
                    {"inspection_id": {"$regex": pat, "$options": "i"}},
                    {"product_context.product_name": {"$regex": pat, "$options": "i"}},
                    {"product_context.brand": {"$regex": pat, "$options": "i"}},
                    {"inspector.email": {"$regex": pat, "$options": "i"}},
                    {"inspector.full_name": {"$regex": pat, "$options": "i"}},
                    {"created_by": {"$regex": pat, "$options": "i"}},
                ]
            }
        )
    if and_clauses:
        query["$and"] = and_clauses
    docs = (
        await db.inspections.find(query, {"_id": 0})
        .sort([("created_at", -1), ("inspection_id", -1), ("_id", -1)])
        .to_list(length=limit)
    )
    return [_doc_to_list_item(d) for d in docs]


_ACTIVE_REVIEW_STATUSES = ["SUBMITTED", "IN_REVIEW", "REOPENED"]

_UNASSIGNED_REVIEWER_CLAUSE: Dict[str, Any] = {
    "$or": [
        {"assigned_reviewer_email": None},
        {"assigned_reviewer_email": {"$exists": False}},
        {"assigned_reviewer_email": ""},
    ]
}


async def list_inspections_paginated(
    db: AsyncIOMotorDatabase,
    search: Optional[str] = None,
    category: Optional[str] = None,
    inspection_status: Optional[str] = None,
    issue_type: Optional[str] = None,
    reviewer_scope: Optional[str] = None,
    reviewer_assignment: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    date_field: Optional[str] = None,
    sort_by: Optional[str] = None,
    sort_dir: Optional[str] = "desc",
    page: int = 1,
    page_size: int = 10,
    include_test: bool = False,
    actor_user: Optional[UserPublic] = None,
) -> PaginatedInspectionsResponse:
    query: Dict[str, Any] = {}
    and_clauses: List[Dict[str, Any]] = []
    if not include_test:
        query["is_test_record"] = {"$ne": True}

    scope = (reviewer_scope or "").strip().lower()
    is_reviewer_actor = actor_user is not None and actor_user.role == UserRole.REVIEWER

    if actor_user is not None and actor_user.role == UserRole.INSPECTOR:
        and_clauses.append({"$or": [{"created_by": actor_user.email}, {"inspector.email": actor_user.email}]})
    elif is_reviewer_actor and actor_user is not None:
        actor_email = actor_user.email.strip().lower()
        accessible_or = {
            "$or": [
                {"assigned_reviewer_email": actor_email},
                *_UNASSIGNED_REVIEWER_CLAUSE["$or"],
            ]
        }
        if scope == "assigned":
            # Strictly assigned to this Reviewer AND actively requiring Reviewer action
            and_clauses.append({"assigned_reviewer_email": actor_email})
            and_clauses.append({"inspection_status": {"$in": _ACTIVE_REVIEW_STATUSES}})
        elif scope == "history":
            and_clauses.append(accessible_or)
            and_clauses.append(
                {
                    "review_history": {
                        "$elemMatch": {
                            "actor_email": actor_email,
                            "action_type": {"$in": ["INSPECTION_APPROVED", "INSPECTION_RETURNED"]},
                        }
                    }
                }
            )
        elif scope == "queue":
            # Pending & Active Queue: unassigned or assigned to me, strictly requiring Reviewer action
            and_clauses.append(accessible_or)
            and_clauses.append({"inspection_status": {"$in": _ACTIVE_REVIEW_STATUSES}})
        else:
            # 'all' / default: strictly accessible records (never exposes other reviewers' assigned records)
            and_clauses.append(accessible_or)

    if search and search.strip():
        pat = re.escape(search.strip())
        and_clauses.append(
            {
                "$or": [
                    {"scan_id": {"$regex": pat, "$options": "i"}},
                    {"inspection_id": {"$regex": pat, "$options": "i"}},
                    {"product_context.product_name": {"$regex": pat, "$options": "i"}},
                    {"product_context.brand": {"$regex": pat, "$options": "i"}},
                    {"inspector.email": {"$regex": pat, "$options": "i"}},
                    {"inspector.full_name": {"$regex": pat, "$options": "i"}},
                    {"created_by": {"$regex": pat, "$options": "i"}},
                ]
            }
        )

    if category and category.strip():
        cat_clean = category.strip().lower()
        cat_aliases = {
            "biscuits & bakery": ["biscuits_bakery"],
            "chips & snacks": ["chips_snacks"],
            "cereals & grains": ["cereals_grains"],
            "packaged drinking water": ["packaged_drinking_water"],
            "edible oils": ["edible_oils"],
            "food": ["retail_food", "food"],
            "retail_food": ["retail_food", "food"],
            "non_food": ["retail_non_food", "non_food"],
            "retail_non_food": ["retail_non_food", "non_food"],
        }.get(cat_clean)
        if cat_aliases:
            and_clauses.append({"product_context.category": {"$in": cat_aliases}})
        else:
            and_clauses.append({"product_context.category": cat_clean})

    if inspection_status and inspection_status.strip():
        norm_st = inspection_status.strip().upper()
        if norm_st in ("ACTIVE", "ALL_ACTIVE"):
            and_clauses.append({"inspection_status": {"$in": _ACTIVE_REVIEW_STATUSES}})
        elif norm_st == "PENDING" and is_reviewer_actor and actor_user is not None and scope != "history":
            # Eligible active inspections in the unassigned pool awaiting claim (never self-created or assigned)
            actor_variants = list({actor_user.email, actor_user.email.strip().lower()})
            and_clauses.append({"inspection_status": {"$in": _ACTIVE_REVIEW_STATUSES}})
            and_clauses.append(_UNASSIGNED_REVIEWER_CLAUSE)
            and_clauses.append({"created_by": {"$nin": actor_variants}})
        elif norm_st == "IN_REVIEW" and is_reviewer_actor and actor_user is not None and scope != "history":
            # Active inspections assigned to the currently logged-in Reviewer awaiting review decision
            and_clauses.append({"inspection_status": {"$in": _ACTIVE_REVIEW_STATUSES}})
            and_clauses.append({"assigned_reviewer_email": actor_user.email.strip().lower()})
        elif scope == "history" and norm_st in ("APPROVED", "RETURNED"):
            and_clauses.append({"$or": [{"inspection_status": norm_st}, {"last_decision": norm_st}]})
        elif norm_st == "DRAFT":
            and_clauses.append({"inspection_status": {"$in": ["DRAFT", "OPEN"]}})
        elif norm_st == "SUBMITTED" and not is_reviewer_actor and scope not in ("queue", "assigned", "all"):
            # Preserves Inspector workflow where complete_inspection records SUBMITTED/COMPLETED
            and_clauses.append({"inspection_status": {"$in": ["SUBMITTED", "COMPLETED"]}})
        else:
            and_clauses.append({"inspection_status": norm_st})

    if issue_type and issue_type.strip():
        it_norm = issue_type.strip().upper()
        if it_norm == "CONFLICT_DETECTED":
            and_clauses.append(
                {
                    "$or": [
                        {"evidence_findings.visual_indicator": "CONFLICT_DETECTED"},
                        {
                            "$expr": {
                                "$gt": [
                                    {
                                        "$size": {
                                            "$filter": {
                                                "input": {"$objectToArray": {"$ifNull": ["$extracted_declarations", {}]}},
                                                "as": "item",
                                                "cond": {"$eq": ["$$item.v.has_conflict", True]},
                                            }
                                        }
                                    },
                                    0,
                                ]
                            }
                        },
                    ]
                }
            )
        else:
            and_clauses.append({"evidence_findings.visual_indicator": it_norm})

    if reviewer_assignment and reviewer_assignment.strip():
        ra = reviewer_assignment.strip().lower()
        if ra == "unassigned":
            and_clauses.append(_UNASSIGNED_REVIEWER_CLAUSE)
        elif ra == "assigned":
            and_clauses.append({"assigned_reviewer_email": {"$nin": [None, ""]}})
        else:
            and_clauses.append({"assigned_reviewer_email": ra})

    dt_from_val: Optional[datetime] = None
    dt_to_val: Optional[datetime] = None
    if date_from and date_from.strip():
        try:
            d_from = datetime.fromisoformat(date_from.strip()).date()
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid 'date_from' format; expected YYYY-MM-DD.") from exc
        dt_from_val = datetime.combine(d_from, time.min, tzinfo=IST_TZ).astimezone(timezone.utc)
    if date_to and date_to.strip():
        try:
            d_to = datetime.fromisoformat(date_to.strip()).date()
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid 'date_to' format; expected YYYY-MM-DD.") from exc
        dt_to_val = datetime.combine(d_to, time.max, tzinfo=IST_TZ).astimezone(timezone.utc)
    if dt_from_val and dt_to_val and dt_from_val > dt_to_val:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="From date must not be later than To date.",
        )

    effective_date_field = (date_field or ("submitted_at" if (is_reviewer_actor and scope != "history") else "created_at")).strip().lower()
    if dt_from_val or dt_to_val:
        date_q: Dict[str, Any] = {}
        if dt_from_val:
            date_q["$gte"] = dt_from_val
        if dt_to_val:
            date_q["$lte"] = dt_to_val
        if effective_date_field == "submitted_at":
            and_clauses.append(
                {
                    "$or": [
                        {"submitted_at": date_q},
                        {"submitted_at": None, "created_at": date_q},
                        {"submitted_at": {"$exists": False}, "created_at": date_q},
                    ]
                }
            )
        elif effective_date_field == "updated_at":
            and_clauses.append({"updated_at": date_q})
        else:
            and_clauses.append({"created_at": date_q})

    if and_clauses:
        query["$and"] = and_clauses

    default_sort = "submitted_at" if (is_reviewer_actor and scope in ("queue", "assigned", "all")) else "created_at"
    chosen_sort = (sort_by or default_sort).strip().lower()
    sort_direction = 1 if (sort_dir or "desc").lower() == "asc" else -1

    total = await db.inspections.count_documents(query)
    total_pages = max(1, math.ceil(total / page_size))
    skip = (page - 1) * page_size

    if chosen_sort == "submitted_at":
        pipeline: List[Dict[str, Any]] = [
            {"$match": query},
            {"$addFields": {"_eff_submitted_at": {"$ifNull": ["$submitted_at", "$created_at"]}}},
            {
                "$sort": {
                    "_eff_submitted_at": sort_direction,
                    "created_at": sort_direction,
                    "inspection_id": sort_direction,
                    "_id": sort_direction,
                }
            },
            {"$skip": skip},
            {"$limit": page_size},
            {"$project": {"_id": 0, "_eff_submitted_at": 0}},
        ]
        docs = await db.inspections.aggregate(pipeline).to_list(length=page_size)
    else:
        sort_field_map = {
            "created_at": "created_at",
            "updated_at": "updated_at",
            "product_name": "product_context.product_name",
            "inspection_status": "inspection_status",
            "quality": "overall_image_quality_score",
        }
        sort_field = sort_field_map.get(chosen_sort, "created_at")
        sort_spec = [
            (sort_field, sort_direction),
            ("created_at", sort_direction),
            ("inspection_id", sort_direction),
            ("_id", sort_direction),
        ]
        docs = (
            await db.inspections.find(query, {"_id": 0})
            .sort(sort_spec)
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


async def get_inspection_by_scan_id(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    actor_user: Optional[UserPublic] = None,
) -> InspectionScanResponse:
    doc = await require_scan_access(db, scan_id, actor_user)
    findings = doc.get("evidence_findings") or []
    confs = _extract_confidence_scores(doc, findings)
    return InspectionScanResponse(
        **{**doc, "updated_at": doc.get("updated_at") or doc.get("created_at")},
        ocr_confidence_score=confs["ocr"],
        evidence_confidence_score=confs["evidence"],
        rule_assessment_confidence_score=confs["rule"],
        workflow_explanation=build_workflow_explanation(doc),
    )


async def add_inspection_note(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    note_text: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    await require_scan_access(db, scan_id, actor_user)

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
        {"$set": {"updated_at": now}, "$push": {"inspection_notes": note, "review_history": history_entry}},
    )
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "action": "INSPECTION_NOTE_ADDED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"note_id": note["note_id"]},
        "timestamp": now,
    })
    return await get_inspection_by_scan_id(db, scan_id, actor_user)


async def complete_inspection(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    reason: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    doc = await require_scan_access(db, scan_id, actor_user)
    if str(doc.get("inspection_status") or "").upper() == InspectionStatusEnum.REOPENED.value:
        return await resubmit_inspection(db=db, scan_id=scan_id, reason=reason, actor_user=actor_user)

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
            "$set": {
                "inspection_status": InspectionStatusEnum.COMPLETED.value,
                "submitted_at": doc.get("submitted_at") or now,
                "updated_at": now,
            },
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
    return await get_inspection_by_scan_id(db, scan_id, actor_user)


async def resubmit_inspection(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    reason: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    """Resubmit a reopened inspection back into the active Reviewer queue (IN_REVIEW)."""
    doc = await require_scan_access(db, scan_id, actor_user)
    current_status = str(doc.get("inspection_status") or InspectionStatusEnum.OPEN.value).upper()
    if current_status == InspectionStatusEnum.APPROVED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot resubmit an already APPROVED inspection.",
        )
    if current_status == InspectionStatusEnum.IN_REVIEW.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Inspection is already active in the Reviewer queue (IN_REVIEW).",
        )
    if current_status == InspectionStatusEnum.RETURNED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please reopen the RETURNED inspection to apply corrections before resubmitting.",
        )

    clean_reason = reason.strip() or "Corrections verified and resubmitted for Reviewer verification"
    now = datetime.now(timezone.utc)
    history_entry = {
        "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
        "action_type": "INSPECTION_RESUBMITTED",
        "summary": f"Inspection resubmitted for independent review: {clean_reason}",
        "actor_email": actor_user.email,
        "actor_role": actor_user.role.value,
        "details": {"reason": clean_reason, "previous_status": current_status},
        "timestamp": now,
    }
    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$set": {
                "inspection_status": InspectionStatusEnum.IN_REVIEW.value,
                "submitted_at": doc.get("submitted_at") or now,
                "resubmitted_at": now,
                "updated_at": now,
            },
            "$push": {"review_history": history_entry},
        },
    )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "action": "INSPECTION_RESUBMITTED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"reason": clean_reason, "previous_status": current_status},
        "timestamp": now,
    })
    return await get_inspection_by_scan_id(db, scan_id, actor_user)


async def reopen_inspection(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    reason: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    doc = await require_scan_access(db, scan_id, actor_user)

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
            "$set": {"inspection_status": InspectionStatusEnum.REOPENED.value, "updated_at": now},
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
    return await get_inspection_by_scan_id(db, scan_id, actor_user)


async def claim_inspection_for_review(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    doc = await require_scan_access(db, scan_id, actor_user)
    actor_email = actor_user.email.strip().lower()
    creator_email = (doc.get("created_by") or "").strip().lower()
    if creator_email == actor_email:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Creators cannot claim or review their own inspection.",
        )

    existing_assigned = str(doc.get("assigned_reviewer_email") or "").strip().lower()
    if existing_assigned and existing_assigned != actor_email:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Inspection is already claimed by '{existing_assigned}'.",
        )

    current_status = str(doc.get("inspection_status") or "").upper()
    if current_status not in _ACTIVE_REVIEW_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Inspection cannot be claimed because its status is '{current_status}'.",
        )

    if not existing_assigned:
        now = datetime.now(timezone.utc)
        history_entry = {
            "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
            "action_type": "REVIEWER_ASSIGNED",
            "summary": f"Assigned to reviewer {actor_email} for independent verification.",
            "actor_email": actor_user.email,
            "actor_role": actor_user.role.value,
            "details": {"assigned_reviewer_email": actor_email},
            "timestamp": now,
        }
        updated_doc = await db.inspections.find_one_and_update(
            {
                "scan_id": scan_id,
                "inspection_status": {"$in": _ACTIVE_REVIEW_STATUSES},
                **_UNASSIGNED_REVIEWER_CLAUSE,
            },
            {
                "$set": {
                    "assigned_reviewer_email": actor_email,
                    "reviewer_assigned_at": doc.get("reviewer_assigned_at") or now,
                    "review_started_at": doc.get("review_started_at") or now,
                    "updated_at": now,
                },
                "$push": {"review_history": history_entry},
            },
            return_document=ReturnDocument.AFTER,
        )
        if updated_doc is None:
            latest = await db.inspections.find_one(
                {"scan_id": scan_id},
                {"_id": 0, "assigned_reviewer_email": 1, "inspection_status": 1},
            )
            latest_rev = str((latest or {}).get("assigned_reviewer_email") or "").strip().lower()
            if latest_rev and latest_rev != actor_email:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Another Reviewer ('{latest_rev}') claimed this inspection first. Queue refreshed.",
                )
            if latest_rev == actor_email:
                return await get_inspection_by_scan_id(db, scan_id, actor_user)
            latest_status = str((latest or {}).get("inspection_status") or "").upper()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Inspection is no longer eligible to claim (status: {latest_status}).",
            )
        await db.audit_logs.insert_one({
            "actor_email": actor_user.email,
            "action": "REVIEWER_ASSIGNED",
            "resource_type": "inspection",
            "resource_id": scan_id,
            "details": {"assigned_reviewer_email": actor_email},
            "timestamp": now,
        })
    return await get_inspection_by_scan_id(db, scan_id, actor_user)


async def assign_reviewer_to_inspection(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    reviewer_email: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    target_email = reviewer_email.strip().lower()
    reviewer_doc = await db.users.find_one({"email": target_email})
    if not reviewer_doc or reviewer_doc.get("role") != UserRole.REVIEWER.value or not reviewer_doc.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Active reviewer account '{target_email}' not found.",
        )
    if (doc.get("created_by") or "").strip().lower() == target_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot assign an inspection back to its creator.",
        )

    now = datetime.now(timezone.utc)
    history_entry = {
        "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
        "action_type": "REVIEWER_ASSIGNED",
        "summary": f"Reviewer {target_email} assigned by {actor_user.email}.",
        "actor_email": actor_user.email,
        "actor_role": actor_user.role.value,
        "details": {"assigned_reviewer_email": target_email},
        "timestamp": now,
    }
    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$set": {
                "assigned_reviewer_email": target_email,
                "reviewer_assigned_at": now,
                "updated_at": now,
            },
            "$push": {"review_history": history_entry},
        },
    )
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "action": "REVIEWER_ASSIGNED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"assigned_reviewer_email": target_email},
        "timestamp": now,
    })
    return await get_inspection_by_scan_id(db, scan_id, actor_user)


async def approve_or_return_inspection(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    target_status: InspectionStatusEnum,
    reason: str,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    doc = await require_scan_access(db, scan_id, actor_user)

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

    current_status = str(doc.get("inspection_status") or InspectionStatusEnum.OPEN.value).upper()
    if target_status == InspectionStatusEnum.APPROVED and current_status == InspectionStatusEnum.APPROVED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Inspection is already APPROVED. Duplicate approvals are not permitted.",
        )
    if target_status == InspectionStatusEnum.APPROVED and current_status == InspectionStatusEnum.RETURNED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot approve a RETURNED inspection directly. Inspector must correct and resubmit first.",
        )
    clean_reason = reason.strip()
    if target_status == InspectionStatusEnum.RETURNED and len(clean_reason) < 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A clear Return Reason (at least 5 characters) is required when returning for correction.",
        )

    now = datetime.now(timezone.utc)
    action_name = "INSPECTION_APPROVED" if target_status == InspectionStatusEnum.APPROVED else "INSPECTION_RETURNED"
    assigned_rev = doc.get("assigned_reviewer_email") or (
        actor_email if actor_user.role == UserRole.REVIEWER else None
    )
    history_entry = {
        "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
        "action_type": action_name,
        "summary": f"Inspection {target_status.value} by {actor_user.role.value}: {clean_reason}",
        "actor_email": actor_user.email,
        "actor_role": actor_user.role.value,
        "details": {"reason": clean_reason},
        "timestamp": now,
    }
    update_fields: Dict[str, Any] = {
        "inspection_status": target_status.value,
        "last_decision": target_status.value,
        "last_decision_by": actor_user.email,
        "last_decision_at": now,
        "last_decision_comments": clean_reason,
        "updated_at": now,
    }
    if assigned_rev:
        update_fields["assigned_reviewer_email"] = assigned_rev
        update_fields["reviewer_assigned_at"] = doc.get("reviewer_assigned_at") or now
        update_fields["review_started_at"] = doc.get("review_started_at") or now

    update_filter: Dict[str, Any] = {"scan_id": scan_id}
    if target_status == InspectionStatusEnum.APPROVED:
        update_filter["inspection_status"] = {
            "$nin": [InspectionStatusEnum.APPROVED.value, InspectionStatusEnum.RETURNED.value]
        }

    res = await db.inspections.update_one(
        update_filter,
        {
            "$set": update_fields,
            "$push": {"review_history": history_entry},
        },
    )
    if res.matched_count == 0:
        latest = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0, "inspection_status": 1})
        latest_status = str((latest or {}).get("inspection_status") or "").upper()
        if latest_status == InspectionStatusEnum.APPROVED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Inspection is already APPROVED. Duplicate approvals are not permitted.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inspection status changed concurrently; please refresh and try again.",
        )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_user.email,
        "action": action_name,
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"reason": clean_reason},
        "timestamp": now,
    })
    return await get_inspection_by_scan_id(db, scan_id, actor_user)


async def get_inspection_audit_trail(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    actor_user: Optional[UserPublic] = None,
) -> Dict[str, Any]:
    doc = await require_scan_access(db, scan_id, actor_user)
    audit_entries = await db.audit_logs.find({"resource_id": scan_id}, {"_id": 0}).sort("timestamp", -1).to_list(length=200)
    norm_history: List[Dict[str, Any]] = []
    for h in reversed(doc.get("review_history") or []):
        item = dict(h)
        ts = ensure_utc(item.get("timestamp"))
        if ts is not None:
            item["timestamp"] = ts.isoformat()
        norm_history.append(item)
    norm_audit: List[Dict[str, Any]] = []
    for a in audit_entries:
        item = dict(a)
        ts = ensure_utc(item.get("timestamp"))
        if ts is not None:
            item["timestamp"] = ts.isoformat()
        norm_audit.append(item)
    return {
        "scan_id": doc["scan_id"],
        "inspection_id": doc.get("inspection_id"),
        "review_history": norm_history,
        "system_audit_logs": norm_audit,
    }


async def update_scan_metadata(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    payload: ScanMetadataUpdateRequest,
    actor_user: UserPublic,
) -> InspectionScanResponse:
    doc = await require_scan_access(db, scan_id, actor_user)

    updates: Dict[str, Any] = {}
    if payload.product_context is not None:
        pctx = payload.product_context.model_copy()
        existing_cat = str((doc.get("product_context") or {}).get("category") or "").strip().lower()
        requested_cat = str(pctx.category or "").strip()
        if existing_cat and requested_cat.lower() == existing_cat:
            pctx.category = existing_cat
            pctx.is_food = is_food_category(existing_cat) or bool(pctx.is_food)
        else:
            pctx.category = normalize_active_food_category(requested_cat)
            pctx.is_food = True
        if not (pctx.product_name or "").strip():
            pctx.product_name = doc["product_context"]["product_name"]
            pctx.name_auto_generated = bool(doc["product_context"].get("name_auto_generated", False))
        else:
            pctx.product_name = pctx.product_name.strip()
            pctx.name_auto_generated = False
        updates["product_context"] = pctx.model_dump(mode="json")

    if payload.calibration is not None:
        updates["calibration"] = payload.calibration.model_dump(mode="json")

    if payload.provenance is not None:
        updates["provenance"] = payload.provenance.model_dump(mode="json")

    if updates:
        now = datetime.now(timezone.utc)
        updates["updated_at"] = now
        await db.inspections.update_one(
            {"scan_id": scan_id},
            {
                "$set": updates,
                "$push": {
                    "review_history": {
                        "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
                        "action_type": "METADATA_UPDATED",
                        "summary": f"Updated inspection metadata/calibration/provenance ({', '.join(updates.keys())}).",
                        "actor_email": actor_user.email,
                        "actor_role": actor_user.role.value,
                        "details": {"fields": ", ".join(updates.keys())},
                        "timestamp": now,
                    }
                },
            },
        )
        await product_service.sync_product_with_inspection(db, scan_id)
        await db.audit_logs.insert_one({
            "actor_email": actor_user.email,
            "action": "SCAN_METADATA_UPDATED",
            "resource_type": "inspection",
            "resource_id": scan_id,
            "details": {"fields": list(updates.keys())},
            "timestamp": now,
        })

    return await get_inspection_by_scan_id(db, scan_id, actor_user)


async def delete_inspection(db: AsyncIOMotorDatabase, scan_id: str, actor_email: str) -> None:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0, "product_id": 1, "is_test_record": 1, "batch_id": 1})
    res = await db.inspections.delete_one({"scan_id": scan_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    storage_service.delete_scan_storage(scan_id)
    if doc and doc.get("batch_id"):
        await db.batches.update_one({"batch_id": doc["batch_id"]}, {"$pull": {"scan_ids": scan_id}})
        rem = await db.inspections.count_documents({"batch_id": doc["batch_id"]})
        if rem == 0:
            await db.batches.delete_one({"batch_id": doc["batch_id"]})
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
