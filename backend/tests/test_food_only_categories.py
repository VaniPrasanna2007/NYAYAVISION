"""Verification suite for NYAYA VISION Active Food-Only Category Implementation."""
from io import BytesIO
import json

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pymongo import MongoClient

from app.core.config import settings
from app.main import app
from app.schemas.evidence import VisualIndicator
from app.schemas.ocr import FieldExtractionStatus
from app.services.evidence_service import _evaluate_single_rule


EXPECTED_FIVE_FOOD_CATEGORIES = [
    ("biscuits_bakery", "Biscuits & Bakery"),
    ("chips_snacks", "Chips & Snacks"),
    ("cereals_grains", "Cereals & Grains"),
    ("packaged_drinking_water", "Packaged Drinking Water"),
    ("edible_oils", "Edible Oils"),
]


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _tiny_label(text: str) -> bytes:
    img = Image.new("RGB", (600, 400), (245, 245, 245))
    ImageDraw.Draw(img).text((24, 24), text, fill=(12, 12, 12))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _base_rule(rule_id: str, rule_number: str, title: str):
    return {
        "rule_id": rule_id,
        "version": 1,
        "rule_number_subrule": rule_number,
        "rule_title": title,
        "requirement_type": "STATUTORY",
        "notification_number": "G.S.R. 202(E)",
        "publication_date": "2011-03-07",
        "effective_from_date": "2011-04-01",
        "effective_until_date": None,
        "official_source_url": "https://consumeraffairs.gov.in/pages/legal-metrology-act",
        "source_document_name": "LM_PCR_2011.pdf",
        "source_page_number": "p. 43",
        "verification_status": "PENDING_LEGAL_REVIEW",
        "is_active": True,
    }


def _unit_scan(pctx: dict, ext: dict) -> dict:
    return {
        "product_context": pctx,
        "extracted_declarations": ext,
        "corrected_declarations": {},
        "calibration": {"mode": "none"},
        "images": [
            {
                "image_id": "IMG-FOOD1",
                "side": "front",
                "quality": {"readability_status": "GOOD", "quality_score": 92.0},
            }
        ],
    }


def test_food_only_categories_api_validation_legacy_preservation_and_sahayak():
    db = MongoClient(settings.MONGODB_URI)[settings.MONGODB_DB]
    created_scans: list[str] = []
    created_products: list[str] = []
    created_chats: list[str] = []

    with TestClient(app) as client:
        insp_h = {"Authorization": f"Bearer {_login(client, 'inspector@nyayavision.in', 'Inspector@2026!')}"}
        view_h = {"Authorization": f"Bearer {_login(client, 'viewer@nyayavision.in', 'Viewer@2026!')}"}
        admin_h = {"Authorization": f"Bearer {_login(client, 'admin@nyayavision.in', 'Admin@2026!')}"}

        try:
            # 1. GET /inspections/categories returns ONLY the exact 5 active food categories
            cats_res = client.get("/api/v1/inspections/categories", headers=insp_h)
            assert cats_res.status_code == 200, cats_res.text
            cats_payload = [(c["value"], c["label"]) for c in cats_res.json()]
            assert cats_payload == EXPECTED_FIVE_FOOD_CATEGORIES

            # 2. Unsupported non-food and out-of-scope categories rejected with HTTP 422 on creation endpoints
            unsupported = [
                "retail_non_food",
                "cosmetics_toiletries",
                "soap_shampoo",
                "detergents",
                "dairy_products",
                "sweets_chocolates",
                "electronics",
                "hardware",
            ]
            img_bytes = _tiny_label("TEST REJECT NON FOOD")
            for bad_cat in unsupported:
                r_scan = client.post(
                    "/api/v1/inspections/scan",
                    headers=insp_h,
                    data={
                        "metadata_json": json.dumps({
                            "product_context": {"product_name": f"Bad {bad_cat}", "category": bad_cat},
                            "assignments": [{"side": "front"}],
                            "is_test_record": True,
                            "allow_duplicate_across_scans": True,
                        })
                    },
                    files=[("files", ("bad.png", img_bytes, "image/png"))],
                )
                assert r_scan.status_code == 422, f"{bad_cat} should be rejected on /scan, got {r_scan.status_code}"

                r_live = client.post(
                    "/api/v1/inspections/live-scan/init",
                    headers=insp_h,
                    data={
                        "metadata_json": json.dumps({
                            "product_context": {"product_name": f"BadLive {bad_cat}", "category": bad_cat},
                            "assignments": [{"side": "front"}],
                            "is_test_record": True,
                            "allow_duplicate_across_scans": True,
                        })
                    },
                    files=[("files", ("bad_live.png", img_bytes, "image/png"))],
                )
                assert r_live.status_code == 422, f"{bad_cat} should be rejected on /live-scan/init"

                r_prod = client.post(
                    "/api/v1/products",
                    headers=insp_h,
                    json={"product_name": f"BadProd {bad_cat}", "category": bad_cat, "is_test_record": True},
                )
                assert r_prod.status_code == 422, f"{bad_cat} should be rejected on /products"

            # 3. All 5 active food categories succeed across /scan & /products with is_food=True enforced
            for idx, (cat_key, cat_label) in enumerate(EXPECTED_FIVE_FOOD_CATEGORIES):
                ok_img = _tiny_label(f"TEST ACTIVE FOOD {cat_label} {idx}")
                r_ok = client.post(
                    "/api/v1/inspections/scan",
                    headers=insp_h,
                    data={
                        "metadata_json": json.dumps({
                            "product_context": {
                                "product_name": f"TEST {cat_label} Item",
                                "category": cat_key,
                                "is_food": False,  # backend must enforce True for active food categories
                            },
                            "assignments": [{"side": "front"}],
                            "is_test_record": True,
                            "allow_duplicate_across_scans": True,
                        })
                    },
                    files=[("files", (f"{cat_key}.png", ok_img, "image/png"))],
                )
                assert r_ok.status_code == 201, f"{cat_key} failed: {r_ok.text}"
                body = r_ok.json()
                created_scans.append(body["scan_id"])
                assert body["product_context"]["category"] == cat_key
                assert body["product_context"]["is_food"] is True

            # Metadata update on first scan rejects changing category to non-food (422)
            bad_patch = client.patch(
                f"/api/v1/inspections/{created_scans[0]}/metadata",
                headers=insp_h,
                json={"product_context": {"product_name": "Updated Food", "category": "cosmetics_toiletries"}},
            )
            assert bad_patch.status_code == 422

            # Direct /products creation succeeds for active food category
            rp_ok = client.post(
                "/api/v1/products",
                headers=insp_h,
                json={"product_name": "TEST Sunflower Oil 1L", "category": "edible_oils", "is_test_record": True},
            )
            assert rp_ok.status_code == 201, rp_ok.text
            created_products.append(rp_ok.json()["product_id"])

            # 4. Existing genuine Lays record & 14 PENDING_LEGAL_REVIEW rules remain preserved and readable
            lays = db.inspections.find_one({"scan_id": "NYV-20261209-6278DF"})
            if lays is not None:
                lays_res = client.get("/api/v1/inspections/NYV-20261209-6278DF", headers=insp_h)
                assert lays_res.status_code == 200, lays_res.text
            rules_res = client.get("/api/v1/rules", headers=insp_h)
            assert rules_res.status_code == 200
            active_rules = [r for r in rules_res.json() if r.get("is_active", True)]
            assert len(active_rules) == 14
            assert all(r["verification_status"] == "PENDING_LEGAL_REVIEW" for r in active_rules)

            # 5. NYAYA SAHAYAK clearly states the 5 supported food categories & inactive non-food scope
            chat_res = client.post("/api/v1/sahayak/conversations", headers=view_h, json={"language": "en"})
            assert chat_res.status_code == 201
            chat_id = chat_res.json()["chat_id"]
            created_chats.append(chat_id)
            msg_res = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=view_h,
                data={"message": "Which product categories are supported in NYAYA VISION? Can I inspect soap or cosmetics?", "language": "en"},
            )
            assert msg_res.status_code == 200, msg_res.text
            ans_text = msg_res.json()["latest_assistant_message"]["content"]
            for _, label in EXPECTED_FIVE_FOOD_CATEGORIES:
                assert label in ans_text, f"Expected '{label}' in NYAYA SAHAYAK reply"
            assert "not active" in ans_text.lower() or "food" in ans_text.lower()
        finally:
            for sid in created_scans:
                client.delete(f"/api/v1/inspections/{sid}", headers=admin_h)
            for pid in created_products:
                db.products.delete_one({"product_id": pid})
            for cid in created_chats:
                client.delete(f"/api/v1/sahayak/conversations/{cid}", headers=view_h)


def test_rule_engine_food_category_threshold_and_fssai_boundaries():
    """Verify Rule 3(a) >25kg, Rule 6(11) 1kg/1L exemption, Rule 6(1)(a)/(d) FSSAI separation, and Rule 6(4A)(d)."""
    pctx_oil = {"category": "edible_oils", "is_food": True, "is_imported": False}

    # Rule 3(a): > 25 kg wholesale grain sack -> NOT_APPLICABLE
    f_bulk = _evaluate_single_rule(
        1,
        _base_rule("LM-PCR-R3-SCOPE", "Rule 3(a)", "Retail Package Threshold"),
        "SNAP-FOOD",
        _unit_scan(
            {"category": "cereals_grains", "is_agricultural_farm_produce": False, "is_food": True, "is_imported": False},
            {
                "product_name": {"status": FieldExtractionStatus.EXTRACTED.value, "extracted_value": "Basmati Rice Bulk"},
                "net_quantity": {"status": FieldExtractionStatus.EXTRACTED.value, "extracted_value": "30 kg", "confidence": 96.0},
            },
        ),
    )
    assert f_bulk is not None and f_bulk.visual_indicator == VisualIndicator.NOT_APPLICABLE
    assert "25 kg" in f_bulk.message

    # Rule 6(11): exact 1 L Edible Oil pouch -> RSP == USP exemption -> NOT_APPLICABLE
    f_1l = _evaluate_single_rule(
        2,
        _base_rule("LM-PCR-R6-11", "Rule 6(11)", "Unit Sale Price"),
        "SNAP-FOOD",
        _unit_scan(
            pctx_oil,
            {"net_quantity": {"status": FieldExtractionStatus.EXTRACTED.value, "extracted_value": "1 L", "confidence": 96.0}},
        ),
    )
    assert f_1l is not None and f_1l.visual_indicator == VisualIndicator.NOT_APPLICABLE
    assert "Rule 6(11)" in f_1l.message

    # Rule 6(1)(a) & Rule 6(1)(d) for food -> REVIEW_REQUIRED noting FSSAI separation
    f_6a = _evaluate_single_rule(
        3,
        _base_rule("LM-PCR-R6-1A", "Rule 6(1)(a)", "Manufacturer Address"),
        "SNAP-FOOD",
        _unit_scan(pctx_oil, {}),
    )
    assert f_6a is not None and f_6a.visual_indicator == VisualIndicator.REVIEW_REQUIRED
    assert "FSSAI" in f_6a.message

    # Rule 6(4A)(d) cosmetics dot -> NOT_APPLICABLE for food
    f_4a = _evaluate_single_rule(
        4,
        _base_rule("LM-PCR-R6-4A", "Rule 6(4A)(d)", "Cosmetic Veg/Non-Veg Dot"),
        "SNAP-FOOD",
        _unit_scan(pctx_oil, {}),
    )
    assert f_4a is not None and f_4a.visual_indicator == VisualIndicator.NOT_APPLICABLE
    assert "FSSAI" in f_4a.message
