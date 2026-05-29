from __future__ import annotations

import asyncio
import tempfile
import threading
from pathlib import Path

import httpx
import winsound

from live_director.domain.tts import TTSRequest


class HttpOpenAICompatTTSProviderError(RuntimeError):
    pass


# Voices commonly exposed by OpenAI-compatible TTS endpoints. We do not
# call a remote /voices endpoint because the spec is not standardized;
# operators override via tts_voice in settings if their endpoint differs.
DEFAULT_VOICES = ("alloy", "echo", "fable", "onyx", "nova", "shimmer")


class HttpOpenAICompatTTSProvider:
    """Calls an OpenAI-compatible /audio/speech endpoint, plays the returned WAV."""

    DEFAULT_MODEL = "tts-1"
    DEFAULT_VOICE = "alloy"

    def __init__(self) -> None:
        # winsound.PlaySound 是进程级的，后调会打断前一次。锁住保证并发请求顺序播完。
        self._play_lock = threading.Lock()

    async def list_voices(self) -> list[str]:
        return list(DEFAULT_VOICES)

    async def speak(
        self,
        request: TTSRequest,
        *,
        base_url: str,
        api_key: str,
        model: str,
    ) -> None:
        request.validate()
        if not base_url:
            raise HttpOpenAICompatTTSProviderError("tts_base_url is required for http_openai_compat")
        if not api_key:
            raise HttpOpenAICompatTTSProviderError("tts_api_key is required for http_openai_compat")

        url = base_url.rstrip("/") + "/audio/speech"
        payload = {
            "model": model or self.DEFAULT_MODEL,
            "voice": request.voice or self.DEFAULT_VOICE,
            "input": request.text,
            "response_format": "wav",
            "speed": self._rate_to_speed(request.rate),
        }
        headers = {"Authorization": f"Bearer {api_key}"}

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                audio_bytes = response.content
        except httpx.HTTPError as exc:
            raise HttpOpenAICompatTTSProviderError(f"HTTP TTS request failed: {exc}") from exc

        if not audio_bytes:
            raise HttpOpenAICompatTTSProviderError("HTTP TTS endpoint returned empty body")

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(audio_bytes)
        try:
            def _play() -> None:
                with self._play_lock:
                    winsound.PlaySound(str(tmp_path), winsound.SND_FILENAME)

            await asyncio.get_running_loop().run_in_executor(None, _play)
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass

    @staticmethod
    def _rate_to_speed(rate: int) -> float:
        # rate is -10..10 in our domain; map to OpenAI's 0.25..4.0 around 1.0.
        clamped = max(-10, min(10, rate))
        return max(0.25, min(4.0, 1.0 + clamped * 0.05))
