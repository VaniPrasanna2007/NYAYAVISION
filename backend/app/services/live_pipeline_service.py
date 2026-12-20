import asyncio
from datetime import datetime, timezone
import json
from typing import Any, AsyncGenerator, Dict, List, Optional
import uuid

from fastapi import HTTPException, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.categories import normalize_active_food_category
from app.core.config import settings
from app.schemas.auth import UserPublic, UserRole
from app.schemas.inspection import (
    CropRegion,
    InspectionStatusEnum,
    InspectorInfo,
    PackageSide,
    ProcessingStageItem,
    ProcessingStageStatus,
    ReadabilityStatus,
    ScanCreateMetadata,
    ScanImageRecord,
)
from app.schemas.live_pipeline import (
    BatchCreateRequest,
    BatchItemSummary,
    BatchRecordResponse,
    LiveScanInitResponse,
    LiveSideStatus,
    LiveStagedSideItem,
)
from app.schemas.ocr import ImageOCRResult
from app.services import (
    evidence_service,
    inspection_service,
    ocr_pipeline_service,
    ocr_service,
    product_service,
    rule_kb_service,
    storage_service,
)
from app.services.price_review import consolidate_declarations_across_sides
from app.services.preprocessing_service import preprocess_package_image

_CANONICAL_PRIMARY_SIDES: List[PackageSide] = [PackageSide.FRONT, PackageSide.BACK, PackageSide.SIDE]
_SIDE_SORT_ORDER: Dict[str, int] = {
    PackageSide.FRONT.value: 0,
    PackageSide.BACK.value: 1,
    PackageSide.SIDE.value: 2,
    PackageSide.LEFT.value: 3,
    PackageSide.RIGHT.value: 4,
    PackageSide.TOP.value: 5,
    PackageSide.BOTTOM.value: 6,
}

# Per-scan in-process lock to prevent concurrent execution from repeated clicks
_SCAN_EXECUTION_LOCKS: Dict[str, asyncio.Lock] = {}
_ACTIVE_SCAN_IDS: set[str] = set()
_ACTIVE_BATCH_TASKS: Dict[str, asyncio.Task[Any]] = {}


def _get_scan_lock(scan_id: str) -> asyncio.Lock:
    lock = _SCAN_EXECUTION_LOCKS.get(scan_id)
    if lock is None:
        lock = asyncio.Lock()
        _SCAN_EXECUTION_LOCKS[scan_id] = lock
    return lock


def _is_batch_task_running(batch_id: str) -> bool:
    t = _ACTIVE_BATCH_TASKS.get(batch_id)
    return bool(t is not None and not t.done())


def _sse(payload: Dict[str, Any]) -> str:
    payload.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
    return f"data: {json.dumps(payload, default=str)}\n\n"


def _compute_percent(completed_units: int, total_units: int) -> int:
    if total_units <= 0:
        return 0
    return min(99, max(0, round((completed_units / total_units) * 100)))


def _make_stages(
    status_map: Optional[Dict[str, tuple[ProcessingStageStatus, int, Optional[str]]]] = None,
) -> List[ProcessingStageItem]:
    status_map = status_map or {}
    items: List[ProcessingStageItem] = []
    for key, label, desc in inspection_service.STAGE_DEFINITIONS:
        st, pct, detail = status_map.get(key, (ProcessingStageStatus.PENDING, 0, None))
        items.append(
            ProcessingStageItem(
                key=key,
                label=label,
                description=desc,
                status=st,
                percent=pct,
                detail=detail,
            )
        )
    return items


async def init_live_scan(
    db: AsyncIOMotorDatabase,
    metadata: ScanCreateMetadata,
    files: List[UploadFile],
    actor_user: UserPublic,
) -> LiveScanInitResponse:
    actor_email = actor_user.email
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one product image must be uploaded.")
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

    scan_id = inspection_service._generate_scan_id()
    inspection_id = inspection_service._generate_inspection_id()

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
            {"scan_id": 1},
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
            "width": width,
            "height": height,
        })

    # Enforce sequential FRONT -> BACK -> SIDE processing order
    validated_uploads.sort(key=lambda it: _SIDE_SORT_ORDER.get(it["assignment"].side.value, 99))

    effective_is_test = bool(metadata.is_test_record or metadata.is_sample_batch)
    record_classification = (
        "SAMPLE_BATCH"
        if metadata.is_sample_batch
        else ("TEST" if metadata.is_test_record else "REAL")
    )

    product_id = await product_service.find_or_create_product_for_scan(
        db=db,
        product_name=metadata.product_context.product_name,
        brand=metadata.product_context.brand,
        category=metadata.product_context.category,
        actor_email=actor_email,
        explicit_product_id=metadata.product_id,
        is_test_record=effective_is_test,
    )

    dirs = storage_service.get_scan_dirs(scan_id)
    staged_items: List[LiveStagedSideItem] = []

    try:
        for item in validated_uploads:
            image_id = f"IMG-{uuid.uuid4().hex[:8].upper()}"
            assignment = item["assignment"]
            raw_rel = storage_service.save_bytes_confined(
                dirs["raw"] / f"{image_id}_{assignment.side.value}{item['canonical_ext']}",
                item["raw_bytes"],
            )
            staged_items.append(
                LiveStagedSideItem(
                    image_id=image_id,
                    side=assignment.side,
                    original_filename=item["safe_name"],
                    mime_type=item["mime_type"],
                    file_size_bytes=len(item["raw_bytes"]),
                    sha256=item["sha256"],
                    raw_rel_path=raw_rel,
                    width=int(item["width"]),
                    height=int(item["height"]),
                    crop=assignment.crop.model_dump(mode="json") if assignment.crop else None,
                )
            )
    except Exception:
        storage_service.delete_scan_storage(scan_id)
        raise

    ordered_sides = [s.side for s in staged_items]
    sides_state: Dict[str, LiveSideStatus] = {}
    for canonical in _CANONICAL_PRIMARY_SIDES:
        sides_state[canonical.value] = (
            LiveSideStatus.PENDING if canonical in ordered_sides else LiveSideStatus.NOT_PROVIDED
        )
    for s in ordered_sides:
        if s.value not in sides_state:
            sides_state[s.value] = LiveSideStatus.PENDING

    snapshot_id = await rule_kb_service.get_latest_snapshot_id(db)
    now = datetime.now(timezone.utc)
    inspector_obj = InspectorInfo(
        email=actor_user.email,
        full_name=actor_user.full_name,
        role=actor_user.role.value,
    ).model_dump(mode="json")

    stages = _make_stages({
        "image_capture": (
            ProcessingStageStatus.COMPLETED,
            100,
            f"Validated & safely stored {len(staged_items)} raw surface(s).",
        )
    })

    is_batch_mode = metadata.submission_mode == "batch" or bool(metadata.batch_id) or bool(metadata.sample_batch_id)
    eff_submission_mode = "batch" if is_batch_mode else "single"
    eff_batch_id = metadata.batch_id or metadata.sample_batch_id
    if eff_submission_mode == "batch" and not eff_batch_id:
        eff_batch_id = f"BAT-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    eff_batch_pos = metadata.batch_position or (1 if eff_submission_mode == "batch" else None)
    eff_batch_name = (metadata.batch_name or "").strip() or (
        f"Batch Screening ({now.strftime('%d %b %Y %H:%M')})" if eff_submission_mode == "batch" else None
    )

    doc = {
        "scan_id": scan_id,
        "inspection_id": inspection_id,
        "product_id": product_id,
        "rule_set_snapshot_id": snapshot_id,
        "status": "RAW_STAGED",
        "inspection_status": InspectionStatusEnum.OPEN.value,
        "inspector": inspector_obj,
        "inspection_date": now,
        "reopen_count": 0,
        "inspection_notes": [],
        "product_context": metadata.product_context.model_dump(mode="json"),
        "calibration": metadata.calibration.model_dump(mode="json"),
        "provenance": metadata.provenance.model_dump(mode="json") if metadata.provenance else None,
        "images": [],
        "live_staged_sides": [s.model_dump(mode="json") for s in staged_items],
        "live_side_states": {k: v.value for k, v in sides_state.items()},
        "overall_image_quality_score": 0.0,
        "overall_readability_status": ReadabilityStatus.FAIR.value,
        "duplicate_warnings": duplicate_warnings,
        "is_test_record": effective_is_test,
        "is_sample_batch": bool(metadata.is_sample_batch),
        "sample_batch_id": metadata.sample_batch_id,
        "submission_mode": eff_submission_mode,
        "batch_id": eff_batch_id,
        "batch_position": eff_batch_pos,
        "batch_name": eff_batch_name,
        "record_classification": record_classification,
        "processing_stages": [s.model_dump(mode="json") for s in stages],
        "inspector_comments": [],
        "generated_reports": [],
        "supporting_attachments": [],
        "review_history": [
            {
                "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
                "action_type": "SCAN_UPLOADED",
                "summary": f"Validated & staged {len(staged_items)} package image(s) for {'batch' if eff_submission_mode == 'batch' else 'live'} inspection.",
                "actor_email": actor_email,
                "actor_role": actor_user.role.value,
                "details": {"sides": ",".join(s.value for s in ordered_sides), **({"batch_id": eff_batch_id} if eff_batch_id else {})},
                "timestamp": now,
            }
        ],
        "created_by": actor_email,
        "created_at": now,
        "updated_at": now,
    }
    await db.inspections.insert_one(doc)

    if eff_batch_id:
        await db.batches.update_one(
            {"batch_id": eff_batch_id},
            {
                "$setOnInsert": {
                    "batch_id": eff_batch_id,
                    "batch_name": eff_batch_name or eff_batch_id,
                    "is_sample_batch": bool(metadata.is_sample_batch),
                    "is_test_record": effective_is_test,
                    "created_by": actor_email,
                    "created_at": now,
                },
                "$addToSet": {"scan_ids": scan_id},
                "$set": {"updated_at": now},
            },
            upsert=True,
        )

    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "SCAN_CREATED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"inspection_id": inspection_id, "image_count": len(staged_items), "mode": eff_submission_mode, "batch_id": eff_batch_id},
        "timestamp": now,
    })

    return LiveScanInitResponse(
        scan_id=scan_id,
        inspection_id=inspection_id,
        product_id=product_id,
        batch_id=eff_batch_id,
        batch_position=eff_batch_pos,
        product_context=metadata.product_context,
        duplicate_warnings=duplicate_warnings,
        ordered_sides=ordered_sides,
        sides_state=sides_state,
        staged_images=staged_items,
        stages=stages,
    )


async def stream_live_pipeline(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    actor_user: UserPublic,
    retry_failed_only: bool = True,
) -> AsyncGenerator[str, None]:
    lock = _get_scan_lock(scan_id)
    if lock.locked():
        yield _sse({
            "type": "pipeline_busy",
            "scan_id": scan_id,
            "message": "Inspection pipeline is already actively running for this scan.",
        })
        return

    async with lock:
        doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
        if not doc:
            yield _sse({"type": "pipeline_failed", "scan_id": scan_id, "message": f"Scan '{scan_id}' not found."})
            return

        staged_raw: List[Dict[str, Any]] = list(doc.get("live_staged_sides") or [])
        if not staged_raw:
            yield _sse({"type": "pipeline_failed", "scan_id": scan_id, "message": "No staged images found for live scan."})
            return

        staged_raw.sort(key=lambda it: _SIDE_SORT_ORDER.get(str(it.get("side", "")), 99))
        sides_state: Dict[str, str] = dict(doc.get("live_side_states") or {})
        existing_images_by_side: Dict[str, Dict[str, Any]] = {
            str(im["side"]): im for im in (doc.get("images") or []) if im.get("side")
        }
        existing_ocr_by_side: Dict[str, Dict[str, Any]] = {
            str(o["side"]): o for o in ((doc.get("ocr_results") or {}).get("per_image_ocr") or []) if o.get("side")
        }

        total_sides = len(staged_raw)
        total_units = (total_sides * 4) + 2
        completed_units = 0

        run_id = uuid.uuid4().hex[:8]
        seq_counter = {"n": 0}
        per_side_stages: Dict[str, List[Dict[str, Any]]] = dict(doc.get("live_per_side_stages") or {})

        # Track live stage list cleanly in memory and sync DB on key transitions
        stage_states: Dict[str, tuple[ProcessingStageStatus, int, Optional[str]]] = {
            "image_capture": (ProcessingStageStatus.PENDING, 0, None),
            "preprocessing": (ProcessingStageStatus.PENDING, 0, None),
            "ocr_extraction": (ProcessingStageStatus.PENDING, 0, None),
            "field_identification": (ProcessingStageStatus.PENDING, 0, None),
            "rule_engine": (ProcessingStageStatus.PENDING, 0, None),
            "result_synthesis": (ProcessingStageStatus.PENDING, 0, None),
        }

        def current_stages_json() -> List[Dict[str, Any]]:
            return [s.model_dump(mode="json") for s in _make_stages(stage_states)]

        def snapshot_active_side_stages(side_key: str) -> None:
            per_side_stages[side_key] = current_stages_json()[:4]

        def emit(payload: Dict[str, Any]) -> str:
            seq_counter["n"] += 1
            payload["run_id"] = run_id
            payload["seq"] = seq_counter["n"]
            payload.setdefault("per_side_stages", per_side_stages)
            return _sse(payload)

        yield emit({
            "type": "pipeline_started",
            "scan_id": scan_id,
            "inspection_id": doc.get("inspection_id"),
            "ordered_sides": [s["side"] for s in staged_raw],
            "sides_state": sides_state,
            "stages": current_stages_json(),
            "overall_percent": 0,
            "log": f"Starting sequential live inspection across {total_sides} surface(s): "
            + " → ".join(str(s["side"]).upper() for s in staged_raw),
        })
        await asyncio.sleep(0)

        completed_images: List[ScanImageRecord] = []
        completed_ocr: List[ImageOCRResult] = []

        # Restore previously completed sides when retrying failed step
        if retry_failed_only:
            for item in staged_raw:
                side = str(item["side"])
                if (
                    sides_state.get(side) == LiveSideStatus.COMPLETED.value
                    and side in existing_images_by_side
                    and side in existing_ocr_by_side
                ):
                    img_obj = ScanImageRecord(**existing_images_by_side[side])
                    ocr_obj = ImageOCRResult(**existing_ocr_by_side[side])
                    completed_images.append(img_obj)
                    completed_ocr.append(ocr_obj)
                    completed_units += 4
                    if side not in per_side_stages:
                        per_side_stages[side] = [
                            s.model_dump(mode="json")
                            for s in _make_stages({
                                "image_capture": (ProcessingStageStatus.COMPLETED, 100, f"{side.upper()} validated."),
                                "preprocessing": (ProcessingStageStatus.COMPLETED, 100, f"{side.upper()} quality {img_obj.quality.quality_score}/100 ({img_obj.quality.readability_status.value})."),
                                "ocr_extraction": (ProcessingStageStatus.COMPLETED, 100, f"{side.upper()} OCR: {len(ocr_obj.lines)} line(s), {ocr_obj.mean_confidence}% mean conf."),
                                "field_identification": (ProcessingStageStatus.COMPLETED, 100, f"{side.upper()} declarations preserved."),
                            })[:4]
                        ]
                    yield emit({
                        "type": "side_restored",
                        "side": side,
                        "image_id": img_obj.image_id,
                        "image": img_obj.model_dump(mode="json"),
                        "ocr_result": ocr_obj.model_dump(mode="json"),
                        "sides_state": sides_state,
                        "overall_percent": _compute_percent(completed_units, total_units),
                        "log": f"Preserved completed {side.upper()} OCR & preprocessed evidence.",
                    })
                    await asyncio.sleep(0)

        active_side: Optional[str] = None
        active_stage_key: str = "image_capture"
        last_extracted_map: Optional[Dict[str, Any]] = None
        _ACTIVE_SCAN_IDS.add(scan_id)

        try:
            import time as _t
            pending_items: List[Dict[str, Any]] = [
                item
                for item in staged_raw
                if not (
                    retry_failed_only
                    and sides_state.get(str(item["side"])) == LiveSideStatus.COMPLETED.value
                    and str(item["side"]) in existing_images_by_side
                    and str(item["side"]) in existing_ocr_by_side
                )
            ]

            if pending_items:
                # 1. Parallel Validation + OpenCV Preprocessing for all pending surfaces
                first_pending_side = str(pending_items[0]["side"])
                active_side = first_pending_side
                active_stage_key = "preprocessing"
                for item in pending_items:
                    s_key = str(item["side"])
                    sides_state[s_key] = LiveSideStatus.RUNNING.value
                stage_states["image_capture"] = (
                    ProcessingStageStatus.PROCESSING,
                    40,
                    f"Validating {len(pending_items)} package surface(s)...",
                )
                stage_states["preprocessing"] = (
                    ProcessingStageStatus.PROCESSING,
                    25,
                    f"Preprocessing {len(pending_items)} surface(s) concurrently...",
                )
                snapshot_active_side_stages(first_pending_side)
                yield emit({
                    "type": "side_active",
                    "side": first_pending_side,
                    "image_id": str(pending_items[0]["image_id"]),
                    "sides_state": sides_state,
                    "stages": current_stages_json(),
                    "overall_percent": _compute_percent(completed_units, total_units),
                    "log": f"Validating & preprocessing {len(pending_items)} surface(s) concurrently...",
                })
                await asyncio.sleep(0)

                def _validate_and_preprocess_sync(item_doc: Dict[str, Any]) -> tuple[Dict[str, Any], ScanImageRecord]:
                    sd = str(item_doc["side"])
                    iid = str(item_doc["image_id"])
                    rp = storage_service.resolve_stored_path(item_doc["raw_rel_path"])
                    rb = rp.read_bytes()
                    crop_obj = CropRegion(**item_doc["crop"]) if item_doc.get("crop") else None
                    tp0 = _t.perf_counter()
                    cropped_png, preprocessed_png, quality, geometry = preprocess_package_image(rb, crop_obj)
                    quality.preprocess_ms = round((_t.perf_counter() - tp0) * 1000.0, 1)
                    dirs = storage_service.get_scan_dirs(scan_id)
                    cropped_rel = storage_service.save_bytes_confined(dirs["cropped"] / f"{iid}_{sd}_crop.png", cropped_png)
                    preproc_rel = storage_service.save_bytes_confined(dirs["preprocessed"] / f"{iid}_{sd}_proc.png", preprocessed_png)
                    rec = ScanImageRecord(
                        image_id=iid,
                        side=PackageSide(sd),
                        original_filename=item_doc["original_filename"],
                        mime_type=item_doc["mime_type"],
                        file_size_bytes=int(item_doc["file_size_bytes"]),
                        sha256=str(item_doc["sha256"]),
                        raw_rel_path=str(item_doc["raw_rel_path"]),
                        cropped_rel_path=cropped_rel,
                        preprocessed_rel_path=preproc_rel,
                        quality=quality,
                        geometry=geometry,
                        provenance=doc.get("provenance"),
                    )
                    return item_doc, rec

                t_prep_wall0 = _t.perf_counter()
                prep_pairs = await asyncio.gather(
                    *[asyncio.to_thread(_validate_and_preprocess_sync, it) for it in pending_items]
                )
                prep_wall_ms = round((_t.perf_counter() - t_prep_wall0) * 1000.0, 1)

                for item_doc, img_rec in prep_pairs:
                    sd = img_rec.side.value
                    completed_images = [im for im in completed_images if im.side.value != sd] + [img_rec]
                completed_images.sort(key=lambda im: _SIDE_SORT_ORDER.get(im.side.value, 99))

                avg_q = round(sum(im.quality.quality_score for im in completed_images) / len(completed_images), 1)
                read_set = {im.quality.readability_status for im in completed_images}
                overall_read = (
                    ReadabilityStatus.POOR
                    if ReadabilityStatus.POOR in read_set
                    else (ReadabilityStatus.FAIR if ReadabilityStatus.FAIR in read_set else ReadabilityStatus.GOOD)
                )
                await db.inspections.update_one(
                    {"scan_id": scan_id},
                    {
                        "$set": {
                            "images": [im.model_dump(mode="json") for im in completed_images],
                            "overall_image_quality_score": avg_q,
                            "overall_readability_status": overall_read.value,
                            "updated_at": datetime.now(timezone.utc),
                        }
                    },
                )

                for _, img_rec in prep_pairs:
                    sd = img_rec.side.value
                    completed_units += 2  # image_capture + preprocessing
                    stage_states["image_capture"] = (
                        ProcessingStageStatus.COMPLETED,
                        100,
                        f"{sd.upper()} validated ({img_rec.quality.original_width_px}×{img_rec.quality.original_height_px}px).",
                    )
                    stage_states["preprocessing"] = (
                        ProcessingStageStatus.REVIEW_REQUIRED
                        if img_rec.quality.readability_status == ReadabilityStatus.POOR
                        else ProcessingStageStatus.COMPLETED,
                        100,
                        f"{sd.upper()} quality {img_rec.quality.quality_score}/100 ({img_rec.quality.readability_status.value}).",
                    )
                    snapshot_active_side_stages(sd)
                    yield emit({
                        "type": "side_preprocessed",
                        "stage_key": "preprocessing",
                        "status": "COMPLETED",
                        "side": sd,
                        "image_id": img_rec.image_id,
                        "image": img_rec.model_dump(mode="json"),
                        "sides_state": sides_state,
                        "stages": current_stages_json(),
                        "overall_percent": _compute_percent(completed_units, total_units),
                        "log": f"[{sd.upper()}] Preprocessed ({img_rec.quality.quality_score}/100, {img_rec.quality.readability_status.value}).",
                    })
                    await asyncio.sleep(0)

                from app.services.quality_gate import failure
                rejected = [failure(rec) for _, rec in prep_pairs if rec.quality.retake_required]
                if rejected:
                    await db.inspections.update_one({"scan_id": scan_id}, {"$set": {"retake_required": rejected}})
                    for rejection in rejected:
                        yield emit({"type": "retake_required", **rejection, "log": rejection["reason"]})
                    prep_pairs = [(item, rec) for item, rec in prep_pairs if not rec.quality.retake_required]
                    if not prep_pairs:
                        raise RuntimeError("RETAKE_REQUIRED: " + rejected[0]["reason"])

                # 2. Stage A — Fast Concurrent Initial OCR across all pending surfaces (~10-22s wall time)
                active_stage_key = "ocr_extraction"
                stage_states["ocr_extraction"] = (
                    ProcessingStageStatus.PROCESSING,
                    30,
                    f"Stage A: Fast concurrent OCR scan across {len(prep_pairs)} surface(s)...",
                )
                snapshot_active_side_stages(first_pending_side)
                yield emit({
                    "type": "stage_update",
                    "stage_key": "ocr_extraction",
                    "status": "RUNNING",
                    "side": first_pending_side,
                    "image_id": str(pending_items[0]["image_id"]),
                    "stages": current_stages_json(),
                    "overall_percent": _compute_percent(completed_units, total_units),
                    "log": f"Stage A: Running concurrent optical OCR across {len(prep_pairs)} surface(s)...",
                })
                await asyncio.sleep(0)

                t_stage_a0 = _t.perf_counter()
                pending_recs = [rec for _, rec in prep_pairs]
                ocr_overridden = (
                    ocr_service.extract_ocr_for_image is not getattr(ocr_service, "_DEFAULT_EXTRACT_OCR", None)
                )

                if ocr_overridden:
                    stage_b_results = list(
                        await asyncio.gather(
                            *[asyncio.to_thread(ocr_service.extract_ocr_for_image, rec) for rec in pending_recs],
                            return_exceptions=True,
                        )
                    )
                    stage_a_ms = round((_t.perf_counter() - t_stage_a0) * 1000.0, 1)
                    stage_b_ms = 0.0
                else:
                    stage_a_results = list(
                        await asyncio.gather(
                            *[asyncio.to_thread(ocr_service.extract_ocr_stage_a, rec) for rec in pending_recs],
                            return_exceptions=True,
                        )
                    )
                    stage_a_ms = round((_t.perf_counter() - t_stage_a0) * 1000.0, 1)

                    valid_a = [r for r in stage_a_results if isinstance(r, ImageOCRResult)]
                    if valid_a:
                        stage_a_all_ocr = list(completed_ocr)
                        for a_res in valid_a:
                            stage_a_all_ocr = [o for o in stage_a_all_ocr if o.side.value != a_res.side.value] + [a_res]
                        stage_a_all_ocr.sort(key=lambda o: _SIDE_SORT_ORDER.get(o.side.value, 99))

                        stage_a_decl_map = await asyncio.to_thread(
                            consolidate_declarations_across_sides,
                            stage_a_all_ocr,
                            completed_images,
                        )
                        stage_a_decl_doc = {k: v.model_dump(mode="json") for k, v in stage_a_decl_map.items()}
                        missing_after_a = {
                            k
                            for k in ("product_name", "manufacturer_name", "manufacturer_address", "net_quantity", "mrp", "unit_sale_price", "mfg_pack_date", "best_before_expiry", "consumer_care", "packer_details")
                            if not stage_a_decl_map.get(k) or not stage_a_decl_map[k].extracted_value or float(stage_a_decl_map[k].confidence or 0.0) < settings.OCR_LOW_CONFIDENCE_THRESHOLD
                        }

                        # Emit fast Stage A Initial Results immediately so UI updates live before Stage B finishes
                        yield emit({
                            "type": "stage_a_initial_results",
                            "stage_key": "ocr_extraction",
                            "status": "RUNNING",
                            "phase_label": "INITIAL RESULTS",
                            "stage_a_ms": stage_a_ms,
                            "sides_state": sides_state,
                            "extracted_declarations": stage_a_decl_doc,
                            "per_image_ocr": [o.model_dump(mode="json") for o in stage_a_all_ocr],
                            "stages": current_stages_json(),
                            "overall_percent": _compute_percent(completed_units + len(prep_pairs) // 2, total_units),
                            "log": f"Stage A initial results ready in {stage_a_ms / 1000.0:.1f}s ({sum(1 for v in stage_a_decl_map.values() if v.extracted_value)} initial field(s)); refining missing/low-conf regions...",
                        })
                        await asyncio.sleep(0)
                    else:
                        missing_after_a = {"mrp", "net_quantity", "manufacturer_address"}

                    # 3. Stage B — Selective Concurrent Refinement ONLY when declarations are missing or <85%
                    t_stage_b0 = _t.perf_counter()
                    if missing_after_a:
                        async def _refine_one(rec_item: ScanImageRecord, res_or_err: Any) -> Any:
                            if isinstance(res_or_err, BaseException):
                                return res_or_err
                            return await asyncio.to_thread(
                                ocr_service.extract_ocr_stage_b_refine, rec_item, res_or_err, missing_after_a
                            )

                        stage_b_results = list(
                            await asyncio.gather(
                                *[_refine_one(rec, r) for rec, r in zip(pending_recs, stage_a_results)],
                                return_exceptions=True,
                            )
                        )
                    else:
                        stage_b_results = stage_a_results
                    stage_b_ms = round((_t.perf_counter() - t_stage_b0) * 1000.0, 1)

                ocr_wall_total = round(stage_a_ms + stage_b_ms, 1)
                existing_timings = dict(doc.get("processing_timings") or {})
                upload_ms_val = float(existing_timings.get("upload_ms", 0.0) or 0.0)

                for idx_sb, (rec_item, ocr_or_err) in enumerate(zip(pending_recs, stage_b_results)):
                    sd = rec_item.side.value
                    iid = rec_item.image_id
                    active_side = sd
                    if idx_sb > 0:
                        snapshot_active_side_stages(sd)
                        yield emit({
                            "type": "side_active",
                            "side": sd,
                            "image_id": iid,
                            "sides_state": sides_state,
                            "stages": current_stages_json(),
                            "overall_percent": _compute_percent(completed_units, total_units),
                            "log": f"Active target automatically switched to {sd.upper()} package surface.",
                        })
                        await asyncio.sleep(0)

                    if isinstance(ocr_or_err, BaseException):
                        active_stage_key = "ocr_extraction"
                        raise ocr_or_err

                    ocr_res = ocr_or_err
                    completed_ocr = [o for o in completed_ocr if o.side.value != sd] + [ocr_res]
                    completed_ocr.sort(key=lambda o: _SIDE_SORT_ORDER.get(o.side.value, 99))

                    extracted_map = await asyncio.to_thread(
                        consolidate_declarations_across_sides,
                        completed_ocr,
                        completed_images,
                    )
                    last_extracted_map = extracted_map
                    extracted_doc = {k: v.model_dump(mode="json") for k, v in extracted_map.items()}
                    now_ocr = datetime.now(timezone.utc)

                    completed_units += 1  # ocr_extraction
                    ocr_stage_st = (
                        ProcessingStageStatus.REVIEW_REQUIRED
                        if ocr_res.word_count == 0 or ocr_res.mean_confidence < 60.0
                        else ProcessingStageStatus.COMPLETED
                    )
                    stage_states["ocr_extraction"] = (
                        ocr_stage_st,
                        100,
                        f"{sd.upper()} OCR: {len(ocr_res.lines)} line(s), {ocr_res.mean_confidence}% mean conf.",
                    )
                    snapshot_active_side_stages(sd)
                    yield emit({
                        "type": "side_ocr_completed",
                        "stage_key": "ocr_extraction",
                        "status": "COMPLETED",
                        "side": sd,
                        "image_id": iid,
                        "ocr_result": ocr_res.model_dump(mode="json"),
                        "stages": current_stages_json(),
                        "overall_percent": _compute_percent(completed_units, total_units),
                        "log": f"[{sd.upper()}] Final OCR ({len(ocr_res.lines)} boxes, {ocr_res.word_count} words, {ocr_res.mean_confidence}% mean conf).",
                    })

                    sides_state[sd] = LiveSideStatus.COMPLETED.value
                    completed_units += 1  # field_identification
                    identified_on_side = [
                        {
                            "field_key": k,
                            "label": v.label,
                            "status": v.status.value,
                            "extracted_value": v.extracted_value,
                            "confidence": v.confidence,
                            "primary_side": v.primary_side.value if v.primary_side else None,
                            "primary_bbox": v.primary_bbox,
                            "primary_original_bbox": v.primary_original_bbox,
                        }
                        for k, v in extracted_map.items()
                        if v.extracted_value and (v.primary_side and v.primary_side.value == sd)
                    ]
                    found_cnt = sum(1 for v in extracted_map.values() if v.extracted_value)
                    conflicts_cnt = sum(1 for v in extracted_map.values() if v.has_conflict)
                    stage_states["field_identification"] = (
                        ProcessingStageStatus.REVIEW_REQUIRED if conflicts_cnt > 0 else ProcessingStageStatus.COMPLETED,
                        100,
                        f"{sd.upper()} complete: {len(identified_on_side)} on surface ({found_cnt} total mapped).",
                    )
                    snapshot_active_side_stages(sd)
                    await db.inspections.update_one(
                        {"scan_id": scan_id},
                        {
                            "$set": {
                                "status": "OCR_EXTRACTED",
                                "extraction_status": "OCR_EXTRACTED_NOT_VERIFIED",
                                "ocr_results": {
                                    "ocr_engine": completed_ocr[0].ocr_engine if completed_ocr else "PaddleOCR (PP-OCRv4 local ONNX)",
                                    "ran_at": now_ocr,
                                    "ran_by": actor_user.email,
                                    "per_image_ocr": [o.model_dump(mode="json") for o in completed_ocr],
                                    "ocr_engine_capabilities": completed_ocr[0].ocr_engine_capabilities if completed_ocr else {},
                                    "combined_raw_text": "\n\n".join(
                                        f"[{r.side.value.upper()} - {r.image_id}]\n{r.raw_full_text}" for r in completed_ocr
                                    ),
                                },
                                "extracted_declarations": extracted_doc,
                                "processing_timings": {
                                    "upload_ms": upload_ms_val,
                                    "preprocess_ms": prep_wall_ms,
                                    "stage_a_ms": stage_a_ms,
                                    "stage_b_ms": stage_b_ms,
                                    "ocr_ms": ocr_wall_total,
                                    "rule_engine_ms": float(existing_timings.get("rule_engine_ms", 0.0) or 0.0),
                                    "total_ms": round(upload_ms_val + prep_wall_ms + ocr_wall_total, 1),
                                },
                                f"live_side_states.{sd}": LiveSideStatus.COMPLETED.value,
                                f"live_per_side_stages.{sd}": per_side_stages[sd],
                                "live_overall_percent": _compute_percent(completed_units, total_units),
                                "live_active_stage_key": "field_identification",
                                "live_processing_side": sd,
                                "updated_at": now_ocr,
                            }
                        },
                    )
                    yield emit({
                        "type": "side_completed",
                        "stage_key": "field_identification",
                        "status": "COMPLETED",
                        "side": sd,
                        "image_id": iid,
                        "sides_state": sides_state,
                        "extracted_declarations": extracted_doc,
                        "identified_on_side": identified_on_side,
                        "stages": current_stages_json(),
                        "overall_percent": _compute_percent(completed_units, total_units),
                        "log": f"[{sd.upper()}] Completed surface extraction ({len(identified_on_side)} tagged on {sd.upper()}).",
                    })
                    await asyncio.sleep(0)

            # All uploaded sides finished -> infer product category/is_food & refine product name
            active_side = None
            from app.services.declaration_service import infer_product_context_from_ocr
            pctx = dict(doc.get("product_context") or {})
            pctx, cat_meta = infer_product_context_from_ocr(completed_ocr, pctx)
            if pctx.get("name_auto_generated"):
                final_map = last_extracted_map or await asyncio.to_thread(
                    consolidate_declarations_across_sides,
                    completed_ocr,
                    completed_images,
                )
                det = final_map.get("product_name")
                cand = (
                    (det.meta.get("cross_side_refined_title") or det.normalized_value or det.extracted_value or "").strip()
                    if det
                    else ""
                )
                if len(cand) >= 3:
                    pctx["product_name"] = cand[:200]
            await db.inspections.update_one(
                {"scan_id": scan_id},
                {"$set": {"product_context": pctx, "category_classification": cat_meta}},
            )
            await product_service.sync_product_with_inspection(db, scan_id)

            # Consolidate Stages 1-4 descriptions accurately across all completed surfaces before Rule Engine
            done_sides_label = ", ".join(im.side.value.upper() for im in completed_images)
            total_lines_all = sum(len(o.lines) for o in completed_ocr)
            avg_q_all = round(sum(im.quality.quality_score for im in completed_images) / len(completed_images), 1) if completed_images else 0.0
            avg_ocr_all = round(sum(o.mean_confidence for o in completed_ocr) / len(completed_ocr), 1) if completed_ocr else 0.0
            stage_states["image_capture"] = (
                ProcessingStageStatus.COMPLETED,
                100,
                f"Validated {len(completed_images)} surface(s): {done_sides_label}.",
            )
            stage_states["preprocessing"] = (
                ProcessingStageStatus.COMPLETED,
                100,
                f"Mean quality across {done_sides_label}: {avg_q_all}/100.",
            )
            stage_states["ocr_extraction"] = (
                ProcessingStageStatus.COMPLETED,
                100,
                f"OCR across {done_sides_label}: {total_lines_all} line(s), {avg_ocr_all}% mean conf.",
            )

            # --- 5. Preliminary Legal Rule Evaluation (only after all uploaded sides finish OCR) ---
            active_stage_key = "rule_engine"
            stage_states["rule_engine"] = (
                ProcessingStageStatus.PROCESSING,
                35,
                "Evaluating consolidated declarations against Legal Metrology (Packaged Commodities) Rules, 2011...",
            )
            yield emit({
                "type": "stage_update",
                "stage_key": "rule_engine",
                "status": "RUNNING",
                "stages": current_stages_json(),
                "overall_percent": _compute_percent(completed_units, total_units),
                "log": "All uploaded package sides processed. Running Preliminary Legal Metrology Rule Engine...",
            })
            await asyncio.sleep(0)

            ev_workspace = await evidence_service.evaluate_scan_evidence(
                db=db,
                scan_id=scan_id,
                actor_email=actor_user.email,
                actor_role=actor_user.role.value,
            )
            completed_units += 1
            stage_states["rule_engine"] = (
                ProcessingStageStatus.COMPLETED,
                100,
                f"Evaluated {ev_workspace.summary.total_findings} rules (PENDING_LEGAL_REVIEW preserved).",
            )
            yield emit({
                "type": "stage_update",
                "stage_key": "rule_engine",
                "status": "COMPLETED",
                "stages": current_stages_json(),
                "overall_percent": _compute_percent(completed_units, total_units),
                "log": (
                    f"Rule Engine complete: {ev_workspace.summary.verified_count} Pass, "
                    f"{ev_workspace.summary.potential_issue_count} Issue, "
                    f"{ev_workspace.summary.review_required_count} Review Required, "
                    f"{ev_workspace.summary.not_detected_count} Not Detected, "
                    f"{ev_workspace.summary.not_applicable_count} N/A."
                ),
            })
            await asyncio.sleep(0)

            # --- 6. Result Synthesis and Report Preparation ---
            active_stage_key = "result_synthesis"
            stage_states["result_synthesis"] = (
                ProcessingStageStatus.PROCESSING,
                70,
                "Compiling evidence references, confidence metrics & report readiness...",
            )
            yield emit({
                "type": "stage_update",
                "stage_key": "result_synthesis",
                "status": "RUNNING",
                "stages": current_stages_json(),
                "overall_percent": _compute_percent(completed_units, total_units),
                "log": "Synthesizing consolidated evidence workspace and report summary...",
            })
            await asyncio.sleep(0)

            final_scan = await inspection_service.get_inspection_by_scan_id(db, scan_id, actor_user=actor_user)
            final_ocr = await ocr_pipeline_service.get_scan_ocr(db, scan_id)

            has_attention = (
                ev_workspace.summary.potential_issue_count > 0
                or ev_workspace.summary.review_required_count > 0
                or ev_workspace.summary.not_detected_count > 0
            )
            stage_states["result_synthesis"] = (
                ProcessingStageStatus.REVIEW_REQUIRED if has_attention else ProcessingStageStatus.COMPLETED,
                100,
                f"Preliminary synthesis complete ({ev_workspace.summary.total_findings} rule findings ready).",
            )
            await db.inspections.update_one(
                {"scan_id": scan_id},
                {
                    "$set": {
                        "processing_stages": current_stages_json(),
                        "live_per_side_stages": per_side_stages,
                        "live_overall_percent": 100,
                        "live_active_stage_key": "result_synthesis",
                        "live_processing_side": None,
                        "live_pipeline_error": None,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )
            if doc.get("batch_id"):
                await db.batches.update_one(
                    {"batch_id": doc["batch_id"]},
                    {"$set": {"updated_at": datetime.now(timezone.utc)}},
                )
            final_scan = await inspection_service.get_inspection_by_scan_id(db, scan_id, actor_user=actor_user)

            yield emit({
                "type": "pipeline_completed",
                "scan_id": scan_id,
                "inspection_id": final_scan.inspection_id,
                "sides_state": sides_state,
                "stages": current_stages_json(),
                "overall_percent": 100,
                "scan": final_scan.model_dump(mode="json"),
                "ocr": final_ocr.model_dump(mode="json"),
                "evidence": ev_workspace.model_dump(mode="json"),
                "log": f"Inspection {final_scan.inspection_id or scan_id} reached terminal synthesis state cleanly.",
            })
        except Exception as exc:
            err_msg = str(exc)
            if active_side:
                sides_state[active_side] = LiveSideStatus.FAILED.value
            stage_states[active_stage_key] = (ProcessingStageStatus.FAILED, 0, err_msg)
            if active_side:
                snapshot_active_side_stages(active_side)
            await db.inspections.update_one(
                {"scan_id": scan_id},
                {
                    "$set": {
                        "status": "PIPELINE_FAILED",
                        "live_pipeline_error": err_msg,
                        "live_side_states": sides_state,
                        "live_per_side_stages": per_side_stages,
                        "processing_stages": current_stages_json(),
                        "live_overall_percent": _compute_percent(completed_units, total_units),
                        "live_active_stage_key": active_stage_key,
                        "live_processing_side": active_side,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )
            if doc.get("batch_id"):
                await db.batches.update_one(
                    {"batch_id": doc["batch_id"]},
                    {"$set": {"updated_at": datetime.now(timezone.utc)}},
                )
            yield emit({
                "type": "pipeline_failed",
                "scan_id": scan_id,
                "stage_key": active_stage_key,
                "failed_side": active_side,
                "sides_state": sides_state,
                "stages": current_stages_json(),
                "completed_sides": [
                    str(it["side"])
                    for it in staged_raw
                    if sides_state.get(str(it["side"])) == LiveSideStatus.COMPLETED.value
                ],
                "overall_percent": _compute_percent(completed_units, total_units),
                "message": err_msg,
                "log": f"FAILED during {active_stage_key}" + (f" ({active_side.upper()})" if active_side else "") + f": {err_msg}",
            })
        finally:
            _ACTIVE_SCAN_IDS.discard(scan_id)


async def _hydrate_batch_response(
    db: AsyncIOMotorDatabase,
    batch_doc: Dict[str, Any],
) -> BatchRecordResponse:
    batch_id = batch_doc["batch_id"]
    batch_active = _is_batch_task_running(batch_id)
    insp_docs = (
        await db.inspections.find({"batch_id": batch_id}, {"_id": 0})
        .sort([("batch_position", 1), ("created_at", 1)])
        .to_list(length=100)
    )
    items: List[BatchItemSummary] = []
    completed_cnt = 0
    failed_cnt = 0
    processing_cnt = 0
    interrupted_cnt = 0

    for idx, d in enumerate(insp_docs, start=1):
        sid = d["scan_id"]
        findings = d.get("evidence_findings") or []
        images = d.get("images") or []
        staged = d.get("live_staged_sides") or []
        sides = [PackageSide(im["side"]) for im in images if im.get("side")] or [
            PackageSide(s["side"]) for s in staged if s.get("side")
        ]
        st = str(d.get("status") or "OPEN")
        has_failed = st == "PIPELINE_FAILED" or any(
            str(s.get("status", "")).upper() == "FAILED" for s in (d.get("processing_stages") or [])
        )
        is_completed = st == "EVIDENCE_EVALUATED" or len(findings) > 0
        is_scan_running = sid in _ACTIVE_SCAN_IDS
        side_states = d.get("live_side_states") or {}
        has_partial_progress = bool(images) or bool(d.get("ocr_results")) or any(
            v in ("RUNNING", "COMPLETED", "FAILED") for v in side_states.values()
        )

        if has_failed:
            failed_cnt += 1
            item_state = "FAILED"
            pct = int(d.get("live_overall_percent") or 0)
        elif is_completed:
            completed_cnt += 1
            item_state = "COMPLETED"
            pct = 100
        elif is_scan_running or batch_active:
            processing_cnt += 1
            item_state = "PROCESSING" if is_scan_running else "QUEUED"
            pct = int(d.get("live_overall_percent") or 0)
        elif has_partial_progress:
            interrupted_cnt += 1
            item_state = "INTERRUPTED"
            pct = int(d.get("live_overall_percent") or 0)
        else:
            interrupted_cnt += 1
            item_state = "QUEUED"
            pct = 0

        items.append(
            BatchItemSummary(
                scan_id=sid,
                inspection_id=d.get("inspection_id"),
                batch_position=int(d.get("batch_position") or idx),
                product_name=(d.get("product_context") or {}).get("product_name") or sid,
                brand=(d.get("product_context") or {}).get("brand"),
                category=(d.get("product_context") or {}).get("category") or "retail_non_food",
                status=st,
                inspection_status=str(d.get("inspection_status") or "OPEN"),
                item_state=item_state,
                overall_percent=pct,
                active_stage_key=d.get("live_active_stage_key"),
                processing_side=d.get("live_processing_side"),
                image_count=len(images) or len(staged),
                sides=sides,
                verified_count=sum(
                    1
                    for f in findings
                    if str(getattr(f.get("visual_indicator"), "value", f.get("visual_indicator")) or "").upper()
                    in ("PASS", "VERIFIED")
                ),
                potential_issue_count=sum(
                    1
                    for f in findings
                    if str(getattr(f.get("visual_indicator"), "value", f.get("visual_indicator")) or "").upper()
                    == "POTENTIAL_ISSUE"
                ),
                review_required_count=sum(
                    1
                    for f in findings
                    if str(getattr(f.get("visual_indicator"), "value", f.get("visual_indicator")) or "").upper()
                    in ("REVIEW_REQUIRED", "UNREADABLE")
                ),
                not_detected_count=sum(
                    1
                    for f in findings
                    if str(getattr(f.get("visual_indicator"), "value", f.get("visual_indicator")) or "").upper()
                    == "NOT_DETECTED"
                ),
                not_applicable_count=sum(
                    1
                    for f in findings
                    if str(getattr(f.get("visual_indicator"), "value", f.get("visual_indicator")) or "").upper()
                    == "NOT_APPLICABLE"
                ),
                is_sample_batch=bool(d.get("is_sample_batch", False)),
                error_message=d.get("live_pipeline_error"),
                created_at=d.get("created_at"),
            )
        )

    return BatchRecordResponse(
        batch_id=batch_id,
        batch_name=batch_doc.get("batch_name") or batch_id,
        is_sample_batch=bool(batch_doc.get("is_sample_batch", False)),
        is_test_record=bool(batch_doc.get("is_test_record", False)),
        created_by=batch_doc["created_by"],
        created_at=batch_doc["created_at"],
        updated_at=batch_doc.get("updated_at") or batch_doc["created_at"],
        total_items=len(items),
        completed_count=completed_cnt,
        failed_count=failed_cnt,
        processing_count=processing_cnt,
        interrupted_count=interrupted_cnt,
        is_active_in_backend=batch_active,
        items=items,
    )


async def create_batch(
    db: AsyncIOMotorDatabase,
    payload: BatchCreateRequest,
    actor_user: UserPublic,
) -> BatchRecordResponse:
    now = datetime.now(timezone.utc)
    batch_id = f"BAT-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    batch_name = (payload.batch_name or "").strip() or f"Batch Screening ({now.strftime('%d %b %Y %H:%M')})"
    doc = {
        "batch_id": batch_id,
        "batch_name": batch_name,
        "is_sample_batch": bool(payload.is_sample_batch),
        "is_test_record": bool(payload.is_sample_batch),
        "planned_count": payload.planned_count,
        "scan_ids": [],
        "created_by": actor_user.email,
        "created_at": now,
        "updated_at": now,
    }
    await db.batches.insert_one(doc)
    return await _hydrate_batch_response(db, doc)


async def list_batches(
    db: AsyncIOMotorDatabase,
    actor_user: UserPublic,
    limit: int = 20,
    include_sample: bool = True,
) -> List[BatchRecordResponse]:
    q: Dict[str, Any] = {}
    if actor_user.role == UserRole.INSPECTOR:
        q["created_by"] = actor_user.email
    if not include_sample:
        q["is_sample_batch"] = {"$ne": True}
    docs = await db.batches.find(q, {"_id": 0}).sort([("created_at", -1), ("batch_id", -1)]).to_list(length=limit)
    out: List[BatchRecordResponse] = []
    for bdoc in docs:
        resp = await _hydrate_batch_response(db, bdoc)
        if resp.total_items > 0:
            out.append(resp)
    return out


async def get_batch_by_id(
    db: AsyncIOMotorDatabase,
    batch_id: str,
    actor_user: UserPublic,
) -> BatchRecordResponse:
    bdoc = await db.batches.find_one({"batch_id": batch_id}, {"_id": 0})
    if not bdoc:
        # Fallback: reconstruct from db.inspections in case inspections share batch_id or sample_batch_id
        insp = await db.inspections.find_one({"$or": [{"batch_id": batch_id}, {"sample_batch_id": batch_id}]}, {"_id": 0})
        if not insp:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Batch '{batch_id}' not found")
        if actor_user.role == UserRole.INSPECTOR and insp.get("created_by") != actor_user.email:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to batch record")
        bdoc = {
            "batch_id": batch_id,
            "batch_name": insp.get("batch_name") or batch_id,
            "is_sample_batch": bool(insp.get("is_sample_batch", False)),
            "is_test_record": bool(insp.get("is_test_record", False)),
            "created_by": insp.get("created_by") or actor_user.email,
            "created_at": insp.get("created_at") or datetime.now(timezone.utc),
            "updated_at": insp.get("updated_at") or datetime.now(timezone.utc),
        }
    elif actor_user.role == UserRole.INSPECTOR and bdoc.get("created_by") != actor_user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to batch record")
    return await _hydrate_batch_response(db, bdoc)


async def start_batch_background(
    db: AsyncIOMotorDatabase,
    batch_id: str,
    actor_user: UserPublic,
    retry_failed_only: bool = True,
) -> BatchRecordResponse:
    """Launch genuinely backend-managed async execution (max 2 parallel workers) for non-completed items in a batch."""
    bdoc = await db.batches.find_one({"batch_id": batch_id}, {"_id": 0})
    if not bdoc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Batch '{batch_id}' not found")
    if actor_user.role == UserRole.INSPECTOR and bdoc.get("created_by") != actor_user.email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to batch record")

    if _is_batch_task_running(batch_id):
        return await _hydrate_batch_response(db, bdoc)

    insp_docs = (
        await db.inspections.find({"batch_id": batch_id}, {"_id": 0, "scan_id": 1, "status": 1, "evidence_findings": 1})
        .sort([("batch_position", 1), ("created_at", 1)])
        .to_list(length=100)
    )
    pending_scan_ids = [
        d["scan_id"]
        for d in insp_docs
        if str(d.get("status") or "OPEN") != "EVIDENCE_EVALUATED" and not d.get("evidence_findings")
    ]
    if not pending_scan_ids:
        return await _hydrate_batch_response(db, bdoc)

    async def _run_batch_worker() -> None:
        sem = asyncio.Semaphore(2)

        async def _run_one(sid: str) -> None:
            async with sem:
                async for _ in stream_live_pipeline(db, sid, actor_user, retry_failed_only=retry_failed_only):
                    pass

        try:
            await asyncio.gather(*[_run_one(sid) for sid in pending_scan_ids], return_exceptions=True)
        finally:
            await db.batches.update_one(
                {"batch_id": batch_id},
                {"$set": {"updated_at": datetime.now(timezone.utc)}},
            )
            _ACTIVE_BATCH_TASKS.pop(batch_id, None)

    task = asyncio.create_task(_run_batch_worker())
    _ACTIVE_BATCH_TASKS[batch_id] = task
    await asyncio.sleep(0)
    return await _hydrate_batch_response(db, bdoc)
