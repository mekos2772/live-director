from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

logger = logging.getLogger(__name__)


class IdleLoop:
    """Background asyncio task that periodically asks controller to tick idle.

    Pacing and skip conditions live in controller.tick_idle. This class only
    handles the lifecycle and interval.
    """

    def __init__(self, tick: Callable[[], Awaitable[dict]], interval_provider: Callable[[], int]) -> None:
        self._tick = tick
        self._interval_provider = interval_provider
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._run(), name="idle-loop")

    async def stop(self) -> None:
        if not self.running:
            return
        self._stop.set()
        try:
            await asyncio.wait_for(self._task, timeout=5.0)
        except asyncio.TimeoutError:
            self._task.cancel()
        self._task = None

    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                await self._tick()
            except Exception as exc:
                logger.warning("idle tick failed: %s", exc)
            interval = max(10, int(self._interval_provider()))
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                continue
