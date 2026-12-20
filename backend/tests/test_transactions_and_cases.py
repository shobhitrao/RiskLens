"""Integration tests for manual transaction scoring, SHAP explanations, alerts, and cases."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_manual_analyze_normal_and_suspicious_transactions(
    client: TestClient,
    analyst_headers: dict[str, str],
) -> None:
    normal_resp = client.post(
        "/api/v1/transactions/analyze",
        headers=analyst_headers,
        json={
            "type": "PAYMENT",
            "amount": 2500,
            "usual_amount": 3000,
            "oldbalanceOrg": 55000,
            "oldbalanceDest": 0,
            "nameDest": "M112233445",
            "hour_of_day": 14,
            "location": "Delhi",
            "usual_location": "Delhi",
            "device_type": "recognized",
            "txns_last_10m": 1,
            "merchant_familiarity": "regular",
        },
    )
    assert normal_resp.status_code == 201, normal_resp.text
    normal = normal_resp.json()
    assert normal["is_simulated"] is True
    assert normal["source"] == "manual"
    assert normal["risk_level"] == "low"
    assert normal["combined_score"] < 35
    assert isinstance(normal["shap_explanation"], list)

    susp_resp = client.post(
        "/api/v1/transactions/analyze",
        headers=analyst_headers,
        json={
            "type": "CASH_OUT",
            "amount": 95000,
            "usual_amount": 3000,
            "oldbalanceOrg": 95000,
            "newbalanceOrig": 0,
            "oldbalanceDest": 0,
            "newbalanceDest": 0,
            "nameDest": "C998877665",
            "hour_of_day": 2,
            "location": "London",
            "usual_location": "Delhi",
            "device_type": "unknown",
            "txns_last_10m": 9,
            "merchant_familiarity": "unfamiliar",
        },
    )
    assert susp_resp.status_code == 201, susp_resp.text
    susp = susp_resp.json()
    assert susp["is_flagged"] is True
    assert susp["risk_level"] == "high"
    assert susp["combined_score"] >= 70
    assert susp["fraud_case"] is not None
    assert len(susp["shap_explanation"]) > 0
    assert len(susp["triggered_rules"]) >= 5

    # Investigation workflow: update status + add note + verify persistence
    case_id = susp["fraud_case"]["id"]
    upd = client.patch(
        f"/api/v1/cases/{case_id}",
        headers=analyst_headers,
        json={"status": "confirmed_fraud", "resolution_summary": "Verified account takeover attempt."},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "confirmed_fraud"
    assert upd.json()["resolved_at"] is not None

    note = client.post(
        f"/api/v1/cases/{case_id}/notes",
        headers=analyst_headers,
        json={"body": "Customer confirmed they did not authorize this cash-out."},
    )
    assert note.status_code == 201
    assert "authorize" in note.json()["body"]

    fetched = client.get(f"/api/v1/cases/{case_id}", headers=analyst_headers)
    assert fetched.status_code == 200
    assert len(fetched.json()["notes"]) == 1


def test_dashboard_overview_and_pagination(client: TestClient, analyst_headers: dict[str, str]) -> None:
    ov = client.get("/api/v1/dashboard/overview", headers=analyst_headers)
    assert ov.status_code == 200
    data = ov.json()
    assert data["kpis"]["total_transactions"] >= 12
    assert data["active_model"] is not None

    txns = client.get("/api/v1/transactions?page=1&page_size=5&risk_level=high", headers=analyst_headers)
    assert txns.status_code == 200
    page = txns.json()
    assert page["page"] == 1
    assert all(item["risk_level"] == "high" for item in page["items"])


def test_watchlist_scoring_and_rbac(
    client: TestClient,
    analyst_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    add_resp = client.post(
        "/api/v1/watchlist",
        headers=analyst_headers,
        json={
            "entity_type": "account",
            "value": "C777888999",
            "list_type": "block",
            "reason": "Known mule destination",
        },
    )
    assert add_resp.status_code == 201, add_resp.text
    entry_id = add_resp.json()["id"]

    # Normal low-amount payment to blocklisted account must still flag
    txn_resp = client.post(
        "/api/v1/transactions/analyze",
        headers=analyst_headers,
        json={
            "type": "PAYMENT",
            "amount": 1500,
            "usual_amount": 2000,
            "oldbalanceOrg": 50000,
            "oldbalanceDest": 0,
            "nameOrig": "C123000456",
            "nameDest": "C777888999",
            "hour_of_day": 14,
            "location": "Delhi",
            "usual_location": "Delhi",
            "device_type": "recognized",
            "txns_last_10m": 1,
            "merchant_familiarity": "regular",
        },
    )
    assert txn_resp.status_code == 201, txn_resp.text
    txn = txn_resp.json()
    assert txn["is_flagged"] is True
    assert any(r["code"] == "watchlist_block_account" for r in txn["triggered_rules"])

    # Analyst cannot delete watchlist entry; Admin can
    assert client.delete(f"/api/v1/watchlist/{entry_id}", headers=analyst_headers).status_code == 403
    assert client.delete(f"/api/v1/watchlist/{entry_id}", headers=admin_headers).status_code == 204


def test_entity_profile_and_bulk_case_update_and_telemetry(
    client: TestClient,
    analyst_headers: dict[str, str],
) -> None:
    profile = client.get(
        "/api/v1/transactions/entity-profile?origin=C123000456&destination=C777888999",
        headers=analyst_headers,
    )
    assert profile.status_code == 200
    body = profile.json()
    assert body["origin"]["count"] >= 1
    assert body["destination"]["count"] >= 1

    alerts = client.get("/api/v1/alerts?page=1&page_size=5", headers=analyst_headers)
    assert alerts.status_code == 200
    case_ids = [item["id"] for item in alerts.json()["items"][:2]]
    assert len(case_ids) >= 1

    bulk = client.post(
        "/api/v1/cases/bulk-update",
        headers=analyst_headers,
        json={"case_ids": case_ids, "status": "false_alarm", "resolution_summary": "Bulk test triage"},
    )
    assert bulk.status_code == 200
    assert bulk.json()["updated_count"] == len(case_ids)

    tel = client.get("/api/v1/models/telemetry", headers=analyst_headers)
    assert tel.status_code == 200
    t_json = tel.json()
    assert len(t_json["score_histogram"]) == 10
    assert t_json["adjudicated_total"] >= len(case_ids)


def test_threshold_impact_simulator_is_read_only(
    client: TestClient,
    analyst_headers: dict[str, str],
) -> None:
    before = client.get("/api/v1/settings/risk", headers=analyst_headers).json()
    sim = client.post(
        "/api/v1/settings/simulate-impact",
        headers=analyst_headers,
        json={
            "medium_risk_threshold": 20,
            "high_risk_threshold": 55,
            "ml_weight": 0.8,
            "ml_threshold_override": None,
            "auto_flag_on_ml_threshold": True,
        },
    )
    assert sim.status_code == 200, sim.text
    res = sim.json()
    assert res["total_evaluated"] > 0
    assert "projected_flagged" in res
    after = client.get("/api/v1/settings/risk", headers=analyst_headers).json()
    assert after["high_risk_threshold"] == before["high_risk_threshold"]
