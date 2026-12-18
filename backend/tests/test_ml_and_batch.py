"""Integration tests for ML model comparison, switching, batch CSV prediction, and exports."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient


def test_models_list_contains_three_real_models_and_switch_works(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    resp = client.get("/api/v1/models", headers=admin_headers)
    assert resp.status_code == 200
    models = resp.json()
    keys = {m["model_key"] for m in models}
    assert keys == {"logistic_regression", "random_forest", "xgboost"}
    for m in models:
        assert 0.0 <= m["pr_auc"] <= 1.0
        assert 0.0 <= m["roc_auc"] <= 1.0
        assert m["dataset_source"] in ("paysim_csv", "synthetic_paysim_schema")
        assert len(m["metadata_json"]["global_feature_importance"]) > 0

    switch = client.post("/api/v1/models/random_forest/activate", headers=admin_headers)
    assert switch.status_code == 200
    assert switch.json()["is_active"] is True

    # Restore XGBoost champion as active
    client.post("/api/v1/models/xgboost/activate", headers=admin_headers)


def test_batch_csv_upload_and_export(client: TestClient, analyst_headers: dict[str, str]) -> None:
    csv_text = (
        "step,type,amount,nameOrig,oldbalanceOrg,newbalanceOrig,nameDest,oldbalanceDest,newbalanceDest\n"
        "14,PAYMENT,1800,C100001,45000,43200,M200001,0,0\n"
        "2,TRANSFER,150000,C100002,150000,0,C200002,0,0\n"
    )
    upload = client.post(
        "/api/v1/batch/upload",
        headers=analyst_headers,
        files={"file": ("sample.csv", io.BytesIO(csv_text.encode("utf-8")), "text/csv")},
    )
    assert upload.status_code == 201, upload.text
    job = upload.json()
    assert job["total_rows"] == 2
    assert job["status"] == "completed"

    export = client.get(f"/api/v1/batch/jobs/{job['id']}/export", headers=analyst_headers)
    assert export.status_code == 200
    assert "text/csv" in export.headers["content-type"]
    lines = export.text.strip().splitlines()
    assert len(lines) == 3  # header + 2 rows


def test_batch_csv_rejects_missing_columns(client: TestClient, analyst_headers: dict[str, str]) -> None:
    bad_csv = "foo,bar\n1,2\n"
    upload = client.post(
        "/api/v1/batch/upload",
        headers=analyst_headers,
        files={"file": ("bad.csv", io.BytesIO(bad_csv.encode("utf-8")), "text/csv")},
    )
    assert upload.status_code == 400


def test_reports_csv_export(client: TestClient, analyst_headers: dict[str, str]) -> None:
    summary = client.get("/api/v1/reports/summary", headers=analyst_headers)
    assert summary.status_code == 200
    assert summary.json()["total_transactions"] > 0

    csv_resp = client.get("/api/v1/reports/export/transactions.csv", headers=analyst_headers)
    assert csv_resp.status_code == 200
    assert "txn_ref" in csv_resp.text.splitlines()[0]
