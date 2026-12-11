import io
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pypdf import PdfReader

from app.core.config import settings
from app.main import app


def _font(size: int = 30):
    for p in [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def _render_png(lines: list[str], size=(1200, 900)) -> bytes:
    img = Image.new("RGB", size, (250, 248, 240))
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 30, size[0] - 30, size[1] - 30], fill=(255, 255, 255), outline=(15, 30, 54), width=14)
    draw.rectangle([30, 30, size[0] - 30, 90], fill=(15, 30, 54))
    f = _font(32)
    y = 130
    for ln in lines:
        draw.text((110, y), ln, fill=(10, 15, 25), font=f)
        y += 75
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def _extract_docx_all_text(doc: Document) -> str:
    parts = [p.text for p in doc.paragraphs if p.text]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                if cell.text:
                    parts.append(cell.text)
    for sec in doc.sections:
        for p in sec.header.paragraphs:
            if p.text:
                parts.append(p.text)
        for p in sec.footer.paragraphs:
            if p.text:
                parts.append(p.text)
    return "\n".join(parts)


def test_compliance_report_pdf_and_docx_end_to_end():
    created_scans: list[str] = []
    created_product_id: str | None = None

    with TestClient(app) as client:
        insp_headers = {"Authorization": f"Bearer {_login(client, 'inspector@nyayavision.in', 'Inspector@2026!')}"}
        rev_headers = {"Authorization": f"Bearer {_login(client, 'reviewer@nyayavision.in', 'Reviewer@2026!')}"}
        viewer_headers = {"Authorization": f"Bearer {_login(client, 'viewer@nyayavision.in', 'Viewer@2026!')}"}
        admin_headers = {"Authorization": f"Bearer {_login(client, 'admin@nyayavision.in', 'Admin@2026!')}"}

        try:
            front_bytes = _render_png([
                "Product Name: Organic Herbal Soap Bar",
                "Net Quantity: 125 g",
                "MRP: Rs. 149.00",  # Intentionally missing inclusive of all taxes -> Potential Issues
            ])
            back_bytes = _render_png([
                "Manufactured by: HerbCraft Botanics Pvt Ltd",
                "Plot 42, Industrial Area, Jaipur 302013",
                "PKD: 11/2026",
                "Consumer Care: care@herbcraft.in 1800-111-2222",
            ])
            supporting_bytes = _render_png([
                "Side Crease Close-Up Reference Photo",
                "Physical ruler check along net quantity panel",
            ], size=(800, 500))

            meta = {
                "product_context": {
                    "product_name": "Organic Herbal Soap Bar 125g",
                    "brand": "HerbCraft",
                    "category": "cosmetics_toiletries",
                    "is_food": False,
                    "is_imported": False,
                },
                "calibration": {"mode": "none"},
                "assignments": [{"side": "front"}, {"side": "back"}],
                "allow_duplicate_across_scans": True,
            }

            up = client.post(
                "/api/v1/inspections/scan",
                headers=insp_headers,
                data={"metadata_json": json.dumps(meta)},
                files=[
                    ("files", ("soap_front.png", front_bytes, "image/png")),
                    ("files", ("soap_back.png", back_bytes, "image/png")),
                ],
            )
            assert up.status_code == 201, up.text
            scan_data = up.json()
            scan_id = scan_data["scan_id"]
            inspection_id = scan_data["inspection_id"]
            created_product_id = scan_data.get("product_id")
            created_scans.append(scan_id)
            front_img_id = scan_data["images"][0]["image_id"]

            # 1. Viewer cannot generate reports or attach supporting photographs (403)
            v_gen = client.post(
                f"/api/v1/reports/{scan_id}/generate",
                headers=viewer_headers,
                json={"reason": "Unauthorized report attempt"},
            )
            assert v_gen.status_code == 403

            v_att = client.post(
                f"/api/v1/reports/{scan_id}/attachments",
                headers=viewer_headers,
                data={"caption": "Unauthorized attachment"},
                files={"file": ("sup.png", supporting_bytes, "image/png")},
            )
            assert v_att.status_code == 403

            # 2. Generate v1 report BEFORE OCR/evaluation -> Incomplete Inspection
            gen_v1 = client.post(
                f"/api/v1/reports/{scan_id}/generate",
                headers=insp_headers,
                json={"reason": "Pre-OCR baseline snapshot"},
            )
            assert gen_v1.status_code == 200, gen_v1.text
            r1 = gen_v1.json()
            assert r1["version"] == 1
            assert r1["preliminary_status"] == "Incomplete Inspection"

            # 3. Attach supporting photograph (Inspector)
            sup_caption = "Close-up of folded side seam near MRP statement"
            att_res = client.post(
                f"/api/v1/reports/{scan_id}/attachments",
                headers=insp_headers,
                data={"caption": sup_caption},
                files={"file": ("crease_closeup.png", supporting_bytes, "image/png")},
            )
            assert att_res.status_code == 200, att_res.text
            assert len(att_res.json()["supporting_attachments"]) == 1

            # 4. Run OCR + Evidence Evaluation + Reviewer confirmation + Reviewer comment
            ocr_res = client.post(f"/api/v1/inspections/{scan_id}/ocr", headers=insp_headers)
            assert ocr_res.status_code == 200, ocr_res.text

            eval_res = client.post(f"/api/v1/inspections/{scan_id}/evaluate", headers=insp_headers)
            assert eval_res.status_code == 200, eval_res.text
            findings = eval_res.json()["findings"]
            mrp_finding = next(f for f in findings if f["rule_id"] == "LM-PCR-R6-1E")
            assert mrp_finding["visual_indicator"] == "POTENTIAL_ISSUE"

            patch_res = client.patch(
                f"/api/v1/inspections/{scan_id}/findings/{mrp_finding['finding_id']}",
                headers=rev_headers,
                json={
                    "visual_indicator": "POTENTIAL_ISSUE",
                    "reason": "Reviewer confirmed missing 'inclusive of all taxes' text on front panel.",
                },
            )
            assert patch_res.status_code == 200, patch_res.text

            cmt_res = client.post(
                f"/api/v1/inspections/{scan_id}/comments",
                headers=rev_headers,
                json={
                    "text": "Verified against physical retail carton; tax clause omitted.",
                    "finding_id": mrp_finding["finding_id"],
                    "image_id": front_img_id,
                    "side": "front",
                },
            )
            assert cmt_res.status_code == 200, cmt_res.text

            # 5. Generate v2 report with custom limitations note -> Potential Issues Found
            custom_lim = "Unscaled smartphone capture; Rule 7 millimeter check requires physical vernier verification."
            gen_v2 = client.post(
                f"/api/v1/reports/{scan_id}/generate",
                headers=rev_headers,
                json={
                    "reason": "Post-OCR and reviewer verification report",
                    "custom_limitations_note": custom_lim,
                },
            )
            assert gen_v2.status_code == 200, gen_v2.text
            r2 = gen_v2.json()
            assert r2["version"] == 2
            assert r2["preliminary_status"] == "Potential Issues Found"
            assert r2["annotated_images_count"] == 2
            assert r2["supporting_attachments_count"] == 1
            assert r2["reviewer_confirmed_count"] >= 1
            assert r2["automated_findings_count"] >= 1

            # 6. Download v2 PDF (viewer read-only permitted) & inspect real extracted text
            pdf_dl = client.get(
                f"/api/v1/reports/{scan_id}/{r2['report_id']}/download?format=pdf",
                headers=viewer_headers,
            )
            assert pdf_dl.status_code == 200
            assert pdf_dl.headers["content-type"] == "application/pdf"
            assert pdf_dl.content.startswith(b"%PDF")

            reader = PdfReader(io.BytesIO(pdf_dl.content))
            assert len(reader.pages) >= 2
            pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
            assert scan_id in pdf_text
            assert inspection_id in pdf_text
            assert "Organic Herbal Soap Bar 125g" in pdf_text
            assert "NOT an official Government of India certificate" in pdf_text
            assert "Potential Issues Found" in pdf_text
            assert "LM-PCR-R6-1E" in pdf_text
            assert "Reviewer-Confirmed" in pdf_text
            assert "Automated" in pdf_text
            assert sup_caption in pdf_text
            assert custom_lim in pdf_text
            assert "Legal Metrology" in pdf_text

            # 7. Download v2 editable DOCX & inspect structure, tables, inline images & real text
            docx_dl = client.get(
                f"/api/v1/reports/{scan_id}/{r2['report_id']}/download?format=docx",
                headers=viewer_headers,
            )
            assert docx_dl.status_code == 200
            assert "wordprocessingml.document" in docx_dl.headers["content-type"]

            doc = Document(io.BytesIO(docx_dl.content))
            assert len(doc.tables) >= 4
            assert len(doc.inline_shapes) >= 3  # Originals + annotated + supporting photo
            docx_text = _extract_docx_all_text(doc)
            assert scan_id in docx_text
            assert inspection_id in docx_text
            assert "Organic Herbal Soap Bar 125g" in docx_text
            assert "NOT an official government certificate" in docx_text
            assert "LM-PCR-R6-1E" in docx_text
            assert sup_caption in docx_text
            assert custom_lim in docx_text

            # 8. Manual declaration correction + re-evaluate + regenerate v3
            corr_res = client.patch(
                f"/api/v1/inspections/{scan_id}/declarations/correct",
                headers=insp_headers,
                json={
                    "corrections": [
                        {
                            "field_key": "mrp",
                            "corrected_value": "Rs. 149.00 (Incl. of all taxes)",
                            "correction_reason": "Printed faintly on embossed lower fold verified under oblique light",
                        }
                    ]
                },
            )
            assert corr_res.status_code == 200, corr_res.text

            gen_v3 = client.post(
                f"/api/v1/reports/{scan_id}/generate",
                headers=insp_headers,
                json={"reason": "Regenerated after manual MRP declaration correction"},
            )
            assert gen_v3.status_code == 200, gen_v3.text
            r3 = gen_v3.json()
            assert r3["version"] == 3

            # Verify report history keeps v1, v2, v3 and v1 PDF remains downloadable
            hist_res = client.get(f"/api/v1/reports/{scan_id}", headers=viewer_headers)
            assert hist_res.status_code == 200
            versions = [r["version"] for r in hist_res.json()["reports"]]
            assert set(versions) == {1, 2, 3}

            v1_pdf = client.get(
                f"/api/v1/reports/{scan_id}/{r1['report_id']}/download?format=pdf",
                headers=viewer_headers,
            )
            assert v1_pdf.status_code == 200
            assert v1_pdf.content.startswith(b"%PDF")

            # Verify product repository synced the generated report entries
            if created_product_id:
                prod_res = client.get(f"/api/v1/products/{created_product_id}", headers=viewer_headers)
                assert prod_res.status_code == 200
                rep_types = [r["report_type"] for r in prod_res.json()["reports"]]
                assert len(rep_types) == 3
                assert any("PDF+DOCX v1" in rt for rt in rep_types)
                assert any("PDF+DOCX v2" in rt for rt in rep_types)
                assert any("PDF+DOCX v3" in rt for rt in rep_types)
        finally:
            for sid in created_scans:
                client.delete(f"/api/v1/inspections/{sid}", headers=admin_headers)
            if created_product_id:
                MongoClient(settings.MONGODB_URI)[settings.MONGODB_DB]["products"].delete_one(
                    {"product_id": created_product_id}
                )


def test_determine_preliminary_status_ignores_resolved_conflict():
    from app.schemas.report import ReportPreliminaryStatus
    from app.services.report_service import determine_preliminary_status

    base_scan = {
        "ocr_results": {"per_image_ocr": []},
        "extracted_declarations": {
            "mrp": {"has_conflict": True, "status": "CONFLICT_DETECTED"},
        },
        "corrected_declarations": {},
        "evidence_findings": [
            {"visual_indicator": "PASS"},
            {"visual_indicator": "REVIEW_REQUIRED"},
        ],
    }
    assert determine_preliminary_status(base_scan) == ReportPreliminaryStatus.POTENTIAL_ISSUES_FOUND

    resolved_with_review = {
        **base_scan,
        "corrected_declarations": {
            "mrp": {"corrected_value": "Rs. 65.00 (Incl. of all taxes)"},
        },
    }
    assert determine_preliminary_status(resolved_with_review) == ReportPreliminaryStatus.MANUAL_REVIEW_REQUIRED

    resolved_all_pass = {
        **resolved_with_review,
        "evidence_findings": [{"visual_indicator": "PASS"}],
    }
    assert determine_preliminary_status(resolved_all_pass) == ReportPreliminaryStatus.PRELIMINARY_PASS
