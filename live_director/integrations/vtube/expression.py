"""Emotion → model expression (.exp3.json) activation via VTS API."""
from __future__ import annotations

import asyncio
import random
import threading

from live_director.config import AppConfig
from live_director.integrations.vtube.auth import ensure_authenticated
from live_director.integrations.vtube.client import VTubeStudioClient

HOLD_BASE_SECONDS = 3.0
HOLD_PER_INTENSITY_SECONDS = 4.0
HOLD_JITTER_SECONDS = 0.6
# Fade scales inversely with intensity: high → quick punchy, low → soft slow.
FADE_HIGH_SECONDS = 0.25
FADE_LOW_SECONDS = 0.70
FADE_JITTER_SECONDS = 0.10
FADE_OUT_SECONDS = 0.5  # symmetric default for deactivate

# Map emotion → expression file name (must match files configured on the model).
# Keep keys lowercase; lookup is case-insensitive. Unmapped emotions are no-ops.
EMOTION_TO_EXPRESSION: dict[str, str] = {
    "excited": "xinxinyan.exp3.json",
    "amused": "xinxinyan.exp3.json",
    "happy": "xinxinyan.exp3.json",
    "grateful": "xinxinyan.exp3.json",
    "shy": "haixiu.exp3.json",
    "curious": "haixiu.exp3.json",
    "focused": "heihua.exp3.json",
    "angry": "heihua.exp3.json",
    "neutral": "",
}


def _clamp_intensity(intensity: float) -> float:
    return max(0.0, min(1.0, intensity))


def _hold_seconds(intensity: float) -> float:
    base = HOLD_BASE_SECONDS + _clamp_intensity(intensity) * HOLD_PER_INTENSITY_SECONDS
    return max(1.0, base + random.uniform(-HOLD_JITTER_SECONDS, HOLD_JITTER_SECONDS))


def _fade_in_seconds(intensity: float) -> float:
    intensity = _clamp_intensity(intensity)
    base = FADE_LOW_SECONDS - (FADE_LOW_SECONDS - FADE_HIGH_SECONDS) * intensity
    return max(0.12, base + random.uniform(-FADE_JITTER_SECONDS, FADE_JITTER_SECONDS))


class ExpressionDriver:
    """Activate model-defined expressions via VTS API. Dedicated ws, thread-safe."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._client: VTubeStudioClient | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._start_lock = threading.Lock()
        self._active_file: str | None = None
        self._current_task: asyncio.Task | None = None

    def start(self) -> None:
        with self._start_lock:
            if self._loop_thread and self._loop_thread.is_alive():
                return
            self._ready.clear()
            self._loop_thread = threading.Thread(target=self._run_loop, daemon=True)
            self._loop_thread.start()
            self._ready.wait(timeout=15)

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)

        async def _connect() -> None:
            client = VTubeStudioClient(self._config.vtube_ws_url)
            await client.connect()
            await ensure_authenticated(client, self._config)
            self._client = client
            self._ready.set()

        try:
            loop.run_until_complete(_connect())
            loop.run_forever()
        except Exception:
            self._ready.set()
        finally:
            try:
                if self._client is not None:
                    loop.run_until_complete(self._client.close())
            except Exception:
                pass
            loop.close()

    def trigger(self, emotion: str, intensity: float = 0.5) -> None:
        """Non-blocking. Cancels any in-flight expression, then activates a new one."""
        if self._loop is None or self._client is None:
            return
        key = (emotion or "neutral").lower()
        file = EMOTION_TO_EXPRESSION.get(key, "")
        asyncio.run_coroutine_threadsafe(self._play(file, intensity), self._loop)

    async def _play(self, file: str, intensity: float) -> None:
        if self._current_task and not self._current_task.done():
            self._current_task.cancel()
            try:
                await self._current_task
            except (asyncio.CancelledError, Exception):
                pass
        self._current_task = asyncio.current_task()

        await self._deactivate_current()
        if not file:
            return

        try:
            await self._activate(file, _fade_in_seconds(intensity))
            self._active_file = file
            await asyncio.sleep(_hold_seconds(intensity))
            await self._deactivate_current()
        except asyncio.CancelledError:
            await self._deactivate_current()
            raise

    async def _activate(self, file: str, fade: float) -> None:
        if self._client is None:
            return
        try:
            await self._client.request(
                "ExpressionActivationRequest",
                {
                    "expressionFile": file,
                    "active": True,
                    "fadeTime": fade,
                },
                timeout=3.0,
            )
        except Exception:
            pass

    async def _deactivate_current(self) -> None:
        if self._client is None or not self._active_file:
            return
        file = self._active_file
        self._active_file = None
        try:
            await self._client.request(
                "ExpressionActivationRequest",
                {
                    "expressionFile": file,
                    "active": False,
                    "fadeTime": FADE_OUT_SECONDS,
                },
                timeout=3.0,
            )
        except Exception:
            pass

    def shutdown(self) -> None:
        if self._loop is not None:
            if self._current_task and not self._current_task.done():
                self._current_task.cancel()
            self._loop.call_soon_threadsafe(self._loop.stop)
