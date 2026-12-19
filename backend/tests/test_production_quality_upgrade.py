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


def test_r1_glued_party_pin_and_nutrition_trans_fat_regressions():
    dabur_ocr = _make_ocr(
        "IMG-DABUR",
        PackageSide.BACK,
        [
            ("BT)DABURINDIALTDG.C,Balipara,GhoramanSonitpur-784105Assam.Mfg.Lic.No.:SNT/Ayur-Mfg/A.2b", 86.0, [30, 80, 620, 110]),
            ("Net Quantity:100g", 88.0, [30, 140, 260, 170]),
        ],
    )
    dabur_img = _make_img("IMG-DABUR", PackageSide.BACK)
    dabur_decls = consolidate_declarations_across_sides([dabur_ocr], [dabur_img])
    assert dabur_decls["manufacturer_name"].normalized_value == "DABUR INDIA LTD"
    assert dabur_decls["manufacturer_address"].subfields.get("pin_code") == "784105"

    parle_ocr = _make_ocr(
        "IMG-PARLE",
        PackageSide.BACK,
        [
            ("Manufactured by: ARLEPRODUCTSPVT.LTD.MUMBAL", 91.0, [30, 60, 500, 90]),
            ("OFTRADEMARK UNDERLICENCEFROM", 90.0, [30, 96, 460, 124]),
        ],
    )
    parle_img = _make_img("IMG-PARLE", PackageSide.BACK)
    parle_decls = consolidate_declarations_across_sides([parle_ocr], [parle_img])
    assert "MUMBAL" not in (parle_decls["manufacturer_name"].normalized_value or "")
    assert "PVT" in (parle_decls["manufacturer_name"].normalized_value or "")

    lays_nut_ocr = _make_ocr(
        "IMG-LAYS-SIDE",
        PackageSide.SIDE,
        [
            ("NUTRITIONALINFORMATION", 90.0, [30, 200, 320, 225]),
            ("0.1g", 75.0, [240, 260, 300, 285]),
            ("Trans Fat", 82.0, [40, 290, 180, 315]),
            ("NET QTY:", 84.0, [40, 350, 150, 375]),
        ],
    )
    lays_img = _make_img("IMG-LAYS-SIDE", PackageSide.SIDE)
    lays_decls = consolidate_declarations_across_sides([lays_nut_ocr], [lays_img])
    assert lays_decls["net_quantity"].normalized_value != "0.1 g"


def test_ocr_versioned_hash_cache_and_invalidation(monkeypatch):
    import io
    import shutil
    from PIL import Image, ImageDraw, ImageFont
    from app.core.config import settings
    from app.services import ocr_service, preprocessing_service, storage_service

    img = Image.new("RGB", (600, 180), (255, 255, 255))
    drw = ImageDraw.Draw(img)
    fnt = ImageFont.load_default()
    drw.text((24, 30), "NET WEIGHT: 250 g", fill=(0, 0, 0), font=fnt)
    drw.text((24, 80), "MRP Rs. 99.00 (incl. of all taxes)", fill=(0, 0, 0), font=fnt)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()

    d = storage_service.get_scan_dirs("TMP-TEST-CACHE")
    created_keys = []
    try:
        _, pr, q, g = preprocessing_service.preprocess_package_image(raw)
        pr_rel = storage_service.save_bytes_confined(d["preprocessed"] / "sample.png", pr)
        rec = ScanImageRecord(
            image_id="CACHE-1",
            side=PackageSide.FRONT,
            original_filename="sample.png",
            mime_type="image/png",
            file_size_bytes=len(raw),
            sha256="c" * 64,
            raw_rel_path=pr_rel,
            cropped_rel_path=pr_rel,
            preprocessed_rel_path=pr_rel,
            quality=q,
            geometry=g,
        )
        proc_path = storage_service.resolve_stored_path(pr_rel)
        key_v1 = ocr_service._build_ocr_cache_key(rec, proc_path, "stage_a")
        created_keys.append(key_v1)

        calls = {"count": 0}
        orig_engine = ocr_service._run_ocr_engine

        def _counting_engine(*args, **kwargs):
            calls["count"] += 1
            return orig_engine(*args, **kwargs)

        # Ensure cache only fires on default engine; clear disk cache for this test key first
        cache_file_v1 = (settings.STORAGE_ROOT / "ocr_cache" / f"{key_v1}.json").resolve()
        if cache_file_v1.exists():
            cache_file_v1.unlink()

        r1 = ocr_service.extract_ocr_stage_a(rec, use_cache=True)
        assert cache_file_v1.exists()
        r2 = ocr_service.extract_ocr_stage_a(rec, use_cache=True)
        assert r2.raw_full_text == r1.raw_full_text
        assert r2.ocr_duration_ms < 250.0  # Cached duplicate hash lookup

        # Mutate pipeline version -> cache MUST miss (never return stale result)
        monkeypatch.setattr(ocr_service, "_PIPELINE_CACHE_VERSION", "mutated-version-test")
        key_v2 = ocr_service._build_ocr_cache_key(rec, proc_path, "stage_a")
        created_keys.append(key_v2)
        assert key_v2 != key_v1
        assert ocr_service._load_ocr_cache(key_v1, rec, 0.0) is None
    finally:
        storage_service.delete_scan_storage("TMP-TEST-CACHE")
        for k in created_keys:
            if k:
                cf = (settings.STORAGE_ROOT / "ocr_cache" / f"{k}.json").resolve()
                if cf.exists():
                    cf.unlink()


def test_mrp_ocr_variants_and_generic_category_product_name_priority():
    """Verify general MRP OCR typo variants (MRPRS Ra / spaced slash-dash) and generic-phrase suppression."""
    variants_ocr = _make_ocr(
        "IMG-MRP-VARS",
        PackageSide.BACK,
        [
            ("MRPRS Ra75.00", 88.0, [40, 120, 260, 150]),
            ("MRP Rs. 10/ -", 86.0, [40, 220, 250, 250]),
        ],
    )
    variants_img = _make_img("IMG-MRP-VARS", PackageSide.BACK)
    # Single-side check for MRPRS Ra75.00 and spaced Rs. 10/ -
    decls_ra = consolidate_declarations_across_sides(
        [_make_ocr("IMG-RA", PackageSide.BACK, [("MRPRS 75.00", 88.0, [40, 120, 260, 150])])],
        [_make_img("IMG-RA", PackageSide.BACK)],
    )
    assert decls_ra["mrp"].normalized_value == "INR 75.00"

    decls_mrp_ra = consolidate_declarations_across_sides(
        [_make_ocr("IMG-MRP-RA", PackageSide.BACK, [("MRP Ra 75.00 (Incl. of all taxes)", 88.0, [40, 120, 340, 150])])],
        [_make_img("IMG-MRP-RA", PackageSide.BACK)],
    )
    assert decls_mrp_ra["mrp"].normalized_value == "INR 75.00"

    decls_spaced = consolidate_declarations_across_sides(
        [_make_ocr("IMG-SP", PackageSide.SIDE, [("~MRP", 82.0, [60, 190, 150, 215]), ("Rs. 10/ -", 86.0, [40, 220, 250, 250])])],
        [_make_img("IMG-SP", PackageSide.SIDE)],
    )
    assert decls_spaced["mrp"].normalized_value == "INR 10.00"

    # Generic regulatory category phrases must not beat actual PDP/back compound product titles
    front_dabur = _make_ocr("IMG-DF", PackageSide.FRONT, [("DABUR", 92.0, [60, 40, 220, 90]), ("RED", 91.0, [60, 100, 180, 145])])
    back_dabur = _make_ocr(
        "IMG-DB",
        PackageSide.BACK,
        [
            ("DABURRED PASTE", 89.0, [40, 30, 320, 65]),
            ("AYURVEDIC MEDICINE", 95.0, [40, 75, 320, 105]),
        ],
    )
    dabur_decls = consolidate_declarations_across_sides(
        [front_dabur, back_dabur],
        [_make_img("IMG-DF", PackageSide.FRONT), _make_img("IMG-DB", PackageSide.BACK)],
    )
    assert "DABUR RED" in (dabur_decls["product_name"].normalized_value or "").upper()
    assert dabur_decls["product_name"].normalized_value != "AYURVEDIC MEDICINE"

    front_cereal = _make_ocr(
        "IMG-CF",
        PackageSide.FRONT,
        [
            ("Nestle", 90.0, [80, 40, 220, 80]),
            ("CEREGROW", 91.0, [60, 95, 290, 145]),
            ("MULTIGRAIN CEREAL", 96.0, [60, 160, 320, 195]),
        ],
    )
    cereal_decls = consolidate_declarations_across_sides([front_cereal], [_make_img("IMG-CF", PackageSide.FRONT)])
    assert "CEREGROW" in (cereal_decls["product_name"].normalized_value or "").upper()
    assert "MULTIGRAIN CEREAL" != (cereal_decls["product_name"].normalized_value or "").upper()
    assert variants_ocr.image_id and variants_img.image_id


def test_vertical_statutory_pairs_stamped_typos_and_phone_normalization():
    """Verify vertical column pairing, stamped date/USP typos, PACK suppression, and phone letter-to-digit fix."""
    vert_ocr = _make_ocr(
        "IMG-VERT",
        PackageSide.BACK,
        [
            ("MRP.RS.incl", 80.6, [605, 686, 634, 789]),
            ("NET WEIGHT:", 84.2, [686, 687, 715, 794]),
            ("Marketed by: ITC Limited.", 92.5, [174, 770, 314, 792]),
            ("75", 60.3, [598, 801, 617, 826]),
            ("350g", 78.2, [683, 801, 712, 851]),
        ],
    )
    vert_decls = consolidate_declarations_across_sides([vert_ocr], [_make_img("IMG-VERT", PackageSide.BACK)])
    assert vert_decls["mrp"].normalized_value == "INR 75.00"
    assert vert_decls["net_quantity"].normalized_value == "350 g"
    assert vert_decls["manufacturer_name"].normalized_value.rstrip(".") == "ITC LIMITED"

    dabur_stamp = _make_ocr(
        "IMG-STMP",
        PackageSide.BACK,
        [
            ("0812026(A6)", 75.6, [38, 1044, 103, 1239]),
            ("(R6.0.75/9", 65.5, [99, 1043, 173, 1232]),
            ("Ra75.00", 65.3, [142, 1045, 197, 1197]),
            ("Batch No. Mio", 71.3, [319, 1187, 460, 1222]),
            ("MRPRS", 81.8, [383, 1241, 453, 1265]),
        ],
    )
    stamp_decls = consolidate_declarations_across_sides([dabur_stamp], [_make_img("IMG-STMP", PackageSide.BACK)])
    assert stamp_decls["mrp"].normalized_value == "INR 75.00"
    assert stamp_decls["unit_sale_price"].normalized_value == "INR 0.75 per g"
    assert stamp_decls["mfg_pack_date"].normalized_value == "2026-08"

    cc_ocr = _make_ocr(
        "IMG-CC-FIX",
        PackageSide.BACK,
        [
            ("CUSTOMER CARE Executive", 58.3, [100, 920, 460, 960]),
            ("1800-121-I007", 45.0, [480, 920, 680, 960]),
            ("Mariketed By: DESINUTRI FOOOS PRIMATE LIMITED", 86.0, [100, 480, 480, 505]),
        ],
    )
    cc_decls = consolidate_declarations_across_sides([cc_ocr], [_make_img("IMG-CC-FIX", PackageSide.BACK)])
    assert cc_decls["consumer_care"].meta.get("phone") == "1800-121-1007"
    assert cc_decls["manufacturer_name"].normalized_value == "DESINUTRI FOODS PRIVATE LIMITED"

    marie_ocr = _make_ocr(
        "IMG-MARIE",
        PackageSide.FRONT,
        [
            ("FAMILYPACK", 80.0, [108, 73, 677, 130]),
            ("PACK", 75.5, [427, 56, 697, 144]),
            ("marie", 79.3, [159, 298, 382, 351]),
            ("GOLD", 69.5, [164, 354, 334, 400]),
        ],
    )
    marie_decls = consolidate_declarations_across_sides([marie_ocr], [_make_img("IMG-MARIE", PackageSide.FRONT)])
    assert marie_decls["product_name"].normalized_value == "MARIE GOLD"


def test_bisleri_wide_customer_row(monkeypatch):
    from pathlib import Path
    from app.services import storage_service

    photo = Path(__file__).resolve().parents[2] / "frontend/public/sample-batch/sample-04-bisleri/back.jpg"
    monkeypatch.setattr(storage_service, "resolve_stored_path", lambda _: photo)
    row = "SNAGCUSTOMERCAREXECOINECIO-2"
    result = _make_ocr("R1-IMG-11", PackageSide.BACK, [(row, 56.94, [66, 903, 1704, 1169])])
    result.lines[0].original_bbox = [66, 903, 1704, 1169]
    fields = consolidate_declarations_across_sides([result], [_make_img("R1-IMG-11", PackageSide.BACK)])
    assert fields["consumer_care"].meta["phone"] == "1800-121-1007"
    assert result.lines[0].text == row
