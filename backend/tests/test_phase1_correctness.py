"""Phase 1 correctness, privacy, pagination, auto-open, replay, and CSV validation tests (R1-R6, Q1)."""

from __future__ import annotations

import io

from app.core.database import SessionLocal
from app.core.rate_limit import rate_limiter
from app.models.transaction import Transaction
from fastapi.testclient import TestClient


def test_r1_workspace_and_public_preview_isolation(
    client: TestClient,
    analyst_headers: dict[str, str],
) -> None:
    rate_limiter.reset()
    # Self-register a second independent user -> gets isolated workspace ws-<id>
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Isolated User",
            "email": "isolated.r1@risklens.io",
            "password": "StrongPassword!123",
        },
    )
    assert reg.status_code == 201, reg.text
    user2_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # User 1 creates a distinctive private transaction in default workspace
    secret_merchant = "PRIVATE_WORKSPACE_ALPHA_9981"
    r1 = client.post(
        "/api/v1/transactions/analyze",
        headers=analyst_headers,
        json={
            "type": "TRANSFER",
            "amount": 42000,
            "oldbalanceOrg": 50000,
            "merchant_name": secret_merchant,
            "location": "Delhi",
            "usual_location": "Delhi",
        },
    )
    assert r1.status_code == 201
    txn_id = r1.json()["id"]

    # User 2 in ws-<id> cannot see User 1's transaction via list or direct ID
    list2 = client.get(f"/api/v1/transactions?search={secret_merchant}", headers=user2_headers)
    assert list2.status_code == 200
    assert list2.json()["total"] == 0
    assert client.get(f"/api/v1/transactions/{txn_id}", headers=user2_headers).status_code == 404

    # Public preview and demo sessions cannot see private records either
    preview = client.get("/api/v1/preview/bundle")
    assert preview.status_code == 200
    assert all(t["merchant_name"] != secret_merchant for t in preview.json()["transactions"])

    demo = client.post("/api/v1/auth/demo").json()
    demo_headers = {"Authorization": f"Bearer {demo['access_token']}"}
    demo_search = client.get(f"/api/v1/transactions?search={secret_merchant}", headers=demo_headers)
    assert demo_search.status_code == 200
    assert demo_search.json()["total"] == 0


def test_r2_alerts_pagination_171_records(client: TestClient) -> None:
    rate_limiter.reset()
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Pagination Tester",
            "email": "pagination.r2@risklens.io",
            "password": "StrongPassword!123",
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["user"]["id"]
    ws_id = f"ws-{user_id}"
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    db = SessionLocal()
    try:
        for i in range(171):
            db.add(
                Transaction(
                    txn_ref=f"PAG-TXN-{i:04d}",
                    source="manual",
                    is_simulated=True,
                    workspace_id=ws_id,
                    visibility="private",
                    step=10,
                    tx_type="TRANSFER",
                    amount=50000.0 + i,
                    name_orig=f"C100{i:05d}",
                    name_dest=f"C200{i:05d}",
                    ml_model_key="xgboost",
                    ml_probability=0.9,
                    ml_score=90.0,
                    rule_score=80.0,
                    combined_score=86.5,
                    risk_level="high",
                    is_flagged=True,
                    triggered_rules=[],
                    shap_explanation=[],
                )
            )
        db.commit()
    finally:
        db.close()

    seen_refs: list[str] = []
    for p in range(1, 5):
        res = client.get(f"/api/v1/alerts?page={p}&page_size=50", headers=headers)
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == 171
        assert body["total_pages"] == 4
        expected_len = 21 if p == 4 else 50
        assert len(body["items"]) == expected_len
        seen_refs.extend(item["transaction"]["txn_ref"] for item in body["items"])

    assert len(seen_refs) == 171
    assert len(set(seen_refs)) == 171


def test_r3_auto_open_disabled_decouples_alerts_and_manual_open_is_idempotent(
    client: TestClient,
    admin_headers: dict[str, str],
    analyst_headers: dict[str, str],
) -> None:
    # Disable auto-open cases
    off = client.put("/api/v1/settings/risk", headers=admin_headers, json={"auto_create_case_for_high": False})
    assert off.status_code == 200

    try:
        resp = client.post(
            "/api/v1/transactions/analyze",
            headers=analyst_headers,
            json={
                "type": "CASH_OUT",
                "amount": 95000,
                "usual_amount": 2500,
                "oldbalanceOrg": 95000,
                "newbalanceOrig": 0,
                "location": "London",
                "usual_location": "Delhi",
                "device_type": "unknown",
                "hour_of_day": 2,
                "txns_last_10m": 8,
                "merchant_familiarity": "unfamiliar",
            },
        )
        assert resp.status_code == 201
        txn = resp.json()
        assert txn["is_flagged"] is True
        assert txn["fraud_case"] is None

        # Must still appear in Alerts queue
        alerts = client.get(f"/api/v1/alerts?search={txn['txn_ref']}", headers=analyst_headers)
        assert alerts.status_code == 200
        assert alerts.json()["total"] == 1
        assert alerts.json()["items"][0]["id"] == 0

        # Manual open-case is idempotent
        open1 = client.post(f"/api/v1/alerts/{txn['id']}/open-case", headers=analyst_headers)
        assert open1.status_code == 201
        open2 = client.post(f"/api/v1/alerts/{txn['id']}/open-case", headers=analyst_headers)
        assert open2.status_code == 201
        assert open1.json()["id"] == open2.json()["id"]
    finally:
        client.put("/api/v1/settings/risk", headers=admin_headers, json={"auto_create_case_for_high": True})


def test_r4_dashboard_and_reports_full_population_over_500(client: TestClient) -> None:
    rate_limiter.reset()
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Population Tester",
            "email": "pop.r4@risklens.io",
            "password": "StrongPassword!123",
        },
    )
    assert reg.status_code == 201
    ws_id = f"ws-{reg.json()['user']['id']}"
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    db = SessionLocal()
    try:
        db.add_all(
            [
                Transaction(
                    txn_ref=f"POP-{i:04d}",
                    source="batch_csv",
                    is_simulated=False,
                    workspace_id=ws_id,
                    visibility="private",
                    step=14,
                    tx_type="PAYMENT",
                    amount=100.0,
                    name_orig=f"C300{i:05d}",
                    name_dest=f"M400{i:05d}",
                    ml_model_key="xgboost",
                    ml_probability=0.05,
                    ml_score=5.0,
                    rule_score=5.0,
                    combined_score=5.0,
                    risk_level="low",
                    is_flagged=False,
                    triggered_rules=[],
                    shap_explanation=[],
                )
                for i in range(620)
            ]
        )
        db.commit()
    finally:
        db.close()

    ov = client.get("/api/v1/dashboard/overview", headers=headers).json()
    rep = client.get("/api/v1/reports/summary", headers=headers).json()
    assert ov["kpis"]["total_transactions"] == 620
    assert ov["population"]["chart_population"] == 620
    assert ov["volume_by_type"][0]["count"] == 620
    assert rep["total_transactions"] == 620


def test_r6_historical_impact_replay_and_coverage(
    client: TestClient,
    analyst_headers: dict[str, str],
) -> None:
    ov = client.get("/api/v1/dashboard/overview", headers=analyst_headers).json()
    thr = ov["thresholds"]
    impact = client.post(
        "/api/v1/settings/simulate-impact",
        headers=analyst_headers,
        json={
            "medium_risk_threshold": thr["medium"],
            "high_risk_threshold": thr["high"],
            "ml_weight": thr["ml_weight"],
            "auto_flag_on_ml_threshold": True,
        },
    )
    assert impact.status_code == 200
    body = impact.json()
    assert body["delta_flagged"] == 0
    assert body["coverage_pct"] > 0


def test_q1_batch_validate_preview_and_escaped_errors(
    client: TestClient,
    analyst_headers: dict[str, str],
) -> None:
    csv_text = (
        "step,type,amount,txn_ref,newbalanceOrig,newbalanceDest,isFraud\n"
        "14,PAYMENT,1800,REF-1,40000,0,0\n"
        "14,BAD_TYPE,-50,REF-1,,,2\n"
    )
    resp = client.post(
        "/api/v1/batch/validate",
        headers=analyst_headers,
        files={"file": ("validate_test.csv", io.BytesIO(csv_text.encode("utf-8")), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_rows"] == 2
    assert body["valid_rows"] == 1
    assert body["error_rows"] == 1
    assert body["post_payment_eligible_rows"] == 1
    assert "REF-1" in body["duplicate_refs"]
    assert len(body["field_errors"]) >= 3
    assert "row,field,error" in body["error_report_csv"]
