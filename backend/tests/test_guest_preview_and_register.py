"""Tests for public /preview/bundle and self-service analyst /auth/register endpoints."""

from __future__ import annotations

from app.core.rate_limit import rate_limiter
from fastapi.testclient import TestClient


def test_preview_bundle_is_public_and_excludes_real_user_pii(client: TestClient) -> None:
    rate_limiter.reset()
    resp = client.get("/api/v1/preview/bundle")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "overview" in body
    assert "transactions" in body
    assert "cases" in body
    assert "explainability" in body
    assert "models" in body
    assert "reports" in body
    assert body["overview"]["kpis"]["total_transactions"] >= 1
    assert all(t["is_simulated"] is True for t in body["transactions"])

    # Protected endpoints must remain 401 for unauthenticated guests
    assert client.get("/api/v1/users").status_code == 401
    assert client.get("/api/v1/audit-logs").status_code == 401
    assert client.post("/api/v1/transactions/analyze", json={"type": "PAYMENT", "amount": 500}).status_code == 401


def test_register_creates_analyst_account_never_admin(client: TestClient) -> None:
    rate_limiter.reset()
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Recruiter Visitor",
            "email": "visitor.signup@risklens.io",
            "password": "StrongPassword!123",
        },
    )
    assert resp.status_code == 201, resp.text
    pair = resp.json()
    assert pair["user"]["role"] == "analyst"
    assert pair["user"]["email"] == "visitor.signup@risklens.io"

    # Analyst cannot access admin endpoints
    headers = {"Authorization": f"Bearer {pair['access_token']}"}
    assert client.get("/api/v1/users", headers=headers).status_code == 403
    assert client.get("/api/v1/transactions", headers=headers).status_code == 200

    # Duplicate email returns 409
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Duplicate",
            "email": "visitor.signup@risklens.io",
            "password": "StrongPassword!123",
        },
    )
    assert dup.status_code == 409
