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
