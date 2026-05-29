"""Procedural motions driven by VTS parameter injection.

Each action is a list of keyframes (time_offset_seconds, {param: value}).
The driver interpolates linearly between consecutive frames, ticks at ~50Hz,
and zeros all touched params at the end. Independent ws connection.
"""
from __future__ import annotations

import asyncio
import random
import threading
from typing import Sequence

from live_director.config import AppConfig
from live_director.integrations.vtube.auth import ensure_authenticated
from live_director.integrations.vtube.client import VTubeStudioClient

TICK_SECONDS = 0.02
JITTER_AMPLITUDE_DEG = 2.0

Keyframe = tuple[float, dict[str, float]]


def _jitter_keyframes(keyframes: Sequence[Keyframe], amplitude: float = JITTER_AMPLITUDE_DEG) -> list[Keyframe]:
    """Copy keyframes with ±amplitude noise on intermediate frames.

    Endpoints (first + last) keep their values so the motion still resolves to
    its rest pose; only the in-between frames wiggle, so two consecutive plays
    of the same action don't look like a copy-paste.
    """
    if len(keyframes) <= 2:
        return [(t, dict(v)) for t, v in keyframes]
    out: list[Keyframe] = [(keyframes[0][0], dict(keyframes[0][1]))]
    for t, vals in keyframes[1:-1]:
        out.append((t, {k: v + random.uniform(-amplitude, amplitude) for k, v in vals.items()}))
    out.append((keyframes[-1][0], dict(keyframes[-1][1])))
    return out


# VTS only allows injecting *tracking* parameters (not Live2D ParamXxx).
# FaceAngleX/Y/Z are the standard ones, mapped by VTS to ParamAngleX/Y/Z.
# Range: -30..30 each.
#   FaceAngleX: head yaw   (+ = look right)
#   FaceAngleY: head pitch (+ = look up,  - = nod down)
#   FaceAngleZ: head roll  (+ = tilt right)

MOTIONS: dict[str, list[Keyframe]] = {
    # gentle nod down then slight rebound up then back
    "nod": [
        (0.00, {"FaceAngleY": 0.0}),
        (0.20, {"FaceAngleY": -14.0}),
        (0.45, {"FaceAngleY": 6.0}),
        (0.70, {"FaceAngleY": 0.0}),
    ],
    # head tilt to one side, hold, return — "hmm let me think"
    "thinking": [
        (0.00, {"FaceAngleZ": 0.0, "FaceAngleY": 0.0}),
        (0.40, {"FaceAngleZ": -15.0, "FaceAngleY": 3.0}),
        (1.40, {"FaceAngleZ": -15.0, "FaceAngleY": 3.0}),
        (1.90, {"FaceAngleZ": 0.0, "FaceAngleY": 0.0}),
    ],
    # head sway side to side a few times — energetic greeting
    "happy_wave": [
        (0.00, {"FaceAngleZ": 0.0, "FaceAngleX": 0.0}),
        (0.25, {"FaceAngleZ": 10.0,  "FaceAngleX": 6.0}),
        (0.60, {"FaceAngleZ": -10.0, "FaceAngleX": -6.0}),
        (0.95, {"FaceAngleZ": 10.0,  "FaceAngleX": 6.0}),
        (1.30, {"FaceAngleZ": 0.0,   "FaceAngleX": 0.0}),
    ],
    # deep bow-like nod once
    "thank_gift": [
        (0.00, {"FaceAngleY": 0.0}),
        (0.45, {"FaceAngleY": -25.0}),
        (1.10, {"FaceAngleY": -25.0}),
        (1.60, {"FaceAngleY": 0.0}),
    ],
    # cute little tilt — pairs nicely with xinxinyan expression
    "heart": [
        (0.00, {"FaceAngleZ": 0.0,   "FaceAngleY": 0.0}),
        (0.35, {"FaceAngleZ": -12.0, "FaceAngleY": -4.0}),
        (1.20, {"FaceAngleZ": -12.0, "FaceAngleY": -4.0}),
        (1.70, {"FaceAngleZ": 0.0,   "FaceAngleY": 0.0}),
    ],
    # quick recoil up
    "surprised": [
        (0.00, {"FaceAngleY": 0.0}),
        (0.15, {"FaceAngleY": 18.0}),
        (0.55, {"FaceAngleY": 14.0}),
        (0.95, {"FaceAngleY": 0.0}),
    ],
    "idle": [],

    # --- Fidgets: small, ambient movements played during quiet stretches.
    # IMPORTANT: idle driver continuously drives FaceAngleZ (sway). Fidgets must
    # only touch FaceAngleX (yaw) and FaceAngleY (pitch) to avoid fighting it.
    "fidget_nod_small": [
        (0.00, {"FaceAngleY": 0.0}),
        (0.25, {"FaceAngleY": -6.0}),
        (0.55, {"FaceAngleY": 3.0}),
        (0.85, {"FaceAngleY": 0.0}),
    ],
    "fidget_look_left": [
        (0.00, {"FaceAngleX": 0.0}),
        (0.35, {"FaceAngleX": -8.0}),
        (1.10, {"FaceAngleX": -8.0}),
        (1.55, {"FaceAngleX": 0.0}),
    ],
    "fidget_look_right": [
        (0.00, {"FaceAngleX": 0.0}),
        (0.35, {"FaceAngleX": 8.0}),
        (1.10, {"FaceAngleX": 8.0}),
        (1.55, {"FaceAngleX": 0.0}),
    ],
    "fidget_look_up": [
        (0.00, {"FaceAngleY": 0.0}),
        (0.30, {"FaceAngleY": 7.0}),
        (1.00, {"FaceAngleY": 7.0}),
        (1.45, {"FaceAngleY": 0.0}),
    ],
    # quick downward glance — "看一下手边"
    "fidget_look_down": [
        (0.00, {"FaceAngleY": 0.0}),
        (0.30, {"FaceAngleY": -8.0}),
        (0.95, {"FaceAngleY": -8.0}),
        (1.40, {"FaceAngleY": 0.0}),
    ],
    # gaze into the distance, slow — "看远处发呆"
    "fidget_look_far": [
        (0.00, {"FaceAngleX": 0.0,  "FaceAngleY": 0.0}),
        (0.50, {"FaceAngleX": 5.0,  "FaceAngleY": 4.0}),
        (1.80, {"FaceAngleX": 5.0,  "FaceAngleY": 4.0}),
        (2.30, {"FaceAngleX": 0.0,  "FaceAngleY": 0.0}),
    ],
    # micro body sway, several gentle waves — "身体微晃"
    "fidget_micro_sway": [
        (0.00, {"FaceAngleX": 0.0}),
        (0.30, {"FaceAngleX": 3.0}),
        (0.60, {"FaceAngleX": -3.0}),
        (0.90, {"FaceAngleX": 3.0}),
        (1.20, {"FaceAngleX": -2.0}),
        (1.50, {"FaceAngleX": 0.0}),
    ],
    # brief recoil + return — "咳嗽 / 噎了一下"
    "fidget_cough": [
        (0.00, {"FaceAngleY": 0.0,  "FaceAngleX": 0.0}),
        (0.10, {"FaceAngleY": -10.0,"FaceAngleX": -4.0}),
        (0.30, {"FaceAngleY": 4.0,  "FaceAngleX": 2.0}),
        (0.55, {"FaceAngleY": 0.0,  "FaceAngleX": 0.0}),
    ],
    # slow head-tilt-then-shake — "整理头发 / 拨发"
    "fidget_hair": [
        (0.00, {"FaceAngleX": 0.0, "FaceAngleY": 0.0}),
        (0.40, {"FaceAngleX": 6.0, "FaceAngleY": 2.0}),
        (1.10, {"FaceAngleX": 7.0, "FaceAngleY": 1.0}),
        (1.80, {"FaceAngleX": 0.0, "FaceAngleY": 0.0}),
    ],
}

# Full pool, used when not speaking.
FIDGET_ACTIONS: tuple[str, ...] = (
    "fidget_nod_small",
    "fidget_look_left",
    "fidget_look_right",
    "fidget_look_up",
    "fidget_look_down",
    "fidget_look_far",
    "fidget_micro_sway",
    "fidget_cough",
    "fidget_hair",
)

# Subtle subset, safe to play *during* lipsync — only Y-axis (pitch) so it
# doesn't fight the idle sway that now owns FaceAngleX. Keep head amplitude
# low so the mouth keeps driving and we don't visually punch over the
# talking pose.
FIDGET_ACTIONS_TALKING: tuple[str, ...] = (
    "fidget_nod_small",
    "fidget_look_up",
    "fidget_look_down",
)

# Union of all params we ever touch, for clean reset on cancel
ALL_PARAMS: tuple[str, ...] = tuple(
    sorted({p for kfs in MOTIONS.values() for _, vals in kfs for p in vals})
)


def supports(action: str) -> bool:
    return action in MOTIONS and bool(MOTIONS[action])


def duration_seconds(action: str) -> float:
    """Total runtime of the procedural motion for `action`, in seconds (0 if none)."""
    kfs = MOTIONS.get(action) or []
    return kfs[-1][0] if kfs else 0.0


class MotionDriver:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._client: VTubeStudioClient | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._start_lock = threading.Lock()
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

    def trigger(self, action: str) -> bool:
        """Non-blocking. Returns False if action has no procedural motion defined."""
        if not supports(action):
            return False
        if self._loop is None or self._client is None:
            return False
        asyncio.run_coroutine_threadsafe(self._play(_jitter_keyframes(MOTIONS[action])), self._loop)
        return True

    async def _play(self, keyframes: Sequence[Keyframe]) -> None:
        if self._current_task and not self._current_task.done():
            self._current_task.cancel()
            try:
                await self._current_task
            except (asyncio.CancelledError, Exception):
                pass
        self._current_task = asyncio.current_task()

        try:
            await self._interpolate(keyframes)
            await self._inject({p: 0.0 for p in ALL_PARAMS})
        except asyncio.CancelledError:
            await self._inject({p: 0.0 for p in ALL_PARAMS})
            raise

    async def _interpolate(self, keyframes: Sequence[Keyframe]) -> None:
        if not keyframes:
            return
        duration = keyframes[-1][0]
        if duration <= 0:
            await self._inject(keyframes[-1][1])
            return

        # Collect every param that any frame mentions; missing frames extrapolate from neighbors.
        all_keys = sorted({k for _, vals in keyframes for k in vals})
        # Backfill values: for each frame, fill missing keys with previous frame's value or 0
        filled: list[tuple[float, dict[str, float]]] = []
        last: dict[str, float] = {k: 0.0 for k in all_keys}
        for t, vals in keyframes:
            merged = dict(last)
            merged.update(vals)
            filled.append((t, merged))
            last = merged

        loop = asyncio.get_running_loop()
        start = loop.time()
        idx = 0
        while True:
            now = loop.time() - start
            if now >= duration:
                break
            while idx + 1 < len(filled) and filled[idx + 1][0] <= now:
                idx += 1
            if idx + 1 >= len(filled):
                await self._inject(filled[-1][1])
                break
            t0, v0 = filled[idx]
            t1, v1 = filled[idx + 1]
            span = max(1e-6, t1 - t0)
            f = (now - t0) / span
            f = max(0.0, min(1.0, f))
            values = {k: v0[k] + (v1[k] - v0[k]) * f for k in all_keys}
            await self._inject(values)
            await asyncio.sleep(TICK_SECONDS)

    async def _inject(self, values: dict[str, float]) -> None:
        if self._client is None or not values:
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
        if self._loop is not None:
            if self._current_task and not self._current_task.done():
                self._current_task.cancel()
            self._loop.call_soon_threadsafe(self._loop.stop)
