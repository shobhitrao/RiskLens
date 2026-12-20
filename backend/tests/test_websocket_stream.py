"""Tests for WebSocket authentication, stream controls, and simulated batch broadcasts."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


def test_websocket_rejects_missing_or_invalid_token(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as exc_info, client.websocket_connect("/ws/live") as ws:
        ws.send_json({"type": "auth", "token": ""})
        ws.receive_json()
    assert exc_info.value.code == 4401

    with pytest.raises(WebSocketDisconnect) as exc_info2, client.websocket_connect("/ws/live") as ws2:
        ws2.send_json({"type": "auth", "token": "invalid.jwt.token"})
        ws2.receive_json()
    assert exc_info2.value.code == 4401


def test_websocket_authenticated_connect_and_stream_status(
    client: TestClient,
    analyst_tokens: dict,
    analyst_headers: dict[str, str],
) -> None:
    token = analyst_tokens["access_token"]
    with client.websocket_connect("/ws/live") as ws:
        ws.send_json({"type": "auth", "token": token})
        connected = ws.receive_json()
        assert connected["event"] == "connected"
        assert connected["payload"]["role"] == "analyst"

        status_msg = ws.receive_json()
        assert status_msg["event"] == "stream_status"
        assert status_msg["payload"]["is_simulated"] is True

        ws.send_text("ping")
        assert ws.receive_json() == {"event": "pong"}

    # Simulate batch REST endpoint works and emits simulated records
    sim = client.post(
        "/api/v1/stream/simulate",
        headers=analyst_headers,
        json={"count": 3, "fraud_rate": 0.5},
    )
    assert sim.status_code == 200
    body = sim.json()
    assert body["generated"] == 3
    assert all(item["is_simulated"] is True for item in body["items"])

    # Verify stop endpoint works cleanly
    stop = client.post("/api/v1/stream/stop", headers=analyst_headers)
    assert stop.status_code == 200
    assert stop.json()["state"] == "stopped"
