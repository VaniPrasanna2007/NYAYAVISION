"""Read the real three-product API test scans through the built Evidence Viewer."""
import json
import socket
import subprocess
import threading
import time
from pathlib import Path

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pymongo import MongoClient

from app.core.config import settings
from app.knowledge_base.seeder import DEFAULT_USERS
from app.main import app


def main():
    if not settings.MONGODB_DB.startswith("r1_validation_"):
        raise RuntimeError("Only run against the isolated demo test database")
    root = Path(__file__).resolve().parents[2]
    frontend = root / "frontend"
    products = json.loads((root/"backend/eval/r1_dataset_manifest.json").read_bytes())["products"]
    cases = []
    with MongoClient(settings.MONGODB_URI) as client:
        scans = client[settings.MONGODB_DB].inspections
        for i in (0, 1, 3):
            product = products[i]
            hashes = [im["sha256"] for im in product["images"]]
            doc = scans.find_one({"images.sha256":{"$all":hashes},"is_test_record":True})
            assert doc and doc.get("extracted_declarations")
            cases.append([doc["scan_id"], product["product_id"], product["product_context"]["product_name"]])
    app.mount("/assets", StaticFiles(directory=frontend/"dist/assets"))

    @app.get("/inspections/{scan_id}/evidence")
    def spa(scan_id: str):
        return FileResponse(frontend/"dist/index.html")

    user = next(u for u in DEFAULT_USERS if u[3] == "inspector")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(150):
                if server.started:
                    break
                time.sleep(.1)
            assert server.started
            subprocess.run(["node","evidence.browser.mjs"], cwd=frontend, check=True, text=True,
                           input=json.dumps([port,cases,user[0],user[2]]), timeout=150)
        finally:
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    main()
