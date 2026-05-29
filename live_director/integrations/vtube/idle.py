"""Background idle motion: gentle head tilt (sway) + random blink + random fidgets."""
from __future__ import annotations

import asyncio
import math
import random
import threading
from typing import Callable

from live_director.config import AppConfig
from live_director.integrations.vtube.auth import ensure_authenticated
from live_director.integrations.vtube.client import VTubeStudioClient

TICK_SECONDS = 0.05
SWAY_PERIOD_SECONDS = 5.5
SWAY_AMPLITUDE_DEG = 14.0  # FaceAngleX swing (head yaw / 左右转头) — 顺滑左右摇摆
SWAY_PARAM = "FaceAngleX"
BLINK_DOWN_SECONDS = 0.08
BLINK_UP_SECONDS = 0.12
BLINK_MIN_INTERVAL = 3.0
BLINK_MAX_INTERVAL = 6.5
FIDGET_MIN_INTERVAL = 2.5
FIDGET_MAX_INTERVAL = 5.0


class IdleBreathDriver:
    """Drives FaceAngleX (gentle sway) + EyeOpenLeft/Right (random blink).

    These params are not used by motion/expression/lipsync at the same time
    in typical flows, so it cohabits without explicit coordination.
    """

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._client: VTubeStudioClient | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._start_lock = threading.Lock()
        self._running = False
        self._sway_task: asyncio.Task | None = None
        self._blink_task: asyncio.Task | None = None
        self._fidget_task: asyncio.Task | None = None
        self._fidget_callback: Callable[[], bool] | None = None

    def set_fidget_callback(self, cb: Callable[[], bool] | None) -> None:
        """Callback fired every 4-8s; returns True if a fidget was triggered.

        Caller decides whether it's safe to fidget right now (e.g. no TTS in flight).
        Returning False is harmless — driver just waits and tries again.
        """
        self._fidget_callback = cb

    def start(self) -> None:
        with self._start_lock:
            if self._loop_thread and self._loop_thread.is_alive():
                if not self._running:
                    self._running = True
                    asyncio.run_coroutine_threadsafe(self._start_loops(), self._loop)
                return
            self._ready.clear()
            self._loop_thread = threading.Thread(target=self._run_loop, daemon=True)
            self._loop_thread.start()
            self._ready.wait(timeout=15)
            self._running = True
            if self._loop is not None and self._client is not None:
                asyncio.run_coroutine_threadsafe(self._start_loops(), self._loop)

    def stop(self) -> None:
        self._running = False
        if self._loop is None:
            return
        asyncio.run_coroutine_threadsafe(self._stop_loops(), self._loop)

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

    async def _start_loops(self) -> None:
        await self._stop_loops()
        self._sway_task = asyncio.create_task(self._sway_forever())
        self._blink_task = asyncio.create_task(self._blink_forever())
        self._fidget_task = asyncio.create_task(self._fidget_forever())

    async def _stop_loops(self) -> None:
        for task in (self._sway_task, self._blink_task, self._fidget_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
        self._sway_task = None
        self._blink_task = None
        self._fidget_task = None
        # zero out so next driver can take over cleanly
        await self._inject({SWAY_PARAM: 0.0, "EyeOpenLeft": 1.0, "EyeOpenRight": 1.0})

    async def _sway_forever(self) -> None:
        loop = asyncio.get_running_loop()
        start = loop.time()
        try:
            while self._running:
                t = loop.time() - start
                value = math.sin(2 * math.pi * t / SWAY_PERIOD_SECONDS) * SWAY_AMPLITUDE_DEG
                await self._inject({SWAY_PARAM: value})
                await asyncio.sleep(TICK_SECONDS)
        except asyncio.CancelledError:
            raise

    async def _blink_forever(self) -> None:
        try:
            while self._running:
                wait = random.uniform(BLINK_MIN_INTERVAL, BLINK_MAX_INTERVAL)
                await asyncio.sleep(wait)
                if not self._running:
                    break
                # close
                steps = max(1, int(BLINK_DOWN_SECONDS / TICK_SECONDS))
                for i in range(1, steps + 1):
                    v = 1.0 - i / steps
                    await self._inject({"EyeOpenLeft": v, "EyeOpenRight": v})
                    await asyncio.sleep(TICK_SECONDS)
                # open
                steps = max(1, int(BLINK_UP_SECONDS / TICK_SECONDS))
                for i in range(1, steps + 1):
                    v = i / steps
                    await self._inject({"EyeOpenLeft": v, "EyeOpenRight": v})
                    await asyncio.sleep(TICK_SECONDS)
        except asyncio.CancelledError:
            raise

    async def _fidget_forever(self) -> None:
        try:
            while self._running:
                wait = random.uniform(FIDGET_MIN_INTERVAL, FIDGET_MAX_INTERVAL)
                await asyncio.sleep(wait)
                if not self._running:
                    break
                cb = self._fidget_callback
                if cb is None:
                    continue
                try:
                    cb()  # caller decides + dispatches
                except Exception:
                    pass
        except asyncio.CancelledError:
            raise

    async def _inject(self, values: dict[str, float]) -> None:
        if self._client is None:
            return
        try:
            await self._client.request(
                "InjectParameterDataRequest",
                {
                    "faceFound": True,
                    "mode": "set",
                    "parameterValues": [
                        {"id": p, "value": v, "weight": 1.0}
                        for p, v in values.items()
                    ],
                },
                timeout=2.0,
            )
        except Exception:
            pass

    def shutdown(self) -> None:
        self._running = False
        if self._loop is not None:
            try:
                asyncio.run_coroutine_threadsafe(self._stop_loops(), self._loop).result(timeout=3)
            except Exception:
                pass
            self._loop.call_soon_threadsafe(self._loop.stop)
