"""CLI for local browser regression. Uses real FastAPI decoding and no MongoDB writes."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_database
from app.main import app
from app.schemas.auth import UserRole

if __name__ == "__main__":
    path = Path(sys.argv[1])
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role=UserRole.INSPECTOR,email="qa@example.com")
    app.dependency_overrides[get_database] = lambda: SimpleNamespace(quality_attempts=AsyncMock())
    client = TestClient(app)
    result = client.post("/api/v1/inspections/quality",data={"side":sys.argv[2]},files={"file":(path.name,path.read_bytes())})
    result.raise_for_status()
    print(json.dumps(result.json()))
