"""Run only with an explicitly isolated Mongo database. Uses the three food sample packs."""
import hashlib
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services import ocr_service
from tests.test_e2e_workflow_and_samples import _upload_and_run_pipeline, _login


@pytest.mark.skipif(not settings.MONGODB_DB.startswith("r1_validation_"), reason="Needs isolated seeded demo DB")
def test_real_food_pipeline():
    root = Path(__file__).resolve().parents[2]
    products = json.loads((root/"backend/eval/r1_dataset_manifest.json").read_bytes())["products"]
    with TestClient(app) as client:
        from app.knowledge_base import seeder
        user = next(u for u in seeder.DEFAULT_USERS if u[3] == "inspector")
        headers = {"Authorization": "Bearer "+_login(client,user[0],user[2])}
        for p in (products[0],products[1],products[3]):
            context = p["product_context"]
            files = []
            for entry in p["images"]:
                f = root / entry["rel_path"]
                assert hashlib.sha256(f.read_bytes()).hexdigest() == entry["sha256"]
                files.append((f.name,f.read_bytes(),entry["side"],"image/jpeg"))
            started = time.perf_counter()
            hits = ocr_service.get_ocr_cache_metrics()["hits"]
            sid, scan, extraction, evidence = _upload_and_run_pipeline(
                client, headers, context["product_name"], context["category"], files)
            elapsed = round(time.perf_counter()-started, 2)
            assert len(extraction["per_image_ocr"]) == len(files)
            assert any(r["raw_full_text"] and r["lines"] for r in extraction["per_image_ocr"])
            assert any(d.get("primary_image_id") and d.get("primary_bbox") for d in extraction["extracted_declarations"].values())
            assert evidence["findings"] and evidence["scan_id"] == sid
            for im in scan["images"]:
                raw = client.get(f"/api/v1/inspections/{sid}/images/{im['image_id']}/raw",headers=headers)
                assert raw.status_code == 200 and hashlib.sha256(raw.content).hexdigest()==im["sha256"]
            print(p["product_id"],len(files),"sides",elapsed,"seconds",ocr_service.get_ocr_cache_metrics()["hits"]-hits,"cache hits")
