import io
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from fastapi.testclient import TestClient

from app.main import app


def _load_font(size: int = 28):
    for candidate in [
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
    ]:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def _render_label(lines: list[str], size=(1200, 900)) -> bytes:
    img = Image.new("RGB", size, (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = _load_font(30)
    y = 60
    for line in lines:
        draw.text((60, y), line, fill=(10, 15, 25), font=font)
        y += 65
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_multi_side_ocr_conflict_detection_and_separate_corrections():
    created_scans = []
    with TestClient(app) as client:
        insp_token = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        admin_token = _login(client, "admin@nyayavision.in", "Admin@2026!")
        headers = {"Authorization": f"Bearer {insp_token}"}

        try:
            # --- CASE A: Multi-side consistent declarations ---
            front_img = _render_label([
                "Product Name: Masala Rolled Oats",
                "Net Quantity: 500 g",
                "MRP: Rs. 120.00 (Incl. of all taxes)",
                "Unit Sale Price: Rs. 0.24 per g",
            ])
            back_img = _render_label([
                "MRP: Rs. 120.00 (Incl. of all taxes)",
                "Manufactured by: Nyaya Foods Pvt Ltd,",
                "Plot 12 Okhla Phase III, New Delhi 110020",
                "Packed by: Metro Pack Works, Noida 201301",
                "Imported by: Global Imports Ltd, Mumbai 400001",
                "Country of Origin: India",
                "MFD: 10/2026",
                "Best Before: 10/2027",
                "Consumer Care: 1800-111-2222",
                "care@nyayafoods.in",
            ])

            meta_a = {
                "product_context": {
                    "product_name": "Masala Rolled Oats 500g",
                    "brand": "NyayaFoods",
                    "category": "cereals_grains",
                    "is_food": True,
                },
                "assignments": [{"side": "front"}, {"side": "back"}],
                "allow_duplicate_across_scans": True,
            }
            up_a = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_a)},
                files=[
                    ("files", ("oats_front.png", front_img, "image/png")),
                    ("files", ("oats_back.png", back_img, "image/png")),
                ],
            )
            assert up_a.status_code == 201, up_a.text
            scan_a = up_a.json()["scan_id"]
            created_scans.append(scan_a)

            ocr_res = client.post(f"/api/v1/inspections/{scan_a}/ocr", headers=headers)
            assert ocr_res.status_code == 200, ocr_res.text
            odata = ocr_res.json()

            # Verify NOT marked legally compliant
            assert odata["extraction_status"] == "OCR_EXTRACTED_NOT_VERIFIED"
            assert "NOT legal compliance verification" in odata["legal_disclaimer"]
            assert len(odata["per_image_ocr"]) == 2
            assert all(len(img["raw_full_text"]) > 20 for img in odata["per_image_ocr"])

            decls = odata["extracted_declarations"]
            assert decls["mrp"]["normalized_value"] == "INR 120.00"
            assert decls["mrp"]["has_conflict"] is False
            assert len(decls["mrp"]["occurrences"]) == 2  # Repeated on front & back, consolidated cleanly
            assert decls["net_quantity"]["normalized_value"] == "500 g"
            assert decls["country_of_origin"]["normalized_value"] == "INDIA"
            assert decls["mfg_pack_date"]["normalized_value"] == "2026-10"
            assert decls["best_before_expiry"]["normalized_value"] == "2027-10"
            assert decls["unit_sale_price"]["normalized_value"] == "INR 0.24 per g"
            assert decls["manufacturer_address"]["meta"].get("pin_detected") == "110020"
            assert decls["manufacturer_name"]["primary_side"] == "back"
            assert len(decls["manufacturer_name"]["primary_bbox"]) == 4

            # --- CASE B: Conflicting declarations across Front & Back + Manual Correction ---
            front_c = _render_label([
                "Product Name: Herbal Hair Oil",
                "Net Quantity: 100 ml",
                "MRP: Rs. 50.00 (Incl. of all taxes)",
            ])
            back_c = _render_label([
                "Net Quantity: 150 ml",
                "MRP: Rs. 65.00 (Incl. of all taxes)",
                "Manufactured by: Herbal Co, Pune 411001",
            ])
            meta_b = {
                "product_context": {"product_name": "Edible Cooking Oil Conflict Test", "category": "edible_oils"},
                "assignments": [{"side": "front"}, {"side": "back"}],
                "allow_duplicate_across_scans": True,
            }
            up_b = client.post(
                "/api/v1/inspections/scan",
                headers=headers,
                data={"metadata_json": json.dumps(meta_b)},
                files=[
                    ("files", ("oil_front.png", front_c, "image/png")),
                    ("files", ("oil_back.png", back_c, "image/png")),
                ],
            )
            assert up_b.status_code == 201, up_b.text
            scan_b = up_b.json()["scan_id"]
            created_scans.append(scan_b)

            ocr_b = client.post(f"/api/v1/inspections/{scan_b}/ocr", headers=headers)
            assert ocr_b.status_code == 200, ocr_b.text
            ob = ocr_b.json()

            assert ob["conflicts_count"] >= 2
            assert ob["extracted_declarations"]["mrp"]["status"] == "CONFLICT_DETECTED"
            assert ob["extracted_declarations"]["mrp"]["has_conflict"] is True
            assert ob["extracted_declarations"]["net_quantity"]["status"] == "CONFLICT_DETECTED"

            orig_mrp_text = ob["extracted_declarations"]["mrp"]["extracted_value"]

            # Save manual correction separately
            corr_res = client.patch(
                f"/api/v1/inspections/{scan_b}/declarations/correct",
                headers=headers,
                json={
                    "corrections": [
                        {
                            "field_key": "mrp",
                            "corrected_value": "Rs. 65.00 (Incl. of all taxes)",
                            "correction_reason": "Verified physical label sticker matches back panel MRP 65.",
                        }
                    ]
                },
            )
            assert corr_res.status_code == 200, corr_res.text
            cd = corr_res.json()
            assert cd["extraction_status"] == "OCR_MANUALLY_CORRECTED_NOT_VERIFIED"
            # Original OCR extraction MUST remain untouched
            assert cd["extracted_declarations"]["mrp"]["extracted_value"] == orig_mrp_text
            # Corrected value stored separately
            assert cd["corrected_declarations"]["mrp"]["corrected_value"] == "Rs. 65.00 (Incl. of all taxes)"
            assert len(cd["correction_history"]) == 1

            # GET /ocr persists both original & corrected data
            get_res = client.get(f"/api/v1/inspections/{scan_b}/ocr", headers=headers)
            assert get_res.status_code == 200
            assert get_res.json()["corrected_declarations"]["mrp"]["corrected_value"] == "Rs. 65.00 (Incl. of all taxes)"
        finally:
            for sid in created_scans:
                client.delete(
                    f"/api/v1/inspections/{sid}",
                    headers={"Authorization": f"Bearer {admin_token}"},
                )


def test_declaration_guardrails_nutrition_mfd_by_and_best_before_shelf_life():
    from app.schemas.inspection import ImageQualityMetrics, PackageSide, ReadabilityStatus, ScanImageRecord
    from app.schemas.ocr import ImageOCRResult, OCRLineBlock
    from app.services.declaration_service import consolidate_declarations_across_sides

    img_rec = ScanImageRecord(
        image_id="IMG-GUARD-1",
        side=PackageSide.BACK,
        original_filename="back.jpg",
        mime_type="image/jpeg",
        file_size_bytes=1024,
        sha256="0" * 64,
        raw_rel_path="tmp/back.jpg",
        cropped_rel_path="tmp/back_crop.png",
        preprocessed_rel_path="tmp/back_proc.png",
        quality=ImageQualityMetrics(
            blur_score=180.0,
            brightness_mean=135.0,
            contrast_std=55.0,
            glare_ratio=0.01,
            skew_angle_deg=0.0,
            perspective_corrected=False,
            auto_cropped=False,
            user_cropped=False,
            denoised=True,
            contrast_enhanced=True,
            resized=False,
            original_width_px=1200,
            original_height_px=900,
            processed_width_px=1200,
            processed_height_px=900,
            quality_score=88.0,
            readability_status=ReadabilityStatus.GOOD,
            warnings=[],
        ),
    )
    ocr_res = ImageOCRResult(
        image_id="IMG-GUARD-1",
        side=PackageSide.BACK,
        ocr_engine="rapidocr",
        canvas_width_px=1200,
        canvas_height_px=900,
        mean_confidence=92.0,
        word_count=18,
        raw_full_text="NUTRITIONALINFORMATION(^APPROX.):\nMfd. By: PepsiCo India Holdings Pvt. Ltd., Pune 411001\nPKD: 11/2026\nBest before five months\nfrom manufacture",
        lines=[
            OCRLineBlock(line_id="L1", image_id="IMG-GUARD-1", side=PackageSide.BACK, text="NUTRITIONALINFORMATION(^APPROX.):", bbox=[10, 10, 400, 40], confidence=90.0),
            OCRLineBlock(line_id="L2", image_id="IMG-GUARD-1", side=PackageSide.BACK, text="Mfd. By: PepsiCo India Holdings Pvt. Ltd., Pune 411001", bbox=[10, 50, 800, 80], confidence=92.0),
            OCRLineBlock(line_id="L3", image_id="IMG-GUARD-1", side=PackageSide.BACK, text="PKD: 11/2026", bbox=[10, 90, 220, 120], confidence=95.0),
            OCRLineBlock(line_id="L4", image_id="IMG-GUARD-1", side=PackageSide.BACK, text="Best before five months", bbox=[10, 130, 350, 160], confidence=91.0),
            OCRLineBlock(line_id="L5", image_id="IMG-GUARD-1", side=PackageSide.BACK, text="from manufacture", bbox=[10, 165, 250, 195], confidence=90.0),
        ],
    )
    decls = consolidate_declarations_across_sides([ocr_res], [img_rec])
    assert decls["product_name"].status.value == "NOT_FOUND"
    assert decls["mfg_pack_date"].normalized_value == "2026-11"
    assert decls["mfg_pack_date"].has_conflict is False
    assert "FIVE MONTHS FROM MANUFACTURE" in (decls["best_before_expiry"].normalized_value or "")


def test_real_packaging_ocr_variants_spaced_pin_rupee_r_and_consumer_care_merge():
    from app.schemas.inspection import ImageQualityMetrics, PackageSide, ReadabilityStatus, ScanImageRecord
    from app.schemas.ocr import ImageOCRResult, OCRLineBlock
    from app.services.declaration_service import consolidate_declarations_across_sides

    q = ImageQualityMetrics(
        blur_score=180.0,
        brightness_mean=140.0,
        contrast_std=55.0,
        glare_ratio=0.01,
        skew_angle_deg=0.0,
        perspective_corrected=False,
        auto_cropped=False,
        user_cropped=False,
        denoised=True,
        contrast_enhanced=True,
        resized=False,
        original_width_px=1200,
        original_height_px=900,
        processed_width_px=1200,
        processed_height_px=900,
        quality_score=92.0,
        readability_status=ReadabilityStatus.GOOD,
        warnings=[],
    )
    front_img = ScanImageRecord(
        image_id="IMG-V1",
        side=PackageSide.FRONT,
        original_filename="f.jpg",
        mime_type="image/jpeg",
        file_size_bytes=1024,
        sha256="a" * 64,
        raw_rel_path="tmp/f.jpg",
        cropped_rel_path="tmp/f_crop.png",
        preprocessed_rel_path="tmp/f_proc.png",
        quality=q,
    )
    back_img = ScanImageRecord(
        image_id="IMG-V2",
        side=PackageSide.BACK,
        original_filename="b.jpg",
        mime_type="image/jpeg",
        file_size_bytes=1024,
        sha256="b" * 64,
        raw_rel_path="tmp/b.jpg",
        cropped_rel_path="tmp/b_crop.png",
        preprocessed_rel_path="tmp/b_proc.png",
        quality=q,
    )
    front_ocr = ImageOCRResult(
        image_id="IMG-V1",
        side=PackageSide.FRONT,
        ocr_engine="rapidocr",
        canvas_width_px=1200,
        canvas_height_px=900,
        mean_confidence=85.0,
        word_count=4,
        raw_full_text="Sandal Soap\n75g",
        lines=[
            OCRLineBlock(line_id="L1", image_id="IMG-V1", side=PackageSide.FRONT, text="Sandal Soap", bbox=[20, 40, 320, 110], confidence=88.0),
            OCRLineBlock(line_id="L2", image_id="IMG-V1", side=PackageSide.FRONT, text="75g", bbox=[20, 140, 120, 180], confidence=84.0),
        ],
    )
    back_ocr = ImageOCRResult(
        image_id="IMG-V2",
        side=PackageSide.BACK,
        ocr_engine="rapidocr",
        canvas_width_px=1200,
        canvas_height_px=900,
        mean_confidence=88.0,
        word_count=35,
        raw_full_text="Mfd.by:Karnataka Soaps & Detergents Ltd.\nBengaluru-560 055, India.\nMRP.:R42/-(Incl.,ofalltaxes)\nUnitSalePrice:R0.56perg\nMFD.:February2025\nBest before 3years from MFD\nContactCustomer careat Toll free number18004251103\nE-mail.promysoresandal@gmail.com",
        lines=[
            OCRLineBlock(line_id="B1", image_id="IMG-V2", side=PackageSide.BACK, text="Mfd.by:Karnataka Soaps & Detergents Ltd.", bbox=[20, 20, 600, 50], confidence=90.0),
            OCRLineBlock(line_id="B2", image_id="IMG-V2", side=PackageSide.BACK, text="Bengaluru-560 055, India.", bbox=[20, 60, 400, 90], confidence=89.0),
            OCRLineBlock(line_id="B3", image_id="IMG-V2", side=PackageSide.BACK, text="MRP.:R42/-(Incl.,ofalltaxes)", bbox=[20, 100, 420, 130], confidence=88.0),
            OCRLineBlock(line_id="B4", image_id="IMG-V2", side=PackageSide.BACK, text="UnitSalePrice:R0.56perg", bbox=[20, 140, 380, 170], confidence=87.0),
            OCRLineBlock(line_id="B5", image_id="IMG-V2", side=PackageSide.BACK, text="MFD.:February2025", bbox=[20, 180, 300, 210], confidence=88.0),
            OCRLineBlock(line_id="B6", image_id="IMG-V2", side=PackageSide.BACK, text="Best before 3years from MFD", bbox=[20, 220, 420, 250], confidence=89.0),
            OCRLineBlock(line_id="B7", image_id="IMG-V2", side=PackageSide.BACK, text="ContactCustomer careat Toll free number18004251103", bbox=[20, 260, 600, 290], confidence=86.0),
            OCRLineBlock(line_id="B8", image_id="IMG-V2", side=PackageSide.BACK, text="E-mail.promysoresandal@gmail.com", bbox=[20, 300, 500, 330], confidence=88.0),
        ],
    )
    decls = consolidate_declarations_across_sides([front_ocr, back_ocr], [front_img, back_img])
    assert decls["mrp"].normalized_value == "INR 42.00"
    assert decls["mrp"].meta.get("inclusive_of_all_taxes") == "YES"
    assert decls["unit_sale_price"].normalized_value == "INR 0.56 per g"
    assert decls["manufacturer_address"].meta.get("pin_detected") == "560055"
    assert decls["mfg_pack_date"].normalized_value == "2025-02"
    assert decls["mfg_pack_date"].has_conflict is False
    assert decls["consumer_care"].has_conflict is False
    assert decls["product_name"].has_conflict is False


def test_multicolumn_tabular_stamped_declarations_and_food_classification():
    from app.schemas.inspection import ImageQualityMetrics, PackageSide, ReadabilityStatus, ScanImageRecord
    from app.schemas.ocr import ImageOCRResult, OCRLineBlock
    from app.services.declaration_service import (
        consolidate_declarations_across_sides,
        infer_product_context_from_ocr,
    )

    q = ImageQualityMetrics(
        blur_score=190.0,
        brightness_mean=142.0,
        contrast_std=58.0,
        glare_ratio=0.01,
        skew_angle_deg=0.0,
        perspective_corrected=False,
        auto_cropped=False,
        user_cropped=False,
        denoised=True,
        contrast_enhanced=True,
        resized=False,
        original_width_px=1200,
        original_height_px=2000,
        processed_width_px=1200,
        processed_height_px=2000,
        quality_score=91.0,
        readability_status=ReadabilityStatus.GOOD,
        warnings=[],
    )
    front_img = ScanImageRecord(
        image_id="IMG-MC-F",
        side=PackageSide.FRONT,
        original_filename="f.jpg",
        mime_type="image/jpeg",
        file_size_bytes=1024,
        sha256="c" * 64,
        raw_rel_path="tmp/f.jpg",
        cropped_rel_path="tmp/f_crop.png",
        preprocessed_rel_path="tmp/f_proc.png",
        quality=q,
    )
    back_img = ScanImageRecord(
        image_id="IMG-MC-B",
        side=PackageSide.BACK,
        original_filename="b.jpg",
        mime_type="image/jpeg",
        file_size_bytes=1024,
        sha256="d" * 64,
        raw_rel_path="tmp/b.jpg",
        cropped_rel_path="tmp/b_crop.png",
        preprocessed_rel_path="tmp/b_proc.png",
        quality=q,
    )
    front_ocr = ImageOCRResult(
        image_id="IMG-MC-F",
        side=PackageSide.FRONT,
        ocr_engine="rapidocr",
        canvas_width_px=1200,
        canvas_height_px=1600,
        mean_confidence=82.0,
        word_count=10,
        raw_full_text="Protein Rich\nRagi\nmix\nCheelas\nNetWeight250g\n2023.09.14.12:22",
        lines=[
            OCRLineBlock(line_id="F1", image_id="IMG-MC-F", side=PackageSide.FRONT, text="Protein Rich", bbox=[430, 697, 683, 745], confidence=86.7),
            OCRLineBlock(line_id="F2", image_id="IMG-MC-F", side=PackageSide.FRONT, text="Ragi", bbox=[448, 741, 662, 840], confidence=78.9),
            OCRLineBlock(line_id="F3", image_id="IMG-MC-F", side=PackageSide.FRONT, text="mix", bbox=[661, 841, 712, 870], confidence=70.6),
            OCRLineBlock(line_id="F4", image_id="IMG-MC-F", side=PackageSide.FRONT, text="Cheelas", bbox=[357, 852, 773, 966], confidence=81.7),
            OCRLineBlock(line_id="F5", image_id="IMG-MC-F", side=PackageSide.FRONT, text="NetWeight250g", bbox=[159, 1490, 341, 1536], confidence=91.1),
            OCRLineBlock(line_id="F6", image_id="IMG-MC-F", side=PackageSide.FRONT, text="2023.09.14.12:22", bbox=[865, 1571, 1161, 1601], confidence=81.7),
        ],
    )
    back_ocr = ImageOCRResult(
        image_id="IMG-MC-B",
        side=PackageSide.BACK,
        ocr_engine="rapidocr",
        canvas_width_px=1200,
        canvas_height_px=2000,
        mean_confidence=86.5,
        word_count=45,
        raw_full_text=(
            "Protein Rich\nRagi\nCheela\nINGREDIENTS\nRagi, Split Chickpeas\n"
            "Nutritional Information\nEnergy (kcal) 363.74\nNet Weight 250g\n"
            "MRP (Incl. of all Taxes):\nUnit Sale Price ₹: RS. 199/-\n0.79/G\n"
            "Batch No: SAMRC153\nDate of Mfg: 02:06-23\n"
            "Manufactured By:\nSAMASTA FOODS PVT. LTD.\n"
            "Khasra No 188/2 Gram Rampura\nJaipur-302020. Rajasthan. India\n"
            "fssai 12221999000062\nMarketed By:\nWHOLESOUL CONSUMER PRODUCTS\nPRIVATE LIMITED\n"
            "STORE IN A COOL AND DRY PLACE\n109, Tricity Plaza, Peer Muchala, Mohali, Punjab\n"
            "BEST BEFORE 9 MONTHS\nFROM MANUFACTURE\nAPRODUCTOFINDIA\n"
            "FOR COMPLAINTS, FEEDBACK AND QUERIES CONTACT:\nCUSTOMER CARE EXECUTIVE NUMBER.\n"
            "BEECO-FRIENDLY\nMob:+918699911996\nEmail-info@thenaturikco.com"
        ),
        lines=[
            OCRLineBlock(line_id="B01", image_id="IMG-MC-B", side=PackageSide.BACK, text="Protein Rich", bbox=[302, 733, 447, 769], confidence=85.0),
            OCRLineBlock(line_id="B02", image_id="IMG-MC-B", side=PackageSide.BACK, text="Ragi", bbox=[304, 764, 399, 810], confidence=82.0),
            OCRLineBlock(line_id="B03", image_id="IMG-MC-B", side=PackageSide.BACK, text="Cheela", bbox=[301, 804, 426, 851], confidence=83.5),
            OCRLineBlock(line_id="B04", image_id="IMG-MC-B", side=PackageSide.BACK, text="INGREDIENTS", bbox=[116, 881, 281, 910], confidence=90.0),
            OCRLineBlock(line_id="B05", image_id="IMG-MC-B", side=PackageSide.BACK, text="Ragi, Split Chickpeas", bbox=[116, 914, 580, 942], confidence=88.0),
            OCRLineBlock(line_id="B06", image_id="IMG-MC-B", side=PackageSide.BACK, text="Net Weight", bbox=[125, 1143, 263, 1170], confidence=84.0),
            OCRLineBlock(line_id="B07", image_id="IMG-MC-B", side=PackageSide.BACK, text="250g", bbox=[373, 1137, 445, 1175], confidence=88.0),
            OCRLineBlock(line_id="B08", image_id="IMG-MC-B", side=PackageSide.BACK, text="MRP (Incl. of all Taxes):", bbox=[125, 1182, 375, 1211], confidence=87.0),
            OCRLineBlock(line_id="B09", image_id="IMG-MC-B", side=PackageSide.BACK, text="Unit Sale Price ₹: RS. 199/-", bbox=[124, 1218, 460, 1252], confidence=83.2),
            OCRLineBlock(line_id="B10", image_id="IMG-MC-B", side=PackageSide.BACK, text="0.79/G", bbox=[326, 1244, 417, 1275], confidence=66.0),
            OCRLineBlock(line_id="B11", image_id="IMG-MC-B", side=PackageSide.BACK, text="Batch No:", bbox=[123, 1263, 242, 1290], confidence=89.0),
            OCRLineBlock(line_id="B12", image_id="IMG-MC-B", side=PackageSide.BACK, text="SAMRC153", bbox=[335, 1268, 471, 1305], confidence=80.2),
            OCRLineBlock(line_id="B13", image_id="IMG-MC-B", side=PackageSide.BACK, text="Date of Mfg:", bbox=[122, 1303, 270, 1335], confidence=83.0),
            OCRLineBlock(line_id="B14", image_id="IMG-MC-B", side=PackageSide.BACK, text="02:06-23", bbox=[319, 1296, 458, 1333], confidence=77.1),
            OCRLineBlock(line_id="B15", image_id="IMG-MC-B", side=PackageSide.BACK, text="Manufactured By:", bbox=[110, 1362, 318, 1391], confidence=85.0),
            OCRLineBlock(line_id="B16", image_id="IMG-MC-B", side=PackageSide.BACK, text="SAMASTA FOODS PVT. LTD.", bbox=[111, 1390, 419, 1415], confidence=90.2),
            OCRLineBlock(line_id="B17", image_id="IMG-MC-B", side=PackageSide.BACK, text="Khasra No 188/2 Gram Rampura", bbox=[110, 1414, 473, 1445], confidence=89.9),
            OCRLineBlock(line_id="B18", image_id="IMG-MC-B", side=PackageSide.BACK, text="Jaipur-302020. Rajasthan. India", bbox=[108, 1468, 465, 1499], confidence=92.4),
            OCRLineBlock(line_id="B19", image_id="IMG-MC-B", side=PackageSide.BACK, text="fssai 12221999000062", bbox=[122, 1515, 490, 1555], confidence=89.4),
            OCRLineBlock(line_id="B20", image_id="IMG-MC-B", side=PackageSide.BACK, text="Marketed By:", bbox=[106, 1575, 264, 1608], confidence=89.1),
            OCRLineBlock(line_id="B21", image_id="IMG-MC-B", side=PackageSide.BACK, text="WHOLESOUL CONSUMER PRODUCTS", bbox=[106, 1606, 551, 1639], confidence=90.9),
            OCRLineBlock(line_id="B22", image_id="IMG-MC-B", side=PackageSide.BACK, text="PRIVATE LIMITED", bbox=[108, 1635, 309, 1663], confidence=90.9),
            OCRLineBlock(line_id="B23", image_id="IMG-MC-B", side=PackageSide.BACK, text="STORE IN A COOL AND DRY PLACE", bbox=[589, 1633, 1020, 1661], confidence=86.5),
            OCRLineBlock(line_id="B24", image_id="IMG-MC-B", side=PackageSide.BACK, text="109, Tricity Plaza, Peer Muchala, Mohali,", bbox=[105, 1661, 544, 1698], confidence=92.8),
            OCRLineBlock(line_id="B25", image_id="IMG-MC-B", side=PackageSide.BACK, text="BEST BEFORE 9 MONTHS", bbox=[589, 1675, 904, 1703], confidence=94.1),
            OCRLineBlock(line_id="B26", image_id="IMG-MC-B", side=PackageSide.BACK, text="Punjab", bbox=[104, 1690, 195, 1721], confidence=86.0),
            OCRLineBlock(line_id="B27", image_id="IMG-MC-B", side=PackageSide.BACK, text="FROM MANUFACTURE", bbox=[588, 1703, 871, 1731], confidence=87.5),
            OCRLineBlock(line_id="B28", image_id="IMG-MC-B", side=PackageSide.BACK, text="APRODUCTOFINDIA", bbox=[586, 1741, 864, 1769], confidence=88.5),
            OCRLineBlock(line_id="B29", image_id="IMG-MC-B", side=PackageSide.BACK, text="FOR COMPLAINTS, FEEDBACK AND QUERIES CONTACT:", bbox=[102, 1799, 541, 1837], confidence=87.6),
            OCRLineBlock(line_id="B30", image_id="IMG-MC-B", side=PackageSide.BACK, text="CUSTOMER CARE EXECUTIVE NUMBER.", bbox=[103, 1854, 586, 1892], confidence=89.6),
            OCRLineBlock(line_id="B31", image_id="IMG-MC-B", side=PackageSide.BACK, text="BEECO-FRIENDLY", bbox=[635, 1874, 714, 1888], confidence=83.9),
            OCRLineBlock(line_id="B32", image_id="IMG-MC-B", side=PackageSide.BACK, text="Mob:-918699911996", bbox=[104, 1882, 356, 1913], confidence=87.0),
            OCRLineBlock(line_id="B33", image_id="IMG-MC-B", side=PackageSide.BACK, text="Email-info@thenaturikco.com", bbox=[102, 1935, 474, 1972], confidence=90.2),
        ],
    )
    decls = consolidate_declarations_across_sides([front_ocr, back_ocr], [front_img, back_img])
    pctx, _ = infer_product_context_from_ocr([front_ocr, back_ocr], {"category": "retail_non_food", "is_food": False})

    assert pctx["category"] == "cereals_grains" and pctx["is_food"] is True
    assert decls["product_name"].normalized_value == "PROTEIN RICH RAGI CHEELA MIX"
    assert decls["manufacturer_name"].normalized_value == "SAMASTA FOODS PVT. LTD."
    assert "302020" in (decls["manufacturer_address"].normalized_value or "")
    assert "WHOLESOUL CONSUMER PRODUCTS PRIVATE LIMITED" in (decls["marketed_by"].normalized_value or "")
    assert "STORE IN" not in (decls["marketed_by"].normalized_value or "")
    assert decls["net_quantity"].normalized_value == "250 g"
    assert decls["mrp"].normalized_value == "INR 199.00"
    assert decls["unit_sale_price"].normalized_value == "INR 0.79 per g"
    assert decls["unit_sale_price"].status.value == "NEEDS_MANUAL_REVIEW"  # Honest 66.0% < 85%
    assert decls["mfg_pack_date"].normalized_value == "02/06/2023"
    assert decls["mfg_pack_date"].status.value == "NEEDS_MANUAL_REVIEW"
    assert decls["batch_lot_number"].normalized_value == "SAMRC153"
    assert decls["batch_lot_number"].status.value == "NEEDS_MANUAL_REVIEW"  # Honest 80.2% < 85%
    assert decls["best_before_expiry"].meta.get("duration_value") == "9"
    assert decls["best_before_expiry"].meta.get("derived_expiry_date") == "2024-03-02"
    assert decls["consumer_care"].meta.get("phone") == "+91 86999 11996"
    assert decls["consumer_care"].meta.get("email") == "info@thenaturikco.com"
    assert "Ragi" not in (decls["consumer_care"].normalized_value or "")
    assert "BEECO" not in (decls["consumer_care"].normalized_value or "")
    assert decls["country_of_origin"].normalized_value == "INDIA"
    assert "Batch" not in (decls["other_declarations"].extracted_value or "")
    assert "Marketed" not in (decls["other_declarations"].extracted_value or "")
