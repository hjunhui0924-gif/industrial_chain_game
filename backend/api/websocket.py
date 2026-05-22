from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self.active_connections: dict[str, list[WebSocket]] = defaultdict(list)
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, game_id: str) -> None:
        await websocket.accept()
        async with self._lock:
            self.active_connections[game_id].append(websocket)

    def disconnect(self, websocket: WebSocket, game_id: str) -> None:
        connections = self.active_connections.get(game_id, [])
        if websocket in connections:
            connections.remove(websocket)
        if not connections and game_id in self.active_connections:
            del self.active_connections[game_id]

    async def broadcast(self, game_id: str, message: dict[str, Any]) -> None:
        stale_connections: list[WebSocket] = []
        for websocket in list(self.active_connections.get(game_id, [])):
            try:
                await websocket.send_json(message)
            except Exception:
                stale_connections.append(websocket)
        for websocket in stale_connections:
            self.disconnect(websocket, game_id)


manager = ConnectionManager()
