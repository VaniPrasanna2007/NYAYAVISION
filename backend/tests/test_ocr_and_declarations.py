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
                    "category": "retail_food",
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
                "product_context": {"product_name": "Herbal Hair Oil Conflict Test", "category": "cosmetics_toiletries"},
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
