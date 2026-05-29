from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

import websockets


class VTubeStudioError(RuntimeError):
    pass


class VTubeStudioClient:
    def __init__(self, websocket_url: str) -> None:
        self.websocket_url = websocket_url
        self._ws: websockets.ClientConnection | None = None

    async def connect(self) -> None:
        try:
            self._ws = await websockets.connect(self.websocket_url)
        except OSError as exc:
            raise VTubeStudioError(f"Could not connect to VTube Studio at {self.websocket_url}: {exc}") from exc

    async def close(self) -> None:
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

    async def request(
        self,
        message_type: str,
        data: dict[str, Any] | None = None,
        timeout: float = 10.0,
    ) -> dict[str, Any]:
        if self._ws is None:
            raise VTubeStudioError("WebSocket is not connected")

        request = {
            "apiName": "VTubeStudioPublicAPI",
            "apiVersion": "1.0",
            "requestID": str(uuid.uuid4()),
            "messageType": message_type,
            "data": data or {},
        }
        await self._ws.send(json.dumps(request))
        try:
            raw = await asyncio.wait_for(self._ws.recv(), timeout=timeout)
        except asyncio.TimeoutError as exc:
            raise VTubeStudioError(f"Timed out waiting for response to {message_type}") from exc

        response = json.loads(raw)
        if response.get("messageType") == "APIError":
            error_data = response.get("data", {})
            raise VTubeStudioError(
                f"{error_data.get('message', 'VTube Studio API error')} "
                f"(errorID={error_data.get('errorID')})"
            )
        return response
