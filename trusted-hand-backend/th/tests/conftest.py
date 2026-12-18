import os, tempfile
_d = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite:///{_d}/test.db", UPLOAD_DIR=f"{_d}/up", DEMO_MODE="true", SEED_DEMO_DATA="true", SECRET_KEY="test-secret-key-that-is-long-enough-for-hs256")
import pytest
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
