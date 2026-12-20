"""Security regression tests for headers, rate limiting, CSV injection, token reuse, and config validation."""

from __future__ import annotations

import io

import pytest
from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.core.security import sanitize_csv_cell
from fastapi.testclient import TestClient
from pydantic import ValidationError


def test_security_headers_present(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "geolocation=()" in (resp.headers.get("permissions-policy") or "")
    assert resp.headers.get("cache-control") == "no-store"


def test_csv_formula_injection_sanitized(client: TestClient, analyst_headers: dict[str, str]) -> None:
    assert sanitize_csv_cell("=CMD('calc')") == "'=CMD('calc')"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("-1+1") == "'-1+1"
    assert sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert sanitize_csv_cell("normal_text") == "normal_text"
    assert sanitize_csv_cell(123.45) == 123.45

    csv_text = (
        "step,type,amount,nameOrig,oldbalanceOrg,newbalanceOrig,nameDest,oldbalanceDest,newbalanceDest\n"
        "14,PAYMENT,1800,=HYPERLINK(\"http://evil.example\"),45000,43200,+CMD|calc,0,0\n"
    )
    upload = client.post(
        "/api/v1/batch/upload",
        headers=analyst_headers,
        files={"file": ("../../evil.csv", io.BytesIO(csv_text.encode("utf-8")), "text/csv")},
    )
    assert upload.status_code == 201, upload.text
    job = upload.json()
    assert job["filename"] == "evil.csv"

    export = client.get(f"/api/v1/batch/jobs/{job['id']}/export", headers=analyst_headers)
    assert export.status_code == 200
    assert "'=HYPERLINK" in export.text
    assert "'+CMD|calc" in export.text


def test_login_rate_limiting_blocks_bruteforce(client: TestClient) -> None:
    rate_limiter.reset()
    try:
        for _ in range(15):
            r = client.post(
                "/api/v1/auth/login",
                json={"email": "bruteforce@risklens.io", "password": "wrong-password"},
            )
            assert r.status_code == 401
        blocked = client.post(
            "/api/v1/auth/login",
            json={"email": "bruteforce@risklens.io", "password": "wrong-password"},
        )
        assert blocked.status_code == 429
        assert "retry-after" in blocked.headers
    finally:
        rate_limiter.reset()


def test_refresh_token_reuse_revokes_active_sessions(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    rate_limiter.reset()
    client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "reuse.test@risklens.io",
            "full_name": "Reuse Tester",
            "password": "StrongPassword!123",
            "role": "analyst",
        },
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "reuse.test@risklens.io", "password": "StrongPassword!123"},
    )
    assert login.status_code == 200
    refresh1 = login.json()["refresh_token"]

    rot = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert rot.status_code == 200
    refresh2 = rot.json()["refresh_token"]

    # Replaying refresh1 must fail AND revoke refresh2
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert replay.status_code == 401

    after_replay = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh2})
    assert after_replay.status_code == 401


def test_production_config_rejects_weak_secrets() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            jwt_secret_key="risklens-local-dev-secret-change-in-production-32bytes",
            seed_demo_data=False,
        )

    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            jwt_secret_key="a-very-strong-random-production-secret-key-over-32-chars",
            seed_demo_data=True,
            seed_admin_password="ChangeMeAdmin!123",
        )

    valid_prod = Settings(
        app_env="production",
        jwt_secret_key="a-very-strong-random-production-secret-key-over-32-chars",
        seed_demo_data=False,
    )
    assert valid_prod.app_env == "production"


def test_overlong_password_rejected_cleanly(client: TestClient) -> None:
    rate_limiter.reset()
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@risklens.io", "password": "A" * 100},
    )
    assert resp.status_code == 422
