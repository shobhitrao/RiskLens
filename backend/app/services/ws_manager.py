"""WebSocket connection registry and broadcaster for real-time transactions and alerts."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    def __init__(self) -> None:
        self._connections: dict[WebSocket, dict[str, Any]] = {}

    async def connect(
        self,
        websocket: WebSocket,
        *,
        user_id: int,
        email: str,
        role: str,
        already_accepted: bool = False,
    ) -> None:
        if not already_accepted:
            await websocket.accept()
        self._connections[websocket] = {"user_id": user_id, "email": email, "role": role}
        logger.info("WebSocket connected: %s (%s) | active=%d", email, role, len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        info = self._connections.pop(websocket, None)
        if info:
            logger.info("WebSocket disconnected: %s | active=%d", info["email"], len(self._connections))

    @property
    def active_count(self) -> int:
        return len(self._connections)

    async def broadcast(self, message: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        for ws in list(self._connections.keys()):
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)


ws_manager = WebSocketManager()
