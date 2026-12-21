"""Tests for one-click guest demo authentication, RBAC isolation, and ephemeral scoring."""

from __future__ import annotations

import io

from app.core.rate_limit import rate_limiter
from fastapi.testclient import TestClient


def test_demo_login_and_refresh_flow(client: TestClient) -> None:
    rate_limiter.reset()
    resp = client.post("/api/v1/auth/demo")
    assert resp.status_code == 200, resp.text
    pair = resp.json()
    assert pair["user"]["role"] == "demo"
    assert pair["user"]["id"] == 0
    assert pair["user"]["email"] == "demo@risklens.local"

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {pair['access_token']}"})
    assert me.status_code == 200
    assert me.json()["role"] == "demo"

    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]})
    assert refreshed.status_code == 200
    assert refreshed.json()["user"]["role"] == "demo"


def test_demo_user_isolated_from_admin_and_real_user_data(client: TestClient) -> None:
    rate_limiter.reset()
    demo_pair = client.post("/api/v1/auth/demo").json()
    headers = {"Authorization": f"Bearer {demo_pair['access_token']}"}

    # Blocked from admin and real-user endpoints
    assert client.get("/api/v1/users", headers=headers).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=headers).status_code == 403
    assert client.get("/api/v1/reports/export/audit.csv", headers=headers).status_code == 403
    assert client.put("/api/v1/settings/risk", json={"ml_weight": 0.5}, headers=headers).status_code == 403
    assert client.post("/api/v1/models/random_forest/activate", headers=headers).status_code == 403
    assert client.post("/api/v1/stream/start", json={}, headers=headers).status_code == 403

    # Case assignees must never expose real admin/analyst emails to demo visitors
    assignees = client.get("/api/v1/cases/assignees", headers=headers)
    assert assignees.status_code == 200
    emails = [a["email"] for a in assignees.json()]
    assert emails == ["demo@risklens.local"]

    # Read-only exploration endpoints work
    assert client.get("/api/v1/dashboard/overview", headers=headers).status_code == 200
    assert client.get("/api/v1/transactions", headers=headers).status_code == 200
    assert client.get("/api/v1/models", headers=headers).status_code == 200
    assert client.get("/api/v1/reports/summary", headers=headers).status_code == 200


def test_demo_scoring_and_batch_are_ephemeral_and_capped(client: TestClient) -> None:
    rate_limiter.reset()
    demo_pair = client.post("/api/v1/auth/demo").json()
    headers = {"Authorization": f"Bearer {demo_pair['access_token']}"}

    before_total = client.get("/api/v1/dashboard/overview", headers=headers).json()["kpis"]["total_transactions"]
    before_jobs = len(client.get("/api/v1/batch/jobs", headers=headers).json())

    # Manual analyze runs real ML + SHAP without mutating shared DB
    analyze = client.post(
        "/api/v1/transactions/analyze",
        headers=headers,
        json={
            "type": "TRANSFER",
            "amount": 95000,
            "oldbalanceOrg": 95000,
            "newbalanceOrig": 0,
            "location": "London",
            "usual_location": "Delhi",
            "device_type": "unknown",
            "txns_last_10m": 7,
            "merchant_familiarity": "unfamiliar",
        },
    )
    assert analyze.status_code == 201, analyze.text
    body = analyze.json()
    assert body["id"] == 0
    assert body["txn_ref"].startswith("DEMO-TXN-")
    assert len(body["shap_explanation"]) > 0

    # Burst simulate works without mutating shared DB
    sim = client.post("/api/v1/stream/simulate", headers=headers, json={"count": 5, "fraud_rate": 0.4})
    assert sim.status_code == 200
    assert sim.json()["generated"] == 5

    # Small batch upload works ephemerally
    csv_text = "step,type,amount\n14,PAYMENT,1800\n2,TRANSFER,95000\n"
    batch_ok = client.post(
        "/api/v1/batch/upload",
        headers=headers,
        files={"file": ("demo.csv", io.BytesIO(csv_text.encode("utf-8")), "text/csv")},
    )
    assert batch_ok.status_code == 201
    assert batch_ok.json()["id"] == 0
    assert batch_ok.json()["total_rows"] == 2

    # Batch > 100 rows is rejected for demo role
    big_rows = "step,type,amount\n" + "".join("14,PAYMENT,1000\n" for _ in range(105))
    batch_big = client.post(
        "/api/v1/batch/upload",
        headers=headers,
        files={"file": ("big.csv", io.BytesIO(big_rows.encode("utf-8")), "text/csv")},
    )
    assert batch_big.status_code == 400

    after_total = client.get("/api/v1/dashboard/overview", headers=headers).json()["kpis"]["total_transactions"]
    after_jobs = len(client.get("/api/v1/batch/jobs", headers=headers).json())
    assert after_total == before_total
    assert after_jobs == before_jobs


def test_demo_websocket_connects(client: TestClient) -> None:
    rate_limiter.reset()
    demo_pair = client.post("/api/v1/auth/demo").json()
    with client.websocket_connect("/ws/live") as ws:
        ws.send_json({"type": "auth", "token": demo_pair["access_token"]})
        connected = ws.receive_json()
        assert connected["event"] == "connected"
        assert connected["payload"]["role"] == "demo"
