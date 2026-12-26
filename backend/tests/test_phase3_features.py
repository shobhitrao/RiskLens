"""Phase 3 feature tests covering F01-F11 intelligence, shadow evaluation, and sandbox API/webhooks."""

from __future__ import annotations

import time

from app.api.routes.sandbox import sign_webhook_payload, verify_webhook_signature
from fastapi.testclient import TestClient


def test_f01_network_fraud_ring_and_benign_merchant(client: TestClient, admin_headers: dict[str, str]) -> None:
    ring_resp = client.get("/api/v1/intelligence/network/B204?max_hops=2", headers=admin_headers)
    assert ring_resp.status_code == 200, ring_resp.text
    ring = ring_resp.json()
    node_ids = {n["id"] for n in ring["nodes"]}
    assert {"A101", "A102", "A103", "B204", "C-MULE-OUT"}.issubset(node_ids)
    patterns = {p["pattern"] for p in ring["pattern_alerts"]}
    assert "rapid_fan_in_cash_out" in patterns or "shared_device_ring" in patterns

    shop_resp = client.get("/api/v1/intelligence/network/M-SHOP-901?max_hops=1", headers=admin_headers)
    assert shop_resp.status_code == 200, shop_resp.text
    shop = shop_resp.json()
    shop_patterns = {p["pattern"] for p in shop["pattern_alerts"]}
    assert "rapid_fan_in_cash_out" not in shop_patterns


def test_f02_f06_f07_transaction_context_and_f03_f09_case_workflows(
    client: TestClient,
    admin_headers: dict[str, str],
    analyst_headers: dict[str, str],
) -> None:
    cases_resp = client.get("/api/v1/cases?page=1&page_size=5", headers=admin_headers)
    assert cases_resp.status_code == 200, cases_resp.text
    cases = cases_resp.json()["items"]
    assert len(cases) >= 1
    case_item = cases[0]
    case_id = case_item["id"]
    txn_id = case_item["transaction"]["id"]

    ctx_resp = client.get(f"/api/v1/intelligence/transaction/{txn_id}/context", headers=admin_headers)
    assert ctx_resp.status_code == 200, ctx_resp.text
    ctx = ctx_resp.json()
    assert "behavior" in ctx and "geo" in ctx and "device" in ctx
    assert "history_size" in ctx["behavior"]
    assert "implausible_travel" in ctx["geo"]

    asst_resp = client.post(
        f"/api/v1/intelligence/cases/{case_id}/assistant",
        headers=admin_headers,
        json={"question": "Why was this transaction flagged?"},
    )
    assert asst_resp.status_code == 200, asst_resp.text
    asst = asst_resp.json()
    assert asst["summary"]
    assert len(asst["suggested_steps"]) >= 1
    assert len(asst["main_risk_drivers"]) >= 1
    assert asst["question_answer"]

    fb_resp = client.post(
        f"/api/v1/intelligence/cases/{case_id}/feedback",
        headers=analyst_headers,
        json={"decision": "confirmed_fraud", "confidence": "high", "reason": "Verified mule ring"},
    )
    assert fb_resp.status_code == 201, fb_resp.text
    assert fb_resp.json()["decision"] == "confirmed_fraud"

    exp_resp = client.get("/api/v1/intelligence/feedback/export", headers=admin_headers)
    assert exp_resp.status_code == 200, exp_resp.text
    assert exp_resp.json()["count"] >= 1
    assert "selection_bias_disclosure" in exp_resp.json()

    # Analyst cannot trigger retrain, admin can
    analyst_retrain = client.post("/api/v1/intelligence/retrain", headers=analyst_headers)
    assert analyst_retrain.status_code == 403

    admin_retrain = client.post("/api/v1/intelligence/retrain", headers=admin_headers)
    assert admin_retrain.status_code == 200, admin_retrain.text
    assert admin_retrain.json()["active_model_unchanged"] is True


def test_f04_missed_fraud_and_f05_drift_and_f08_financial_impact(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    mf_resp = client.get("/api/v1/intelligence/missed-fraud", headers=admin_headers)
    assert mf_resp.status_code == 200, mf_resp.text
    mf = mf_resp.json()
    for key in ("hybrid_confusion", "ml_only_confusion", "rules_only_confusion"):
        assert set(mf[key].keys()) == {"tp", "fp", "fn", "tn"}

    drift_resp = client.get("/api/v1/intelligence/drift?min_samples=5", headers=admin_headers)
    assert drift_resp.status_code == 200, drift_resp.text
    drift = drift_resp.json()
    assert drift["status"] == "ok"
    assert drift["psi_score"] is not None

    settings_resp = client.get("/api/v1/settings/risk", headers=admin_headers)
    assert settings_resp.status_code == 200
    s = settings_resp.json()
    fin_zero = client.post(
        "/api/v1/intelligence/financial-impact",
        headers=admin_headers,
        json={
            "medium_risk_threshold": s["medium_risk_threshold"],
            "high_risk_threshold": s["high_risk_threshold"],
            "ml_weight": s["ml_weight"],
            "ml_threshold_override": s["ml_threshold_override"],
            "auto_flag_on_ml_threshold": s["auto_flag_on_ml_threshold"],
            "cost_per_review": 150.0,
            "false_alert_friction": 75.0,
            "loss_fraction": 0.85,
        },
    )
    assert fin_zero.status_code == 200, fin_zero.text
    assert fin_zero.json()["cost_difference"] == 0.0
    assert fin_zero.json()["estimated_savings"] == 0.0


def test_f10_shadow_evaluation_does_not_create_alerts_or_cases(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    before_cases = client.get("/api/v1/cases?page=1&page_size=1", headers=admin_headers).json()["total"]
    before_alerts = client.get("/api/v1/alerts?page=1&page_size=1", headers=admin_headers).json()["total"]

    sh_resp = client.post(
        "/api/v1/intelligence/shadow/evaluate",
        headers=admin_headers,
        json={"candidate_model_key": "random_forest", "limit": 15},
    )
    assert sh_resp.status_code == 200, sh_resp.text
    sh = sh_resp.json()
    assert sh["cases_created"] == 0
    assert sh["alerts_created"] == 0
    assert sh["evaluated"] >= 1

    after_cases = client.get("/api/v1/cases?page=1&page_size=1", headers=admin_headers).json()["total"]
    after_alerts = client.get("/api/v1/alerts?page=1&page_size=1", headers=admin_headers).json()["total"]
    assert after_cases == before_cases
    assert after_alerts == before_alerts

    sum_resp = client.get("/api/v1/intelligence/shadow/summary", headers=admin_headers)
    assert sum_resp.status_code == 200
    assert sum_resp.json()["evaluated"] >= 1


def test_f11_sandbox_api_key_idempotency_and_webhook_hmac(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    key_resp = client.post(
        "/api/v1/sandbox/api-keys",
        headers=admin_headers,
        json={"name": "Pytest Runner"},
    )
    assert key_resp.status_code == 201, key_resp.text
    raw_key = key_resp.json()["api_key"]
    assert raw_key.startswith("rl_sbx_")

    wh_resp = client.post(
        "/api/v1/sandbox/webhooks",
        headers=admin_headers,
        json={"name": "Test Sink", "url": "https://example.com/hook", "events": ["fraud_alert"]},
    )
    assert wh_resp.status_code == 201, wh_resp.text
    secret = wh_resp.json()["signing_secret"]

    # Verify HMAC signing + replay protection helper
    ts = str(int(time.time()))
    body = b'{"event_type":"fraud_alert"}'
    sig = sign_webhook_payload(secret, ts, body)
    assert verify_webhook_signature(secret, ts, body, sig) is True
    assert verify_webhook_signature(secret, ts, b'{"tampered":1}', sig) is False
    assert verify_webhook_signature(secret, str(int(time.time()) - 900), body, sig) is False

    # Missing key -> 401
    unauth = client.post(
        "/api/v1/sandbox/events",
        json={
            "type": "TRANSFER",
            "amount": 95000.0,
            "nameOrig": "C-SBX-1",
            "oldbalanceOrg": 95000.0,
            "newbalanceOrig": 0.0,
            "nameDest": "C-SBX-2",
            "oldbalanceDest": 0.0,
            "newbalanceDest": 0.0,
            "step": 25,
        },
    )
    assert unauth.status_code == 401

    idem = "sbx-idem-001"
    ev_payload = {
        "type": "TRANSFER",
        "amount": 95000.0,
        "nameOrig": "C-SBX-1",
        "oldbalanceOrg": 95000.0,
        "newbalanceOrig": 0.0,
        "nameDest": "C-SBX-2",
        "oldbalanceDest": 0.0,
        "newbalanceDest": 0.0,
        "step": 25,
    }
    first = client.post(
        "/api/v1/sandbox/events",
        headers={"X-RiskLens-Key": raw_key, "Idempotency-Key": idem},
        json=ev_payload,
    )
    assert first.status_code == 201, first.text
    txn_ref = first.json()["txn_ref"]

    # Same key + same payload -> idempotent replay
    replay = client.post(
        "/api/v1/sandbox/events",
        headers={"X-RiskLens-Key": raw_key, "Idempotency-Key": idem},
        json=ev_payload,
    )
    assert replay.status_code == 201
    assert replay.json()["txn_ref"] == txn_ref

    # Same key + different amount -> 409 conflict
    conflict = client.post(
        "/api/v1/sandbox/events",
        headers={"X-RiskLens-Key": raw_key, "Idempotency-Key": idem},
        json={**ev_payload, "amount": 12000.0},
    )
    assert conflict.status_code == 409

    deliveries = client.get("/api/v1/sandbox/webhooks/deliveries", headers=admin_headers)
    assert deliveries.status_code == 200
    assert len(deliveries.json()) >= 1
