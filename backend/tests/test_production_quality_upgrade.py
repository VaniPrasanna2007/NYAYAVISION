import asyncio
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import MongoClient

from app.core.config import settings
from app.main import app
from app.schemas.evidence import VisualIndicator
from app.schemas.inspection import ImageQualityMetrics, PackageSide, QualityCondition, ReadabilityStatus, ScanImageRecord
from app.schemas.ocr import ImageOCRResult, OCRLineBlock
from app.services import analytics_service, evidence_service, rule_kb_service
from app.services.declaration_service import consolidate_declarations_across_sides


def _dummy_quality() -> ImageQualityMetrics:
    return ImageQualityMetrics(
        blur_score=180.0,
        brightness_mean=150.0,
        contrast_std=50.0,
        glare_ratio=0.01,
        skew_angle_deg=0.0,
        perspective_corrected=False,
        auto_cropped=False,
        user_cropped=False,
        denoised=True,
        contrast_enhanced=True,
        resized=False,
        original_width_px=960,
        original_height_px=1280,
        processed_width_px=960,
        processed_height_px=1280,
        quality_score=90.0,
        readability_status=ReadabilityStatus.GOOD,
        quality_condition=QualityCondition.GOOD,
    )


def _make_img(image_id: str, side: PackageSide) -> ScanImageRecord:
    return ScanImageRecord(
        image_id=image_id,
        side=side,
        original_filename=f"{side.value}.jpg",
        mime_type="image/jpeg",
        file_size_bytes=102400,
        sha256="a" * 64,
        raw_rel_path=f"tmp/{image_id}.jpg",
        cropped_rel_path=f"tmp/{image_id}_crop.png",
        preprocessed_rel_path=f"tmp/{image_id}_proc.png",
        quality=_dummy_quality(),
    )


def _make_ocr(image_id: str, side: PackageSide, lines: list[tuple[str, float, list[int]]]) -> ImageOCRResult:
    blocks = [
        OCRLineBlock(
            line_id=f"{image_id}-L{i:03d}",
            image_id=image_id,
            side=side,
            text=txt,
            confidence=conf,
            bbox=bbox,
            original_bbox=bbox,
        )
        for i, (txt, conf, bbox) in enumerate(lines, start=1)
    ]
    return ImageOCRResult(
        image_id=image_id,
        side=side,
        ocr_engine="PaddleOCR (PP-OCRv4 local ONNX)",
        canvas_width_px=960,
        canvas_height_px=1280,
        mean_confidence=88.0,
        word_count=sum(len(t.split()) for t, _, _ in lines),
        raw_full_text="\n".join(t for t, _, _ in lines),
        lines=blocks,
    )


def test_real_world_lays_and_sprite_declaration_extraction_regressions():
    imgs = [_make_img("IMG-F", PackageSide.FRONT), _make_img("IMG-B", PackageSide.BACK), _make_img("IMG-S", PackageSide.SIDE)]
    ocr_f = _make_ocr(
        "IMG-F",
        PackageSide.FRONT,
        [
            ("OL", 79.0, [80, 120, 220, 220]),
            ("Lay's", 91.0, [260, 240, 680, 440]),
            ("HOT CHIPS STYLE", 90.0, [240, 460, 700, 540]),
            ("ASIAN FIERY CHILLI FLAVOUR", 89.0, [260, 550, 680, 600]),
        ],
    )
    ocr_b = _make_ocr(
        "IMG-B",
        PackageSide.BACK,
        [
            ("Mfg. & Mkt. by: PEPSICO INDIA HOLDINGS PVT. LTD.", 92.0, [80, 650, 780, 700]),
            ("fssai", 88.0, [100, 710, 220, 740]),
            ("Mkt. Lic. No. 10014064000435", 91.0, [100, 750, 520, 790]),
        ],
    )
    ocr_s = _make_ocr(
        "IMG-S",
        PackageSide.SIDE,
        [
            ("Lay's is a Trade Mark of PepsiCo, Inc.", 86.0, [80, 70, 580, 100]),
            ("PEPSICO INDIA HOLDINGS PVT. LTD.", 88.0, [80, 110, 580, 145]),
            ("P.O. BOX 27, DLF QUTAB ENCLAVE, PHASE-I,", 86.0, [80, 150, 620, 185]),
            ("GURUGRAM - 122002, HARYANA, INDIA", 89.0, [80, 190, 590, 225]),
            ("OR CALL US AT 1800 22 4020", 88.0, [80, 230, 560, 265]),
            ("OR MAIL US AT CONSUMER.FEEDBACK@PEPSICO.COM", 90.0, [80, 270, 660, 305]),
            ("PROPRIETARY FOOD - POTATO CHIPS (15.1)", 87.0, [80, 320, 620, 355]),
            ("Added Sugars 0g", 90.0, [200, 680, 420, 710]),
            ("NET QTY:", 88.0, [120, 1050, 320, 1090]),
        ],
    )
    decls = consolidate_declarations_across_sides([ocr_f, ocr_b, ocr_s], imgs)

    # Front promo noise 'OL' must not leak into product_name
    assert decls["product_name"].normalized_value
    assert "OL " not in decls["product_name"].normalized_value
    assert decls["product_name"].has_conflict is False

    # Mfg. & Mkt. by populates both manufacturer_name and marketed_by without 'Trade Mark of PepsiCo' pollution
    assert "PEPSICO INDIA HOLDINGS" in (decls["manufacturer_name"].normalized_value or "")
    assert "TRADE MARK" not in (decls["manufacturer_name"].normalized_value or "")
    assert "PEPSICO INDIA HOLDINGS" in (decls["marketed_by"].normalized_value or "")

    # Side address & PIN strictly attributed to SIDE
    assert decls["manufacturer_address"].primary_side == PackageSide.SIDE
    assert decls["manufacturer_address"].primary_image_id == "IMG-S"
    assert decls["manufacturer_address"].subfields.get("pin_code") == "122002"

    # Consumer care captures phone, email, and excludes claims/ingredients below
    assert decls["consumer_care"].primary_side == PackageSide.SIDE
    assert "1800 22 4020" in (decls["consumer_care"].subfields.get("consumer_care_phone") or "")
    assert (decls["consumer_care"].subfields.get("consumer_care_email") or "").upper() == "CONSUMER.FEEDBACK@PEPSICO.COM"

    # Zero-gram nutrition value ('0g') must NEVER become Net Quantity
    assert decls["net_quantity"].extracted_value is None

    # Sprite-style glued front/side quantity & standalone 10/- MRP
    sprite_imgs = [_make_img("SPR-F", PackageSide.FRONT), _make_img("SPR-S", PackageSide.SIDE)]
    sprite_f = _make_ocr("SPR-F", PackageSide.FRONT, [("Sprite", 90.0, [100, 200, 500, 320]), ("250ml@710/", 87.0, [120, 400, 360, 460])])
    sprite_s = _make_ocr("SPR-S", PackageSide.SIDE, [("10/-", 88.0, [120, 300, 240, 340]), ("250ml", 89.0, [120, 350, 280, 390])])
    s_decls = consolidate_declarations_across_sides([sprite_f, sprite_s], sprite_imgs)
    assert s_decls["net_quantity"].normalized_value == "250 ml"
    assert s_decls["mrp"].normalized_value == "INR 10.00"
    assert s_decls["mrp"].primary_side == PackageSide.SIDE


def test_missing_declaration_rule_never_fabricates_fallback_evidence_image():
    async def _run():
        client = AsyncIOMotorClient(settings.MONGODB_URI)
        try:
            db = client[settings.MONGODB_DB]
            all_rules = await db.legal_rules.find({}, {"_id": 0}).to_list(length=100)
            rules = [r for r in all_rules if rule_kb_service.is_rule_currently_effective(r)]
            assert len(rules) == 14
            assert all(r.get("verification_status") == "PENDING_LEGAL_REVIEW" for r in rules)

            mrp_rule = next(r for r in rules if r["rule_id"] == "LM-PCR-R6-1E")
            scan_doc = {
                "product_context": {"category": "chips_snacks", "is_food": True},
                "calibration": {"mode": "none"},
                "images": [_make_img("IMG-ONLY-FRONT", PackageSide.FRONT).model_dump(mode="json")],
                "extracted_declarations": {"mrp": {"field_key": "mrp", "label": "MRP", "status": "NOT_FOUND"}},
                "corrected_declarations": {},
            }
            f = evidence_service._evaluate_single_rule(1, mrp_rule, "TEST-SNAP", scan_doc)
            assert f is not None
            assert f.visual_indicator == VisualIndicator.NOT_DETECTED
            assert f.evidence_image_id is None
            assert f.evidence_side is None
            assert f.evidence_bbox_original is None
        finally:
            client.close()

    asyncio.run(_run())


def test_dashboard_kpi_potential_issues_matches_unique_inspections_and_filters():
    async def _run_isolated():
        client = AsyncIOMotorClient(settings.MONGODB_URI)
        try:
            db = client["nyaya_vision_test_upgrade"]
            await db.inspections.delete_many({})
            await db.products.delete_many({})
            await db.products.insert_one({"product_id": "PRD-U1", "is_test_record": False})
            # Single inspection carrying 3 POTENTIAL_ISSUE findings + 1 assigned reviewer
            await db.inspections.insert_one(
                {
                    "scan_id": "SCN-U1",
                    "inspection_id": "INSP-U1",
                    "product_id": "PRD-U1",
                    "created_by": "inspector@nyayavision.in",
                    "inspector": {"email": "inspector@nyayavision.in", "full_name": "Inspector", "role": "inspector"},
                    "assigned_reviewer_email": "reviewer@nyayavision.in",
                    "status": "EVIDENCE_EVALUATED",
                    "inspection_status": "IN_REVIEW",
                    "is_test_record": False,
                    "overall_image_quality_score": 90.0,
                    "overall_readability_status": "GOOD",
                    "rule_set_snapshot_id": "SNAP-TEST",
                    "product_context": {"product_name": "Test Item", "category": "chips_snacks", "is_food": True},
                    "evidence_findings": [
                        {"visual_indicator": "POTENTIAL_ISSUE", "rule_id": "R1"},
                        {"visual_indicator": "POTENTIAL_ISSUE", "rule_id": "R2"},
                        {"visual_indicator": "POTENTIAL_ISSUE", "rule_id": "R3"},
                        {"visual_indicator": "PASS", "rule_id": "R4"},
                    ],
                    "extracted_declarations": {},
                    "corrected_declarations": {},
                    "images": [],
                    "created_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc),
                }
            )
            ov = await analytics_service.get_dashboard_overview(db)
            assert ov.kpis.total_inspections == 1
            assert ov.kpis.in_review_inspections == 1
            assert ov.kpis.potential_issues == 1  # MUST match unique inspection count, not 3 findings
            assert ov.kpis.potential_issue_checks == 3
            await client.drop_database("nyaya_vision_test_upgrade")
        finally:
            client.close()

    asyncio.run(_run_isolated())

    # Live API filter roundtrip (date validation + reviewer_assignment + issue_type)
    with TestClient(app) as client:
        res = client.post("/api/v1/auth/login", json={"email": "inspector@nyayavision.in", "password": "Inspector@2026!"})
        assert res.status_code == 200
        hdrs = {"Authorization": f"Bearer {res.json()['access_token']}"}

        dash = client.get("/api/v1/analytics/overview", headers=hdrs).json()
        pot_list = client.get("/api/v1/inspections/manage?issue_type=POTENTIAL_ISSUE&page_size=100", headers=hdrs).json()
        assert dash["kpis"]["potential_issues"] == pot_list["total"]

        inrev_list = client.get("/api/v1/inspections/manage?inspection_status=IN_REVIEW&page_size=100", headers=hdrs).json()
        assert dash["kpis"]["in_review_inspections"] == inrev_list["total"]

        appr_list = client.get("/api/v1/inspections/manage?inspection_status=APPROVED&page_size=100", headers=hdrs).json()
        assert dash["kpis"]["approved_inspections"] == appr_list["total"]

        bad_dates = client.get("/api/v1/inspections/manage?date_from=2026-12-20&date_to=2026-12-10", headers=hdrs)
        assert bad_dates.status_code == 422

        unassigned = client.get("/api/v1/inspections/manage?reviewer_assignment=unassigned&page_size=100", headers=hdrs)
        assert unassigned.status_code == 200
        assigned = client.get("/api/v1/inspections/manage?reviewer_assignment=assigned&page_size=100", headers=hdrs)
        assert assigned.status_code == 200
        assert unassigned.json()["total"] + assigned.json()["total"] == dash["kpis"]["total_inspections"]


def test_multilingual_hindi_and_telugu_ocr_extraction():
    from pathlib import Path
    import io
    from PIL import Image, ImageDraw, ImageFont
    from app.services import ocr_service, preprocessing_service, storage_service

    caps = ocr_service.detect_ocr_engine_capabilities(force_refresh=True)
    assert caps["hindi_supported"] is True
    assert caps["telugu_supported"] is True

    font_path = Path(r"C:\Windows\Fonts\Nirmala.ttc")
    if not font_path.exists():
        return
    fnt = ImageFont.truetype(str(font_path), 34)
    d = storage_service.get_scan_dirs("TMP-TEST-ML-REG")
    try:
        for tag, langs, expected_script, line1, line2 in [
            ("hi", ("hi",), "devanagari", "अधिकतम खुदरा मूल्य: ₹ 45.00", "शुद्ध मात्रा: 200 ग्राम"),
            ("te", ("te",), "mixed", "గరిష్ట చిల్లర ధర MRP ₹ 45.00", "నికర బరువు Net Wt: 200 గ్రా"),
        ]:
            img = Image.new("RGB", (900, 180), (255, 255, 255))
            drw = ImageDraw.Draw(img)
            drw.text((24, 20), line1, fill=(0, 0, 0), font=fnt)
            drw.text((24, 95), line2, fill=(0, 0, 0), font=fnt)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            raw = buf.getvalue()
            _, pr, q, g = preprocessing_service.preprocess_package_image(raw)
            pr_rel = storage_service.save_bytes_confined(d["preprocessed"] / f"{tag}.png", pr)
            rec = ScanImageRecord(
                image_id=f"ML-{tag}",
                side=PackageSide.BACK,
                original_filename=f"{tag}.png",
                mime_type="image/png",
                file_size_bytes=len(raw),
                sha256="0" * 64,
                raw_rel_path=pr_rel,
                cropped_rel_path=pr_rel,
                preprocessed_rel_path=pr_rel,
                quality=q,
                geometry=g,
            )
            res = ocr_service.extract_ocr_multilingual(rec, langs)
            assert res.script_summary.dominant_script == expected_script
            assert res.script_summary.non_latin_detected is True
            assert res.script_summary.language_support_status == "supported"
            decls = consolidate_declarations_across_sides([res], [rec])
            assert decls["mrp"].normalized_value == "INR 45.00"
            assert decls["net_quantity"].normalized_value == "200 g"
    finally:
        storage_service.delete_scan_storage("TMP-TEST-ML-REG")
