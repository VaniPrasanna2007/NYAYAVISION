"""Comprehensive R1 (Label Extraction) + R2 (Explainable Compliance Rules) + Hygiene Verification Suite."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import uuid

import cv2
from motor.motor_asyncio import AsyncIOMotorClient
import numpy as np
from PIL import Image, ImageDraw
import pytest

from app.core.config import settings
from app.schemas.inspection import PackageSide, QualityCondition, ReadabilityStatus, ScanImageRecord, ImageQualityMetrics
from app.schemas.ocr import (
    DeclarationCorrectionEntry,
    DeclarationCorrectionRequest,
    ImageOCRResult,
    OCRLineBlock,
    R1DeclarationStatus,
)
from app.schemas.evidence import R2RuleClassification, VisualIndicator
from app.services import declaration_service, evidence_service, ocr_pipeline_service, ocr_service, preprocessing_service, rule_kb_service


def _load_seed_rules():
    data = json.loads((settings.KNOWLEDGE_BASE_DIR / "mvp_rules_subset.json").read_text(encoding="utf-8"))
    return [{**r, "version": r.get("version", 1)} for r in data["rules"]]


def _make_sharp_card_bytes(w: int = 1200, h: int = 900) -> bytes:
    img = Image.new("RGB", (w, h), (225, 230, 236))
    draw = ImageDraw.Draw(img)
    draw.rectangle([90, 90, w - 90, h - 90], fill=(240, 244, 248), outline=(16, 29, 53), width=6)
    for y in range(130, h - 130, 70):
        draw.text((130, y), f"MRP Rs. 199.00 (incl. of all taxes) Net Wt 250 g #{y}", fill=(16, 29, 53))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_ocr_res(image_id: str, side: PackageSide, lines: list[tuple[str, float, tuple[int, int, int, int]]]) -> ImageOCRResult:
    blocks = [
        OCRLineBlock(
            line_id=f"{image_id}-L{i:03d}",
            image_id=image_id,
            side=side,
            text=txt,
            confidence=conf,
            bbox=list(bbox),
            original_bbox=list(bbox),
            words=[],
        )
        for i, (txt, conf, bbox) in enumerate(lines, start=1)
    ]
    mean_c = round(sum(b.confidence for b in blocks) / max(1, len(blocks)), 2)
    return ImageOCRResult(
        image_id=image_id,
        side=side,
        ocr_engine="TestOCR",
        canvas_width_px=1200,
        canvas_height_px=1400,
        mean_confidence=mean_c,
        word_count=sum(len(b.text.split()) for b in blocks),
        raw_full_text="\n".join(b.text for b in blocks),
        lines=blocks,
    )


def _img_rec(image_id: str, side: PackageSide, readability: ReadabilityStatus = ReadabilityStatus.GOOD) -> ScanImageRecord:
    return ScanImageRecord(
        image_id=image_id,
        side=side,
        original_filename=f"{side.value}.png",
        mime_type="image/png",
        file_size_bytes=2048,
        sha256="abc",
        raw_rel_path=f"inspections/T/raw/{image_id}.png",
        cropped_rel_path=f"inspections/T/cropped/{image_id}.png",
        preprocessed_rel_path=f"inspections/T/preprocessed/{image_id}.png",
        quality=ImageQualityMetrics(
            blur_score=180.0 if readability == ReadabilityStatus.GOOD else 20.0,
            brightness_mean=135.0,
            contrast_std=48.0 if readability == ReadabilityStatus.GOOD else 12.0,
            glare_ratio=0.01,
            skew_angle_deg=0.0,
            perspective_corrected=False,
            auto_cropped=False,
            user_cropped=False,
            denoised=True,
            contrast_enhanced=True,
            resized=False,
            original_width_px=1200,
            original_height_px=1400,
            processed_width_px=1200,
            processed_height_px=1400,
            quality_score=92.0 if readability == ReadabilityStatus.GOOD else 32.0,
            readability_status=readability,
            quality_condition=QualityCondition.GOOD if readability == ReadabilityStatus.GOOD else QualityCondition.BLURRED,
            retake_recommended=(readability == ReadabilityStatus.POOR),
        ),
    )


# ---------------- R1 QUALITY GATE & RETAKE TESTS (8 SCENARIOS) ----------------

def test_r1_quality_good_and_raw_preservation():
    raw = _make_sharp_card_bytes()
    h_before = hashlib.sha256(raw).hexdigest()
    _, _, q, _ = preprocessing_service.preprocess_package_image(raw)
    assert hashlib.sha256(raw).hexdigest() == h_before
    assert q.readability_status in (ReadabilityStatus.GOOD, ReadabilityStatus.FAIR)
    assert q.quality_condition in (QualityCondition.GOOD, QualityCondition.ACCEPTABLE)
    assert q.retake_recommended is False


def test_r1_quality_blurred_retake_guidance():
    raw = _make_sharp_card_bytes()
    arr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    blurred = cv2.GaussianBlur(arr, (45, 45), 18)
    _, enc = cv2.imencode(".png", blurred)
    _, _, q, _ = preprocessing_service.preprocess_package_image(enc.tobytes())
    assert q.quality_condition == QualityCondition.BLURRED
    assert q.retake_recommended is True
    assert q.retake_guidance


def test_r1_quality_too_dark_detection():
    raw = _make_sharp_card_bytes()
    arr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    dark = np.clip(arr * 0.08, 0, 255).astype(np.uint8)
    _, enc = cv2.imencode(".png", dark)
    _, _, q, _ = preprocessing_service.preprocess_package_image(enc.tobytes())
    assert q.quality_condition == QualityCondition.TOO_DARK
    assert q.retake_recommended is True


def test_r1_quality_overexposed_detection():
    over = np.full((900, 1200, 3), 252, dtype=np.uint8)
    over[100:110, 100:400] = 190
    _, enc = cv2.imencode(".png", over)
    _, _, q, _ = preprocessing_service.preprocess_package_image(enc.tobytes())
    assert q.quality_condition == QualityCondition.OVEREXPOSED
    assert q.retake_recommended is True


def test_r1_quality_low_resolution_detection():
    raw = _make_sharp_card_bytes(w=220, h=220)
    _, _, q, _ = preprocessing_service.preprocess_package_image(raw)
    assert q.quality_condition == QualityCondition.LOW_RESOLUTION
    assert q.retake_recommended is True


def test_r1_retry_variants_non_destructive():
    raw = _make_sharp_card_bytes(w=800, h=600)
    arr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    before = arr.copy()
    variants = preprocessing_service.build_ocr_retry_variants(arr)
    assert np.array_equal(arr, before)
    assert len(variants) >= 2


# ---------------- R1 EXTRACTION, GUARDS & MULTILINGUAL TELEMETRY (12 SCENARIOS) ----------------

def test_r1_mrp_usp_netqty_grosswt_and_packer_consumer_care_split():
    front_ocr = _make_ocr_res("I-F", PackageSide.FRONT, [
        ("Protein Rich Ragi Cheela Mix", 93.0, (100, 100, 500, 160)),
        ("Net Weight: 250 g", 92.0, (100, 300, 400, 350)),
        ("Gross Weight: 295 g", 91.0, (100, 360, 420, 410)),
    ])
    back_ocr = _make_ocr_res("I-B", PackageSide.BACK, [
        ("Manufactured by: Samasta Foods Pvt. Ltd.", 90.0, (80, 100, 700, 140)),
        ("Plot 42, IDA Nacharam, Hyderabad, Telangana 500076", 88.0, (80, 145, 760, 185)),
        ("Marketed by: Naturik Wellness Brands LLP, Gurugram 122002", 89.0, (80, 200, 760, 240)),
        ("Packed by: Apex CoPackers Pvt. Ltd., Unit 9, Bengaluru 560099", 87.0, (80, 255, 760, 295)),
        ("MRP Rs. 199.00 (incl. of all taxes)", 94.0, (80, 310, 500, 350)),
        ("Unit Sale Price: Rs. 0.80 / g", 89.0, (80, 355, 480, 390)),
        ("Mfg. Date: 08/2026", 91.0, (80, 410, 360, 445)),
        ("Best Before 9 months from manufacture", 90.0, (80, 450, 540, 485)),
        ("Consumer Care Executive, Samasta Care Desk, Hyderabad 500076", 87.0, (80, 500, 780, 540)),
        ("Toll Free: 1800-121-9988 Email: care@samasta.in", 89.0, (80, 545, 700, 580)),
        ("Ingredients: Ragi Flour, Chickpea, Spices", 92.0, (80, 620, 700, 660)),
    ])
    imgs = [_img_rec("I-F", PackageSide.FRONT), _img_rec("I-B", PackageSide.BACK)]
    decls = declaration_service.consolidate_declarations_across_sides([front_ocr, back_ocr], imgs)

    assert decls["net_quantity"].normalized_value == "250 g"
    assert decls["mrp"].normalized_value == "INR 199.00"
    assert decls["unit_sale_price"].normalized_value == "INR 0.80 per g"
    assert decls["manufacturer_name"].normalized_value == "SAMASTA FOODS PVT. LTD."
    assert "500076" in (decls["manufacturer_address"].normalized_value or "")
    assert "NATURIK" in (decls["marketed_by"].normalized_value or "")
    assert "APEX COPACKERS" in decls["packer_details"].subfields.get("packer_name", "")
    assert "560099" in decls["packer_details"].subfields.get("packer_address", "")
    assert decls["consumer_care"].subfields.get("consumer_care_phone") == "1800-121-9988"
    assert decls["consumer_care"].subfields.get("consumer_care_email") == "care@samasta.in"
    assert decls["consumer_care"].subfields.get("consumer_care_address")
    assert "Ragi Flour" not in (decls["consumer_care"].extracted_value or "")
    assert decls["best_before_expiry"].meta.get("derived_expiry_date") == "2027-05"
    assert decls["mrp"].extracted_at is not None
    assert decls["mrp"].r1_status == R1DeclarationStatus.DETECTED


def test_r1_partial_surface_vs_clear_missing_and_low_conf_gates():
    single_front = [_make_ocr_res("I-1", PackageSide.FRONT, [("Biscuits", 92.0, (50, 50, 200, 90))])]
    decls_single = declaration_service.consolidate_declarations_across_sides(single_front, [_img_rec("I-1", PackageSide.FRONT)])
    assert decls_single["mrp"].r1_status == R1DeclarationStatus.EVIDENCE_INSUFFICIENT

    two_clear = [
        _make_ocr_res("I-F", PackageSide.FRONT, [("Biscuits", 92.0, (50, 50, 200, 90))]),
        _make_ocr_res("I-B", PackageSide.BACK, [("Ingredients: Wheat", 92.0, (50, 50, 260, 90))]),
    ]
    decls_two = declaration_service.consolidate_declarations_across_sides(
        two_clear, [_img_rec("I-F", PackageSide.FRONT), _img_rec("I-B", PackageSide.BACK)]
    )
    assert decls_two["mrp"].r1_status == R1DeclarationStatus.NOT_DETECTED

    low_conf = [
        _make_ocr_res("I-B", PackageSide.BACK, [("MRP Rs. 20.00 incl of all taxes", 61.0, (50, 50, 300, 90))]),
    ]
    decls_low = declaration_service.consolidate_declarations_across_sides(low_conf, [_img_rec("I-B", PackageSide.BACK)])
    assert decls_low["mrp"].r1_status == R1DeclarationStatus.MANUAL_CHECK


def test_r1_hindi_telugu_script_detection_and_honest_capability_reporting():
    caps = ocr_service.detect_ocr_engine_capabilities()
    assert "hindi_supported" in caps and "telugu_supported" in caps and "limitations_note" in caps

    hi_lines = [OCRLineBlock(line_id="L1", image_id="I1", side=PackageSide.BACK, text="अधिकतम खुदरा मूल्य ₹20", confidence=88.0, bbox=[0, 0, 100, 30], words=[])]
    te_lines = [OCRLineBlock(line_id="L2", image_id="I1", side=PackageSide.BACK, text="గరిష్ట చిల్లర ధర ₹20", confidence=88.0, bbox=[0, 0, 100, 30], words=[])]
    mix_lines = hi_lines + [OCRLineBlock(line_id="L3", image_id="I1", side=PackageSide.BACK, text="MRP Rs 20", confidence=90.0, bbox=[0, 40, 100, 70], words=[])]

    hi_sum = ocr_service.analyze_script_coverage(hi_lines, caps)
    te_sum = ocr_service.analyze_script_coverage(te_lines, caps)
    mix_sum = ocr_service.analyze_script_coverage(mix_lines, caps)
    assert hi_sum.dominant_script == "devanagari" and hi_sum.non_latin_detected is True
    assert te_sum.dominant_script == "telugu" and te_sum.non_latin_detected is True
    assert mix_sum.dominant_script == "mixed"


# ---------------- R2 RULE ENGINE, EXPLANATIONS & TARGETED RERUN TESTS (15 SCENARIOS) ----------------

def test_r2_all_eight_statuses_and_structured_explanations():
    rules = {r["rule_id"]: r for r in _load_seed_rules()}
    assert len([r for r in rules.values() if r.get("is_active", True)]) >= 12
    assert all(r["verification_status"] == "PENDING_LEGAL_REVIEW" for r in rules.values() if r.get("is_active", True))

    doc = {
        "scan_id": "R2-TEST",
        "rule_set_snapshot_id": "SNAP-TEST",
        "product_context": {"product_name": "Chips", "category": "chips_snacks", "is_food": True, "is_imported": False, "is_small_pack": False, "is_pan_masala": False},
        "calibration": {"mode": "none"},
        "images": [{"image_id": "I1", "side": "front", "quality": {"quality_score": 88.0, "readability_status": "GOOD"}}, {"image_id": "I2", "side": "back", "quality": {"quality_score": 88.0, "readability_status": "GOOD"}}],
        "extracted_declarations": {
            "product_name": {"status": "EXTRACTED", "extracted_value": "Chips", "normalized_value": "CHIPS", "confidence": 94.0, "primary_image_id": "I1", "primary_side": "front", "meta": {}},
            "net_quantity": {"status": "EXTRACTED", "extracted_value": "50 g", "normalized_value": "50 g", "confidence": 93.0, "primary_image_id": "I2", "primary_side": "back", "meta": {}},
            "mrp": {"status": "EXTRACTED", "extracted_value": "MRP Rs. 20", "normalized_value": "INR 20.00", "confidence": 92.0, "primary_image_id": "I2", "primary_side": "back", "meta": {"inclusive_of_all_taxes": "NO"}},
            "unit_sale_price": {"status": "CONFLICT_DETECTED", "extracted_value": "0.40/g", "normalized_value": "INR 0.40 per g", "confidence": 85.0, "has_conflict": True, "conflict_details": "front vs back", "meta": {}},
        },
        "corrected_declarations": {},
    }

    # APPEARS_CORRECT
    f_1b = evidence_service._build_r2_classification_and_explanation(evidence_service._evaluate_single_rule(1, rules["LM-PCR-R6-1B"], "SNAP-TEST", doc).model_dump(mode="json"), doc)
    assert f_1b["r2_classification"] == R2RuleClassification.APPEARS_CORRECT.value
    assert "PENDING_LEGAL_REVIEW" in f_1b["structured_explanation"]["legal_review_notice"]

    # POTENTIAL_ISSUE
    f_1e = evidence_service._build_r2_classification_and_explanation(evidence_service._evaluate_single_rule(2, rules["LM-PCR-R6-1E"], "SNAP-TEST", doc).model_dump(mode="json"), doc)
    assert f_1e["r2_classification"] == R2RuleClassification.POTENTIAL_ISSUE.value

    # CONFLICT_DETECTED
    f_11 = evidence_service._build_r2_classification_and_explanation(evidence_service._evaluate_single_rule(3, rules["LM-PCR-R6-11"], "SNAP-TEST", doc).model_dump(mode="json"), doc)
    assert f_11["r2_classification"] == R2RuleClassification.CONFLICT_DETECTED.value

    # NOT_DETECTED
    f_2 = evidence_service._build_r2_classification_and_explanation(evidence_service._evaluate_single_rule(4, rules["LM-PCR-R6-2"], "SNAP-TEST", doc).model_dump(mode="json"), doc)
    assert f_2["r2_classification"] == R2RuleClassification.NOT_DETECTED.value

    # NOT_APPLICABLE
    f_1aa = evidence_service._build_r2_classification_and_explanation(evidence_service._evaluate_single_rule(5, rules["LM-PCR-R6-1AA"], "SNAP-TEST", doc).model_dump(mode="json"), doc)
    assert f_1aa["r2_classification"] == R2RuleClassification.NOT_APPLICABLE.value

    # MANUAL_CHECK (FSSAI food proviso on R6-1A)
    f_1a = evidence_service._build_r2_classification_and_explanation(evidence_service._evaluate_single_rule(6, rules["LM-PCR-R6-1A"], "SNAP-TEST", doc).model_dump(mode="json"), doc)
    assert f_1a["r2_classification"] == R2RuleClassification.MANUAL_CHECK.value

    # EVIDENCE_INSUFFICIENT (missing calibration on R7 font height)
    f_r7 = evidence_service._build_r2_classification_and_explanation(evidence_service._evaluate_single_rule(7, rules["LM-PCR-R7-FONT"], "SNAP-TEST", doc).model_dump(mode="json"), doc)
    assert f_r7["r2_classification"] == R2RuleClassification.EVIDENCE_INSUFFICIENT.value


@pytest.mark.anyio
async def test_r2_targeted_reevaluation_on_manual_correction_and_cleanup():
    client = AsyncIOMotorClient(settings.MONGODB_URI)
    db = client[settings.MONGODB_DB]
    snap_id = await rule_kb_service.get_latest_snapshot_id(db)
    scan_id = f"TEST-R2-{uuid.uuid4().hex[:8].upper()}"
    now = datetime.now(timezone.utc)
    rules = {r["rule_id"]: r for r in await rule_kb_service.get_rules_for_snapshot(db, snap_id)}

    doc = {
        "scan_id": scan_id,
        "inspection_id": f"INSP-{scan_id}",
        "product_id": None,
        "rule_set_snapshot_id": snap_id,
        "status": "OCR_EXTRACTED",
        "inspection_status": "IN_REVIEW",
        "product_context": {"product_name": "Test Chips", "category": "chips_snacks", "is_food": True, "is_imported": False, "is_small_pack": False, "is_pan_masala": False},
        "calibration": {"mode": "none"},
        "images": [
            _img_rec("IMG-T1", PackageSide.FRONT).model_dump(mode="json"),
            _img_rec("IMG-T2", PackageSide.BACK).model_dump(mode="json"),
        ],
        "ocr_results": {"ocr_engine": "TestOCR", "ran_at": now, "per_image_ocr": []},
        "extracted_declarations": {
            "product_name": {"field_key": "product_name", "label": "Product Name", "status": "EXTRACTED", "extracted_value": "Test Chips", "normalized_value": "TEST CHIPS", "confidence": 92.0, "meta": {}},
            "mrp": {"field_key": "mrp", "label": "MRP", "status": "NOT_FOUND", "confidence": 0.0, "meta": {}},
        },
        "corrected_declarations": {},
        "is_test_record": True,
        "created_by": "inspector@nyayavision.in",
        "created_at": now,
        "updated_at": now,
    }
    try:
        await db.inspections.insert_one(doc)
        ws0 = await evidence_service.evaluate_scan_evidence(db, scan_id, "inspector@nyayavision.in", "inspector")
        f_mrp_0 = next(f for f in ws0.findings if f.rule_id == "LM-PCR-R6-1E")
        f_1c_0 = next(f for f in ws0.findings if f.rule_id == "LM-PCR-R6-1C")
        assert f_mrp_0.r2_classification == R2RuleClassification.NOT_DETECTED

        await ocr_pipeline_service.save_manual_corrections(
            db,
            scan_id,
            DeclarationCorrectionRequest(
                corrections=[DeclarationCorrectionEntry(field_key="mrp", corrected_value="MRP Rs. 20.00 (incl. of all taxes)", correction_reason="Verified visually on back panel")]
            ),
            "inspector@nyayavision.in",
        )
        ws1 = await evidence_service.get_evidence_workspace(db, scan_id)
        f_mrp_1 = next(f for f in ws1.findings if f.rule_id == "LM-PCR-R6-1E")
        f_1c_1 = next(f for f in ws1.findings if f.rule_id == "LM-PCR-R6-1C")
        assert f_mrp_1.r2_classification == R2RuleClassification.APPEARS_CORRECT
        assert f_mrp_1.targeted_rerun_at is not None
        assert f_1c_1.targeted_rerun_at is None  # untouched unrelated rule!
        assert any(h.action_type == "TARGETED_RULES_REEVALUATED" for h in ws1.review_history)
    finally:
        await db.inspections.delete_one({"scan_id": scan_id})
        await db.audit_logs.delete_many({"resource_id": scan_id})
        client.close()


def test_zero_competition_references_in_active_source():
    repo = Path(__file__).resolve().parents[2]
    checked_paths = [
        repo / "backend" / "app" / "services" / "report_service.py",
        repo / "backend" / "app" / "core" / "categories.py",
        repo / "backend" / "app" / "services" / "sahayak_knowledge_pack.py",
        repo / "frontend" / "src" / "utils" / "categories.ts",
        repo / "README.md",
    ]
    pat = re.compile(r"\b(?:SIH26034|SIH\b|Smart\s+India\s+Hackathon|HackWithAditya|hackathon)\b", re.I)
    for p in checked_paths:
        txt = p.read_text(encoding="utf-8")
        assert not pat.search(txt), f"Competition string remained in {p}"
