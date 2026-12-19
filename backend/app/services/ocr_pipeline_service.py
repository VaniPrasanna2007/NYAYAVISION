import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.inspection import ProcessingStageStatus
from app.schemas.ocr import (
    CorrectedDeclaration,
    CorrectionHistoryItem,
    DeclarationCorrectionRequest,
    FieldExtractionStatus,
    ScanOCRResponse,
)
from app.services import inspection_service, ocr_service, product_service
from app.services.price_review import consolidate_declarations_across_sides
from app.services.declaration_service import (
    FIELD_CATALOG,
    infer_product_context_from_ocr,
)


def _build_ocr_response(doc: Dict[str, Any]) -> ScanOCRResponse:
    ocr_block = doc.get("ocr_results") or {}
    extracted = doc.get("extracted_declarations") or {}
    corrected = doc.get("corrected_declarations") or {}
    history = doc.get("correction_history") or []

    conflicts = sum(1 for v in extracted.values() if v.get("has_conflict"))
    manual_reviews = sum(
        1
        for k, v in extracted.items()
        if v.get("status") in (
            FieldExtractionStatus.CONFLICT_DETECTED.value,
            FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value,
            FieldExtractionStatus.UNREADABLE.value,
        )
        and k not in corrected
    )

    return ScanOCRResponse(
        scan_id=doc["scan_id"],
        extraction_status=doc.get("extraction_status", "OCR_EXTRACTED_NOT_VERIFIED"),
        ocr_engine=ocr_block.get("ocr_engine", "Tesseract OCR (local)"),
        ran_at=ocr_block["ran_at"],
        per_image_ocr=ocr_block.get("per_image_ocr", []),
        extracted_declarations=extracted,
        corrected_declarations=corrected,
        correction_history=history,
        conflicts_count=conflicts,
        manual_review_count=manual_reviews,
        processing_timings=doc.get("processing_timings"),
        ocr_engine_capabilities=ocr_block.get("ocr_engine_capabilities") or {},
    )


async def run_ocr_and_extraction(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    actor_email: str,
) -> ScanOCRResponse:
    scan = await inspection_service.get_inspection_by_scan_id(db, scan_id)
    from app.services.quality_gate import failure
    readable = [im for im in scan.images if not im.quality.retake_required]
    if not readable:
        from fastapi import HTTPException
        raise HTTPException(422, detail={"status": "RETAKE_REQUIRED", "images": [failure(im) for im in scan.images]})
    await inspection_service.update_processing_stage(
        db,
        scan_id,
        "ocr_extraction",
        ProcessingStageStatus.PROCESSING,
        15,
        f"Running local OCR across {len(readable)} surface(s)...",
    )
    try:
        import asyncio
        import time as _t
        t_ocr_wall = _t.perf_counter()
        total_imgs = len(readable)
        per_image_ocr = list(
            await asyncio.gather(
                *[asyncio.to_thread(ocr_service.extract_ocr_for_image, img) for img in readable]
            )
        )
        ocr_wall_ms = round((_t.perf_counter() - t_ocr_wall) * 1000.0, 1)
        await inspection_service.update_processing_stage(
            db,
            scan_id,
            "ocr_extraction",
            ProcessingStageStatus.COMPLETED,
            100,
            f"OCR complete across {total_imgs} image(s) in {ocr_wall_ms / 1000.0:.1f}s.",
        )
    except Exception as exc:
        await inspection_service.update_processing_stage(
            db, scan_id, "ocr_extraction", ProcessingStageStatus.FAILED, 0, str(exc)
        )
        raise

    mean_ocr_conf = (
        round(sum(r.mean_confidence for r in per_image_ocr) / len(per_image_ocr), 1) if per_image_ocr else 0.0
    )
    if mean_ocr_conf < 60.0 or sum(r.word_count for r in per_image_ocr) == 0:
        await inspection_service.update_processing_stage(
            db,
            scan_id,
            "ocr_extraction",
            ProcessingStageStatus.REVIEW_REQUIRED,
            100,
            f"Low OCR yield ({mean_ocr_conf}% mean conf); manual verification needed.",
        )

    await inspection_service.update_processing_stage(
        db,
        scan_id,
        "field_identification",
        ProcessingStageStatus.PROCESSING,
        40,
        "Extracting mandatory Legal Metrology declarations & cross-side conflicts...",
    )
    extracted_map = await asyncio.to_thread(consolidate_declarations_across_sides, per_image_ocr, readable)

    now = datetime.now(timezone.utc)
    ocr_ms_total = round(sum(float(getattr(item, "ocr_duration_ms", 0.0) or 0.0) for item in per_image_ocr), 1)
    engine_caps = (per_image_ocr[0].ocr_engine_capabilities if per_image_ocr else None) or ocr_service.detect_ocr_engine_capabilities()
    ocr_results_doc = {
        "ocr_engine": per_image_ocr[0].ocr_engine if per_image_ocr else "Local OCR",
        "ran_at": now,
        "ran_by": actor_email,
        "per_image_ocr": [item.model_dump(mode="json") for item in per_image_ocr],
        "ocr_engine_capabilities": engine_caps,
        "combined_raw_text": "\n\n".join(
            f"[{r.side.value.upper()} - {r.image_id}]\n{r.raw_full_text}" for r in per_image_ocr
        ),
    }
    extracted_doc = {k: v.model_dump(mode="json") for k, v in extracted_map.items()}

    # Preserve any existing manual corrections separately when OCR is re-run
    existing_doc = await db.inspections.find_one(
        {"scan_id": scan_id},
        {"corrected_declarations": 1, "correction_history": 1, "product_context": 1, "processing_timings": 1},
    )
    has_corrections = bool((existing_doc or {}).get("corrected_declarations"))
    extraction_status = "OCR_MANUALLY_CORRECTED_NOT_VERIFIED" if has_corrections else "OCR_EXTRACTED_NOT_VERIFIED"

    timings = dict((existing_doc or {}).get("processing_timings") or {})
    timings["ocr_ms"] = ocr_ms_total
    timings["total_ms"] = round(
        float(timings.get("upload_ms", 0.0))
        + float(timings.get("preprocess_ms", 0.0))
        + ocr_ms_total
        + float(timings.get("rule_engine_ms", 0.0)),
        1,
    )

    update_fields: Dict[str, Any] = {
        "status": "OCR_EXTRACTED",
        "extraction_status": extraction_status,
        "ocr_results": ocr_results_doc,
        "extracted_declarations": extracted_doc,
        "processing_timings": timings,
        "updated_at": now,
    }
    pctx = dict((existing_doc or {}).get("product_context") or {})
    pctx, cat_meta = infer_product_context_from_ocr(per_image_ocr, pctx)
    if pctx.get("name_auto_generated"):
        detected_prod = extracted_map.get("product_name")
        cand = (
            (detected_prod.meta.get("cross_side_refined_title") or detected_prod.normalized_value or detected_prod.extracted_value or "").strip()
            if detected_prod
            else ""
        )
        if len(cand) >= 3:
            pctx["product_name"] = cand[:200]
    update_fields["product_context"] = pctx
    update_fields["category_classification"] = cat_meta

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$set": update_fields,
            "$push": {
                "review_history": {
                    "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
                    "action_type": "OCR_EXTRACTION_RUN",
                    "summary": f"Ran local OCR across {len(per_image_ocr)} image(s).",
                    "actor_email": actor_email,
                    "actor_role": "inspector",
                    "details": {"images": str(len(per_image_ocr))},
                    "timestamp": now,
                }
            },
        },
    )
    found_cnt = sum(1 for v in extracted_map.values() if v.extracted_value)
    conflicts_cnt = sum(1 for v in extracted_map.values() if v.has_conflict)
    await inspection_service.update_processing_stage(
        db,
        scan_id,
        "field_identification",
        ProcessingStageStatus.REVIEW_REQUIRED if conflicts_cnt > 0 or found_cnt == 0 else ProcessingStageStatus.COMPLETED,
        100,
        f"Identified {found_cnt}/{len(extracted_map)} fields ({conflicts_cnt} cross-side conflict(s)).",
    )
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "OCR_EXTRACTION_RUN",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"images_processed": len(per_image_ocr)},
        "timestamp": now,
    })

    await product_service.sync_product_with_inspection(db, scan_id)
    updated = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    return _build_ocr_response(updated)  # type: ignore[arg-type]


async def get_scan_ocr(db: AsyncIOMotorDatabase, scan_id: str) -> ScanOCRResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    if not doc.get("ocr_results"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"OCR has not been run yet for scan '{scan_id}'. Call POST /inspections/{scan_id}/ocr first.",
        )
    return _build_ocr_response(doc)


async def save_manual_corrections(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    payload: DeclarationCorrectionRequest,
    actor_email: str,
) -> ScanOCRResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    if not doc.get("ocr_results"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Run OCR extraction before submitting manual corrections.",
        )

    valid_keys = {k for k, _ in FIELD_CATALOG}
    extracted = doc.get("extracted_declarations") or {}
    corrected = dict(doc.get("corrected_declarations") or {})
    history = list(doc.get("correction_history") or [])
    now = datetime.now(timezone.utc)

    for entry in payload.corrections:
        if entry.field_key not in valid_keys:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown declaration field_key '{entry.field_key}'",
            )
        prev_corr = corrected.get(entry.field_key, {}).get("corrected_value")
        orig_ocr = (extracted.get(entry.field_key) or {}).get("extracted_value")
        prev_val = prev_corr if prev_corr is not None else orig_ocr

        corr_rec = CorrectedDeclaration(
            field_key=entry.field_key,
            corrected_value=entry.corrected_value.strip(),
            correction_reason=entry.correction_reason.strip(),
            previous_ocr_value=orig_ocr,
            corrected_by=actor_email,
            corrected_at=now,
        )
        corrected[entry.field_key] = corr_rec.model_dump(mode="json")

        hist_rec = CorrectionHistoryItem(
            field_key=entry.field_key,
            previous_value=prev_val,
            new_value=entry.corrected_value.strip(),
            correction_reason=entry.correction_reason.strip(),
            corrected_by=actor_email,
            corrected_at=now,
        )
        history.append(hist_rec.model_dump(mode="json"))

    # Keep original ocr_results & extracted_declarations completely untouched; store corrections separately
    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$set": {
                "corrected_declarations": corrected,
                "correction_history": history,
                "extraction_status": "OCR_MANUALLY_CORRECTED_NOT_VERIFIED",
                "updated_at": now,
            },
            "$push": {
                "review_history": {
                    "action_id": f"ACT-{uuid.uuid4().hex[:8].upper()}",
                    "action_type": "DECLARATION_CORRECTED",
                    "summary": f"Saved manual correction(s) for {', '.join(c.field_key for c in payload.corrections)}.",
                    "actor_email": actor_email,
                    "actor_role": "inspector",
                    "details": {"fields": ",".join(c.field_key for c in payload.corrections)},
                    "timestamp": now,
                }
            },
        },
    )
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "DECLARATIONS_MANUALLY_CORRECTED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"fields": [c.field_key for c in payload.corrections]},
        "timestamp": now,
    })

    await product_service.sync_product_with_inspection(db, scan_id)

    # Trigger targeted rule re-evaluation ONLY for rules impacted by corrected field(s)
    from app.services import evidence_service
    if doc.get("evidence_findings"):
        corrected_keys = [c.field_key for c in payload.corrections]
        await evidence_service.reevaluate_rules_for_fields(
            db=db,
            scan_id=scan_id,
            field_keys=corrected_keys,
            actor_email=actor_email,
            actor_role="inspector",
        )

    updated = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    return _build_ocr_response(updated)  # type: ignore[arg-type]
