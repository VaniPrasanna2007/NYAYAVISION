from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.evidence import (
    EvidenceFinding,
    EvidenceOccurrenceRef,
    EvidenceSummaryCounts,
    EvidenceWorkspaceResponse,
    FindingStatusUpdateRequest,
    InspectorComment,
    InspectorCommentCreateRequest,
    ReviewActionHistoryItem,
    VisualIndicator,
)
from app.schemas.ocr import FieldExtractionStatus
from app.services import product_service, rule_kb_service


def _effective_field_info(
    field_key: str,
    extracted: Dict[str, Any],
    corrected: Dict[str, Any],
) -> Tuple[Optional[str], Optional[str], Optional[float], Optional[str], Optional[str], Optional[List[int]], Optional[List[int]], str, Dict[str, str], List[EvidenceOccurrenceRef]]:
    ext = extracted.get(field_key) or {}
    corr = corrected.get(field_key)
    eff_val = corr["corrected_value"] if corr else ext.get("normalized_value") or ext.get("extracted_value")
    raw_ocr = ext.get("extracted_value")
    conf = ext.get("confidence")
    img_id = ext.get("primary_image_id")
    side = ext.get("primary_side")
    bbox_pre = ext.get("primary_bbox")
    bbox_orig = ext.get("primary_original_bbox") or bbox_pre
    ext_status = ext.get("status", FieldExtractionStatus.NOT_FOUND.value)
    meta = ext.get("meta") or {}

    occ_refs = [
        EvidenceOccurrenceRef(
            image_id=o["image_id"],
            side=o["side"],
            bbox_original=o.get("original_bbox") or o["bbox"],
            bbox_preprocessed=o["bbox"],
            ocr_text=o["raw_text"],
            ocr_confidence=o["confidence"],
        )
        for o in ext.get("occurrences", [])
    ]
    return eff_val, raw_ocr, conf, img_id, side, bbox_orig, bbox_pre, ext_status, meta, occ_refs


def _evaluate_single_rule(
    idx: int,
    rule_doc: Dict[str, Any],
    snapshot_id: str,
    scan_doc: Dict[str, Any],
) -> Optional[EvidenceFinding]:
    """Deterministically map a frozen Legal Metrology rule onto OCR & quality evidence."""
    if not rule_kb_service.is_rule_currently_effective(rule_doc):
        return None

    rule_id = rule_doc["rule_id"]
    src_ref = rule_kb_service.build_finding_source_reference(rule_doc, snapshot_id)
    extracted = scan_doc.get("extracted_declarations") or {}
    corrected = scan_doc.get("corrected_declarations") or {}
    pctx = scan_doc.get("product_context") or {}
    cal = scan_doc.get("calibration") or {}
    images = scan_doc.get("images") or []
    first_img = images[0] if images else None

    def make_finding(
        indicator: VisualIndicator,
        message: str,
        decl_key: Optional[str] = None,
        fallback_img: Optional[Dict[str, Any]] = None,
    ) -> EvidenceFinding:
        eff_val = raw_ocr = img_id = side = bbox_orig = bbox_pre = conf = None
        occ_refs: List[EvidenceOccurrenceRef] = []
        if decl_key:
            eff_val, raw_ocr, conf, img_id, side, bbox_orig, bbox_pre, _, _, occ_refs = _effective_field_info(
                decl_key, extracted, corrected
            )
        if not img_id and fallback_img:
            img_id = fallback_img["image_id"]
            side = fallback_img["side"]

        return EvidenceFinding(
            finding_id=f"FND-{idx:02d}",
            rule_id=rule_id,
            rule_number_subrule=rule_doc["rule_number_subrule"],
            rule_title=rule_doc["rule_title"],
            visual_indicator=indicator,
            automated_indicator=indicator,
            declaration_key=decl_key,
            effective_value=eff_val,
            ocr_text=raw_ocr,
            ocr_confidence=conf,
            evidence_image_id=img_id,
            evidence_side=side,
            evidence_bbox_original=bbox_orig,
            evidence_bbox_preprocessed=bbox_pre,
            additional_occurrences=occ_refs,
            message=message,
            source_reference=src_ref,
        )

    # Small pack exemption check (Rule 26(a) except pan masala)
    is_small_exempt = bool(pctx.get("is_small_pack")) and not bool(pctx.get("is_pan_masala"))

    if rule_id == "LM-PCR-R3-SCOPE":
        return make_finding(
            VisualIndicator.PASS,
            "Retail Chapter II scope active; verify package is not industrial/institutional or >25 kg/25 L.",
            decl_key="net_quantity",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R26-EXEMPT":
        if pctx.get("is_pan_masala"):
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Pan Masala is excluded from Rule 26(a) small-pack exemption w.e.f. 01.02.2026 (G.S.R. 881(E)); full declarations apply.",
                decl_key="net_quantity",
                fallback_img=first_img,
            )
        if is_small_exempt:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Small-pack flag active (<=10g/10ml): general declarations may qualify for Rule 26(a) exemption; verify physical net quantity.",
                decl_key="net_quantity",
                fallback_img=first_img,
            )
        return make_finding(
            VisualIndicator.NOT_APPLICABLE,
            "Standard retail pack (Rule 26(a) small-pack exemption does not apply).",
            decl_key="net_quantity",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R6-1A":
        if pctx.get("is_food"):
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Food article: per Rule 6(1)(a) Explanation III, FSSAI Act 2006 labeling rules govern manufacturer/packer details.",
                decl_key="manufacturer_address",
                fallback_img=first_img,
            )
        if is_small_exempt:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Small pack <=10g/10ml may qualify for Rule 26(a) exemption; verify physically.",
                decl_key="manufacturer_address",
                fallback_img=first_img,
            )
        eff, _, _, _, _, _, _, st, meta, _ = _effective_field_info("manufacturer_address", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Manufacturer address region is unreadable; manual visual inspection required (not proof of violation).", "manufacturer_address", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting manufacturer address detected across package sides.", "manufacturer_address", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Manufacturer/Packer/Importer name & complete address not detected in OCR output.", "manufacturer_address", first_img)
        pin_ok = bool(re.search(r"\b[1-9]\d{5}\b", eff)) or meta.get("pin_detected") not in (None, "NO")
        if not pin_ok:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Manufacturer address detected but 6-digit PIN code missing (Rule 10(1) Expl. 1).", "manufacturer_address", first_img)
        if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Manufacturer address & PIN detected with low OCR confidence; confirm accuracy.", "manufacturer_address", first_img)
        return make_finding(VisualIndicator.PASS, "Manufacturer/Packer/Importer name, address, and PIN code detected.", "manufacturer_address", first_img)

    if rule_id == "LM-PCR-R6-1AA":
        if not pctx.get("is_imported"):
            return make_finding(
                VisualIndicator.NOT_APPLICABLE,
                "Domestic product selected; Country of Origin under Rule 6(1)(aa) applies only to imported goods.",
                decl_key="country_of_origin",
                fallback_img=first_img,
            )
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("country_of_origin", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Country of Origin declaration unreadable on imported product; manual review required.", "country_of_origin", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting Country of Origin values across sides.", "country_of_origin", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Country of Origin not detected on imported package (Rule 6(1)(aa)).", "country_of_origin", first_img)
        return make_finding(VisualIndicator.PASS, f"Country of Origin declared: {eff}.", "country_of_origin", first_img)

    if rule_id == "LM-PCR-R6-1B":
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("product_name", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Common/generic commodity name region unreadable; manual verification required.", "product_name", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Common/generic commodity name not detected on package.", "product_name", first_img)
        if st in (FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value, FieldExtractionStatus.CONFLICT_DETECTED.value):
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Product/generic name uncertain or differs across panels; verify manually.", "product_name", first_img)
        return make_finding(VisualIndicator.PASS, f"Common/generic name declared: {eff}.", "product_name", first_img)

    if rule_id == "LM-PCR-R6-1C":
        eff, _, _, _, _, _, _, st, meta, _ = _effective_field_info("net_quantity", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Net quantity declaration is unreadable; manual visual inspection required.", "net_quantity", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting Net Quantity values detected across package sides.", "net_quantity", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Net quantity in standard SI/count units not detected.", "net_quantity", first_img)
        if meta.get("prohibited_qualifier") == "YES":
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Prohibited imprecise qualifier ('when packed' / 'approx.') found with Net Quantity (Rule 11).", "net_quantity", first_img)
        if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Net quantity extracted with low OCR confidence; verify digits & unit.", "net_quantity", first_img)
        return make_finding(VisualIndicator.PASS, f"Net quantity declared in standard unit: {eff}.", "net_quantity", first_img)

    if rule_id == "LM-PCR-R6-1D":
        if pctx.get("is_food"):
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Food article: manufacturing/date marking governed by FSSAI proviso under Rule 6(1)(d).",
                decl_key="mfg_pack_date",
                fallback_img=first_img,
            )
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("mfg_pack_date", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Manufacture date declaration unreadable; manual inspection required.", "mfg_pack_date", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Month and year of manufacture not detected (Rule 6(1)(d)).", "mfg_pack_date", first_img)
        if st in (FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value, FieldExtractionStatus.CONFLICT_DETECTED.value):
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Manufacture date uncertain or inconsistent across sides; review manually.", "mfg_pack_date", first_img)
        return make_finding(VisualIndicator.PASS, f"Month & year of manufacture declared: {eff}.", "mfg_pack_date", first_img)

    if rule_id == "LM-PCR-R6-1DA":
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("best_before_expiry", extracted, corrected)
        if pctx.get("is_food") or pctx.get("category") in ("retail_food", "cosmetics_toiletries"):
            if not eff:
                return make_finding(
                    VisualIndicator.REVIEW_REQUIRED,
                    "Best Before / Use By date not detected; verify whether commodity can become unfit for human consumption.",
                    decl_key="best_before_expiry",
                    fallback_img=first_img,
                )
            return make_finding(VisualIndicator.PASS, f"Best Before / Use By declared: {eff}.", "best_before_expiry", first_img)
        return make_finding(
            VisualIndicator.NOT_APPLICABLE,
            "Non-perishable category; Best Before / Use By applies only if commodity can become unfit for consumption.",
            decl_key="best_before_expiry",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R6-1E":
        eff, raw_ocr, _, _, _, _, _, st, meta, _ = _effective_field_info("mrp", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "MRP declaration is unreadable; manual visual inspection required.", "mrp", first_img)
        if st == FieldExtractionStatus.CONFLICT_DETECTED.value:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "Conflicting MRP values detected across package sides.", "mrp", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Maximum Retail Price (MRP) in Indian currency not detected in OCR output.", "mrp", first_img)
        has_tax = meta.get("inclusive_of_all_taxes") == "YES" or bool(
            re.search(r"incl(?:usive|\.)?\s*of\s*all\s*tax", (eff or "") + " " + (raw_ocr or ""), re.I)
        )
        if not has_tax:
            return make_finding(VisualIndicator.POTENTIAL_ISSUE, "MRP detected without 'inclusive of all taxes' phrase (Rule 6(1)(e)).", "mrp", first_img)
        if st == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "MRP detected with low OCR confidence; verify numerals.", "mrp", first_img)
        return make_finding(VisualIndicator.PASS, f"MRP inclusive of all taxes declared: {eff}.", "mrp", first_img)

    if rule_id == "LM-PCR-R6-2":
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("consumer_care", extracted, corrected)
        if st == FieldExtractionStatus.UNREADABLE.value:
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Consumer Care details region unreadable; manual verification required.", "consumer_care", first_img)
        if not eff:
            return make_finding(VisualIndicator.NOT_DETECTED, "Consumer Care contact details (name/address/phone/email) not detected (Rule 6(2)).", "consumer_care", first_img)
        if st in (FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value, FieldExtractionStatus.CONFLICT_DETECTED.value):
            return make_finding(VisualIndicator.REVIEW_REQUIRED, "Consumer Care details uncertain; verify phone/email/office.", "consumer_care", first_img)
        return make_finding(VisualIndicator.PASS, "Consumer Care contact details declared.", "consumer_care", first_img)

    if rule_id == "LM-PCR-R6-11":
        eff, _, _, _, _, _, _, st, _, _ = _effective_field_info("unit_sale_price", extracted, corrected)
        if eff:
            return make_finding(VisualIndicator.PASS, f"Unit Sale Price declared: {eff}.", "unit_sale_price", first_img)
        return make_finding(
            VisualIndicator.REVIEW_REQUIRED,
            "Unit Sale Price not detected; verify whether exempt (RSP == USP, or combination/group/multi-piece package).",
            decl_key="unit_sale_price",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R7-FONT":
        if cal.get("mode", "none") == "none":
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                "Physical PDP calibration not provided (DATA NOT AVAILABLE); millimeter font height under Rule 7 Table-I cannot be claimed from pixels alone.",
                decl_key="mrp",
                fallback_img=first_img,
            )
        return make_finding(
            VisualIndicator.REVIEW_REQUIRED,
            "Calibration metadata supplied; verify numeral & letter heights against Rule 7 Table-I (1.0 / 2.0 / 2.5 / 4.0 / 6.0 mm).",
            decl_key="mrp",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R9-LEGIBILITY":
        poor_imgs = [im for im in images if im["quality"]["readability_status"] == "POOR"]
        if poor_imgs:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                f"Poor image readability on {poor_imgs[0]['side']} panel (quality score {poor_imgs[0]['quality']['quality_score']}/100); manual physical review required (unclear image is not proof of violation).",
                decl_key="mrp",
                fallback_img=poor_imgs[0],
            )
        fair_imgs = [im for im in images if im["quality"]["readability_status"] == "FAIR"]
        if fair_imgs:
            return make_finding(
                VisualIndicator.REVIEW_REQUIRED,
                f"Moderate quality warnings on {fair_imgs[0]['side']} panel; visually verify contrast & prominence under Rule 9.",
                decl_key="mrp",
                fallback_img=fair_imgs[0],
            )
        return make_finding(
            VisualIndicator.PASS,
            "Uploaded images meet baseline clarity and contrast metrics for Rule 9 legibility review.",
            decl_key="mrp",
            fallback_img=first_img,
        )

    if rule_id == "LM-PCR-R6-4A":
        return make_finding(
            VisualIndicator.NOT_APPLICABLE,
            "Optional/permissible declarations (Barcode/QR, Veg/Non-Veg cosmetic dot) — statutory enforcement does not apply.",
            decl_key="other_declarations",
            fallback_img=first_img,
        )

    return None


async def evaluate_scan_evidence(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    actor_email: str,
    actor_role: str,
) -> EvidenceWorkspaceResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")
    if not doc.get("ocr_results"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Run OCR extraction before generating evidence findings.",
        )

    snapshot_id = doc["rule_set_snapshot_id"]
    rules = await rule_kb_service.get_rules_for_snapshot(db, snapshot_id)

    findings: List[EvidenceFinding] = []
    idx = 1
    for rule_doc in rules:
        f = _evaluate_single_rule(idx, rule_doc, snapshot_id, doc)
        if f is not None:
            findings.append(f)
            idx += 1

    now = datetime.now(timezone.utc)
    history = list(doc.get("review_history") or [])
    history.append(
        ReviewActionHistoryItem(
            action_id=f"ACT-{uuid.uuid4().hex[:8].upper()}",
            action_type="EVIDENCE_EVALUATED",
            summary=f"Evaluated {len(findings)} rules against snapshot {snapshot_id}.",
            actor_email=actor_email,
            actor_role=actor_role,
            details={"snapshot_id": snapshot_id, "findings_count": str(len(findings))},
            timestamp=now,
        ).model_dump(mode="json")
    )

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {
            "$set": {
                "evidence_findings": [f.model_dump(mode="json") for f in findings],
                "review_history": history,
                "status": "EVIDENCE_EVALUATED",
                "inspection_status": "IN_REVIEW",
            }
        },
    )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "EVIDENCE_EVALUATED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"snapshot_id": snapshot_id, "findings_count": len(findings)},
        "timestamp": now,
    })

    return await get_evidence_workspace(db, scan_id)


def _compute_summary(findings: List[Dict[str, Any]]) -> EvidenceSummaryCounts:
    norm = lambda f: str(f.get("visual_indicator", "")).upper()
    return EvidenceSummaryCounts(
        total_findings=len(findings),
        verified_count=sum(1 for f in findings if norm(f) in ("PASS", "VERIFIED")),
        potential_issue_count=sum(1 for f in findings if norm(f) == "POTENTIAL_ISSUE"),
        unreadable_count=0,
        review_required_count=sum(1 for f in findings if norm(f) in ("REVIEW_REQUIRED", "UNREADABLE")),
        not_detected_count=sum(1 for f in findings if norm(f) == "NOT_DETECTED"),
        not_applicable_count=sum(1 for f in findings if norm(f) == "NOT_APPLICABLE"),
    )


async def get_evidence_workspace(db: AsyncIOMotorDatabase, scan_id: str) -> EvidenceWorkspaceResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    ocr_block = doc.get("ocr_results") or {}
    findings = doc.get("evidence_findings") or []

    return EvidenceWorkspaceResponse(
        scan_id=doc["scan_id"],
        status=doc["status"],
        rule_set_snapshot_id=doc["rule_set_snapshot_id"],
        product_context=doc["product_context"],
        calibration=doc["calibration"],
        provenance=doc.get("provenance"),
        images=doc.get("images") or [],
        per_image_ocr=ocr_block.get("per_image_ocr") or [],
        extracted_declarations=doc.get("extracted_declarations") or {},
        corrected_declarations=doc.get("corrected_declarations") or {},
        findings=findings,
        summary=_compute_summary(findings),
        comments=doc.get("inspector_comments") or [],
        review_history=list(reversed(doc.get("review_history") or [])),
    )


async def update_finding_manual_status(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    finding_id: str,
    payload: FindingStatusUpdateRequest,
    actor_email: str,
    actor_role: str,
) -> EvidenceWorkspaceResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    findings = list(doc.get("evidence_findings") or [])
    target = next((f for f in findings if f["finding_id"] == finding_id), None)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Finding '{finding_id}' not found")

    prev_indicator = target["visual_indicator"]
    now = datetime.now(timezone.utc)
    target["visual_indicator"] = payload.visual_indicator.value
    target["manual_updated_by"] = actor_email
    target["manual_updated_at"] = now.isoformat()
    target["manual_reason"] = payload.reason.strip()

    history = list(doc.get("review_history") or [])
    history.append(
        ReviewActionHistoryItem(
            action_id=f"ACT-{uuid.uuid4().hex[:8].upper()}",
            action_type="FINDING_STATUS_UPDATED",
            summary=f"{finding_id} ({target['rule_id']}): {prev_indicator} → {payload.visual_indicator.value} ({payload.reason.strip()})",
            actor_email=actor_email,
            actor_role=actor_role,
            details={
                "finding_id": finding_id,
                "previous_status": prev_indicator,
                "new_status": payload.visual_indicator.value,
            },
            timestamp=now,
        ).model_dump(mode="json")
    )

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {"$set": {"evidence_findings": findings, "review_history": history}},
    )
    await product_service.sync_product_with_inspection(db, scan_id)
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "FINDING_STATUS_UPDATED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"finding_id": finding_id, "new_status": payload.visual_indicator.value, "reason": payload.reason.strip()},
        "timestamp": now,
    })
    return await get_evidence_workspace(db, scan_id)


async def add_inspector_comment(
    db: AsyncIOMotorDatabase,
    scan_id: str,
    payload: InspectorCommentCreateRequest,
    actor_email: str,
    actor_role: str,
) -> EvidenceWorkspaceResponse:
    doc = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inspection '{scan_id}' not found")

    now = datetime.now(timezone.utc)
    comment_id = f"CMT-{uuid.uuid4().hex[:8].upper()}"
    comment_doc = InspectorComment(
        comment_id=comment_id,
        finding_id=payload.finding_id,
        image_id=payload.image_id,
        side=payload.side,
        bbox_original=payload.bbox_original,
        text=payload.text.strip(),
        author_email=actor_email,
        author_role=actor_role,
        created_at=now,
    ).model_dump(mode="json")

    comments = list(doc.get("inspector_comments") or [])
    comments.append(comment_doc)

    history = list(doc.get("review_history") or [])
    history.append(
        ReviewActionHistoryItem(
            action_id=f"ACT-{uuid.uuid4().hex[:8].upper()}",
            action_type="COMMENT_ADDED",
            summary=f"Comment added{f' on {payload.finding_id}' if payload.finding_id else ''}: \"{payload.text.strip()[:80]}\"",
            actor_email=actor_email,
            actor_role=actor_role,
            details={"comment_id": comment_id, "finding_id": payload.finding_id or ""},
            timestamp=now,
        ).model_dump(mode="json")
    )

    await db.inspections.update_one(
        {"scan_id": scan_id},
        {"$set": {"inspector_comments": comments, "review_history": history}},
    )
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "INSPECTOR_COMMENT_ADDED",
        "resource_type": "inspection",
        "resource_id": scan_id,
        "details": {"comment_id": comment_id, "finding_id": payload.finding_id},
        "timestamp": now,
    })
    return await get_evidence_workspace(db, scan_id)
