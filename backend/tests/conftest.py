"""Shared Pytest fixtures using an isolated temporary SQLite database per session."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TMP_DIR = tempfile.TemporaryDirectory()
_TEST_DB_PATH = Path(_TMP_DIR.name) / "risklens_test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH.as_posix()}"
os.environ["SEED_DEMO_DATA"] = "true"
os.environ["ML_ARTIFACTS_DIR"] = str(REPO_ROOT / "ml" / "artifacts")
os.environ["JWT_SECRET_KEY"] = "test-secret-key-at-least-32-characters-long"

import pytest
from app.core.config import get_settings
from app.core.database import engine
from app.main import app
from fastapi.testclient import TestClient

get_settings.cache_clear()


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as tc:
        yield tc
    engine.dispose()


@pytest.fixture(scope="session")
def admin_tokens(client: TestClient) -> dict:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@risklens.io", "password": "ChangeMeAdmin!123"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture(scope="session")
def analyst_tokens(client: TestClient) -> dict:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@risklens.io", "password": "ChangeMeAnalyst!123"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture()
def admin_headers(admin_tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {admin_tokens['access_token']}"}


@pytest.fixture()
def analyst_headers(analyst_tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {analyst_tokens['access_token']}"}
