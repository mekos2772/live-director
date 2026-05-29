"""Real-time lip sync: stream WAV amplitude to VTS MouthOpen parameter."""
from __future__ import annotations

import asyncio
import threading
import time
import wave
from pathlib import Path

from live_director.config import AppConfig
from live_director.integrations.vtube.auth import ensure_authenticated
from live_director.integrations.vtube.client import VTubeStudioClient

PARAM_ID = "MouthOpen"
TICK_SECONDS = 0.033
PLUGIN_NAME_LIPSYNC = "Live Director LipSync"


def _read_pcm_envelope(wav_path: Path, tick_seconds: float) -> tuple[list[float], float]:
    """Return per-tick normalized amplitude (0..1) and total duration in seconds."""
    with wave.open(str(wav_path), "rb") as wf:
        sample_rate = wf.getframerate()
        sample_width = wf.getsampwidth()
        n_channels = wf.getnchannels()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sample_width != 2:
        return [], n_frames / max(sample_rate, 1)

    import array

    samples = array.array("h")
    samples.frombytes(raw)
    if n_channels > 1:
        samples = array.array("h", samples[::n_channels])

    window = max(1, int(sample_rate * tick_seconds))
    envelope: list[float] = []
    peak = 1.0
    for i in range(0, len(samples), window):
        chunk = samples[i : i + window]
        if not chunk:
            continue
        s = 0
        for v in chunk:
            s += v * v
        rms = (s / len(chunk)) ** 0.5
        envelope.append(rms)
        if rms > peak:
            peak = rms

    if peak > 0:
        envelope = [min(1.0, v / peak * 0.45) for v in envelope]

    duration = len(samples) / sample_rate if sample_rate else 0.0
    return envelope, duration


class LipSyncDriver:
    """Owns a dedicated VTS websocket; safe to call from any thread."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._client: VTubeStudioClient | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._start_lock = threading.Lock()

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
            cfg = self._config
            client = VTubeStudioClient(cfg.vtube_ws_url)
            await client.connect()
            # Reuse existing token; auth must use a plugin name VTS already trusts.
            # We piggy-back on the main app's identity to skip the popup.
            await ensure_authenticated(client, cfg)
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

    def play_envelope(self, wav_path: Path, start_monotonic: float) -> None:
        """Schedule envelope streaming on the driver's loop. Non-blocking."""
        if self._loop is None or self._client is None:
            return
        envelope, duration = _read_pcm_envelope(wav_path, TICK_SECONDS)
        if not envelope:
            return
        asyncio.run_coroutine_threadsafe(
            self._stream(envelope, duration, start_monotonic),
            self._loop,
        )

    async def _stream(
        self,
        envelope: list[float],
        duration: float,
        start_monotonic: float,
    ) -> None:
        client = self._client
        if client is None:
            return
        n = len(envelope)
        end = start_monotonic + duration
        while True:
            now = time.monotonic()
            if now >= end:
                break
            idx = int((now - start_monotonic) / TICK_SECONDS)
            if idx >= n:
                break
            value = envelope[idx] if idx >= 0 else 0.0
            await self._inject(client, value)
            await asyncio.sleep(TICK_SECONDS)
        await self._inject(client, 0.0)

    async def _inject(self, client: VTubeStudioClient, value: float) -> None:
        try:
            await client.request(
                "InjectParameterDataRequest",
                {
                    "faceFound": True,
                    "mode": "set",
                    "parameterValues": [
                        {"id": PARAM_ID, "value": max(0.0, min(1.0, value)), "weight": 1.0},
                    ],
                },
                timeout=2.0,
            )
        except Exception:
            pass

    def shutdown(self) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)
