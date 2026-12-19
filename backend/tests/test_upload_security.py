"""File upload security, MIME magic-byte verification, path traversal & auth isolation tests."""
import io
import json
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def _make_valid_png(text: str = "Security Test Label", size=(800, 600)) -> bytes:
    img = Image.new("RGB", size, (245, 245, 245))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, size[0] - 20, size[1] - 20], outline=(15, 30, 54), width=8)
    draw.text((60, 100), text, fill=(15, 30, 54))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_file_upload_security_validations_and_path_isolation():
    created_scans: list[str] = []
    with TestClient(app) as client:
        insp_headers = {"Authorization": f"Bearer {_login(client, 'inspector@nyayavision.in', 'Inspector@2026!')}"}
        admin_headers = {"Authorization": f"Bearer {_login(client, 'admin@nyayavision.in', 'Admin@2026!')}"}

        meta_one = {
            "product_context": {"product_name": "SecCheck Pack", "category": "biscuits_bakery"},
            "assignments": [{"side": "front"}],
            "allow_duplicate_across_scans": True,
        }

        try:
            # 1. Reject unauthenticated upload
            r_unauth = client.post(
                "/api/v1/inspections/scan",
                data={"metadata_json": json.dumps(meta_one)},
                files=[("files", ("label.png", _make_valid_png(), "image/png"))],
            )
            assert r_unauth.status_code == 401

            # 2. Reject dangerous / non-image extensions (.exe, .svg, .html)
            for fname, ctype, content in [
                ("payload.exe", "application/octet-stream", b"MZ\x90\x00"),
                ("xss.svg", "image/svg+xml", b"<svg onload=alert(1)></svg>"),
                ("page.html", "text/html", b"<script>alert(1)</script>"),
            ]:
                r_ext = client.post(
                    "/api/v1/inspections/scan",
                    headers=insp_headers,
                    data={"metadata_json": json.dumps(meta_one)},
                    files=[("files", (fname, content, ctype))],
                )
                assert r_ext.status_code == 422, f"Expected 422 for {fname}, got {r_ext.status_code}"

            # 3. Reject empty file & spoofed MIME/magic bytes
            r_empty = client.post(
                "/api/v1/inspections/scan",
                headers=insp_headers,
                data={"metadata_json": json.dumps(meta_one)},
                files=[("files", ("empty.png", b"", "image/png"))],
            )
            assert r_empty.status_code == 422

            r_spoof = client.post(
                "/api/v1/inspections/scan",
                headers=insp_headers,
                data={"metadata_json": json.dumps(meta_one)},
                files=[("files", ("spoofed.png", b"<html><script>evil()</script></html>", "image/png"))],
            )
            assert r_spoof.status_code == 422

            # 4. Reject oversized file (> MAX_IMAGE_SIZE_BYTES)
            oversized = b"\x89PNG\r\n\x1a\n" + (b"\x00" * (settings.MAX_IMAGE_SIZE_BYTES + 128))
            r_big = client.post(
                "/api/v1/inspections/scan",
                headers=insp_headers,
                data={"metadata_json": json.dumps(meta_one)},
                files=[("files", ("huge.png", oversized, "image/png"))],
            )
            assert r_big.status_code == 422

            # 5. Path traversal filename is sanitized strictly inside scan storage
            valid_bytes = _make_valid_png("Path Traversal Safe Check")
            r_trav = client.post(
                "/api/v1/inspections/scan",
                headers=insp_headers,
                data={"metadata_json": json.dumps(meta_one)},
                files=[("files", ("..\\..\\..\\Windows\\Temp\\evil_label.png", valid_bytes, "image/png"))],
            )
            assert r_trav.status_code == 201, r_trav.text
            scan_data = r_trav.json()
            scan_id = scan_data["scan_id"]
            created_scans.append(scan_id)
            img = scan_data["images"][0]
            assert ".." not in img["raw_rel_path"]
            assert img["original_filename"] == "evil_label.png"
            resolved_raw = (settings.STORAGE_ROOT / img["raw_rel_path"]).resolve()
            assert resolved_raw.is_relative_to(settings.STORAGE_ROOT.resolve())

            # 6. Unauthenticated access to raw/preprocessed/reports MUST fail with 401
            img_id = img["image_id"]
            assert client.get(f"/api/v1/inspections/{scan_id}/images/{img_id}/raw").status_code == 401
            assert client.get(f"/api/v1/inspections/{scan_id}/images/{img_id}/preprocessed").status_code == 401

            # 7. Supporting photograph attachment endpoint enforces same validation
            bad_att = client.post(
                f"/api/v1/reports/{scan_id}/attachments",
                headers=insp_headers,
                data={"caption": "Malicious script test"},
                files={"file": ("shell.php.png", b"<?php system('id'); ?>", "image/png")},
            )
            assert bad_att.status_code == 422
        finally:
            for sid in created_scans:
                client.delete(f"/api/v1/inspections/{sid}", headers=admin_headers)
