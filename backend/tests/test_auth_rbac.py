"""Integration tests for JWT login, refresh rotation, logout revocation, and Admin/Analyst RBAC."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database_connected"] is True
    assert body["active_model"] in ("xgboost", "random_forest", "logistic_regression")


def test_protected_endpoint_requires_auth(client: TestClient) -> None:
    assert client.get("/api/v1/dashboard/overview").status_code == 401
    assert client.get("/api/v1/transactions").status_code == 401
    assert client.get("/api/v1/users").status_code == 401


def test_invalid_login_rejected(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@risklens.io", "password": "wrong-password"},
    )
    assert resp.status_code == 401


def test_refresh_rotation_and_logout_revocation(client: TestClient) -> None:
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@risklens.io", "password": "ChangeMeAnalyst!123"},
    )
    assert login.status_code == 200
    pair1 = login.json()

    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": pair1["refresh_token"]})
    assert refreshed.status_code == 200
    pair2 = refreshed.json()
    assert pair2["access_token"] != pair1["access_token"]

    # Old rotated refresh token must be rejected
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": pair1["refresh_token"]})
    assert reuse.status_code == 401

    logout = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": pair2["refresh_token"]},
        headers={"Authorization": f"Bearer {pair2['access_token']}"},
    )
    assert logout.status_code == 200

    # Revoked refresh token cannot mint new tokens
    after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": pair2["refresh_token"]})
    assert after_logout.status_code == 401


def test_rbac_blocks_analyst_from_admin_endpoints(
    client: TestClient,
    analyst_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    assert client.get("/api/v1/users", headers=analyst_headers).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=analyst_headers).status_code == 403
    assert client.put("/api/v1/settings/risk", json={"ml_weight": 0.5}, headers=analyst_headers).status_code == 403
    assert client.post("/api/v1/models/random_forest/activate", headers=analyst_headers).status_code == 403
    assert client.get("/api/v1/reports/export/audit.csv", headers=analyst_headers).status_code == 403

    assert client.get("/api/v1/users", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/audit-logs", headers=admin_headers).status_code == 200


def test_admin_password_reset_revokes_active_refresh_tokens(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    create = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "temp.revoke@risklens.io",
            "full_name": "Temp Analyst",
            "password": "TempPassword!123",
            "role": "analyst",
        },
    )
    assert create.status_code == 201, create.text
    user_id = create.json()["id"]

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "temp.revoke@risklens.io", "password": "TempPassword!123"},
    )
    assert login.status_code == 200
    refresh_token = login.json()["refresh_token"]

    reset = client.patch(
        f"/api/v1/users/{user_id}",
        headers=admin_headers,
        json={"password": "NewPassword!456"},
    )
    assert reset.status_code == 200

    refresh_after_reset = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert refresh_after_reset.status_code == 401
