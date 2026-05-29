from __future__ import annotations

import asyncio
import tempfile
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import winsound

from live_director.domain.tts import TTSRequest
from live_director.integrations.vtube.lipsync import LipSyncDriver

if TYPE_CHECKING:
    from melo.api import TTS
else:
    TTS = Any


class MeloLocalError(RuntimeError):
    pass


class MeloLocalProvider:
    """Local TTS provider backed by MeloTTS. Supports zh/en/ja/ko/es/fr."""

    DEFAULT_LANGUAGE = "ZH"
    SUPPORTED_LANGUAGES = ("ZH", "EN", "JP", "KR", "ES", "FR")

    def __init__(
        self,
        device: str = "auto",
        lipsync: LipSyncDriver | None = None,
    ) -> None:
        self._device = device
        self._cache: dict[str, TTS] = {}
        self._play_lock = threading.Lock()
        self._lipsync = lipsync

    def set_lipsync(self, lipsync: LipSyncDriver | None) -> None:
        self._lipsync = lipsync

    async def list_voices(self, model: str = "") -> list[str]:
        engine = await self._get_engine(model or self.DEFAULT_LANGUAGE)
        return list(engine.hps.data.spk2id.keys())

    async def speak(self, request: TTSRequest, *, model: str = "") -> None:
        request.validate()

        language = (model or self.DEFAULT_LANGUAGE).upper()
        engine = await self._get_engine(language)

        speakers = engine.hps.data.spk2id
        voice_keys = list(speakers.keys())
        voice_name = request.voice or voice_keys[0]
        if voice_name not in voice_keys:
            # Fall back to the first speaker instead of erroring out — upstream
            # relays (e.g. dycast) sometimes inject a voice name meant for a
            # different provider (windows_speech). Tolerate it.
            voice_name = voice_keys[0]
        speaker_id = speakers[voice_name]

        speed = 1.0 + max(-10, min(10, request.rate)) * 0.05
        loop = asyncio.get_running_loop()

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            await loop.run_in_executor(
                None,
                lambda: engine.tts_to_file(
                    request.text,
                    speaker_id,
                    str(tmp_path),
                    speed=speed,
                    quiet=True,
                ),
            )
        except Exception as exc:
            tmp_path.unlink(missing_ok=True)
            raise MeloLocalError(str(exc)) from exc

        threading.Thread(
            target=self._play_and_cleanup,
            args=(tmp_path,),
            daemon=True,
        ).start()

    def _play_and_cleanup(self, wav_path: Path) -> None:
        with self._play_lock:
            try:
                if self._lipsync is not None:
                    self._lipsync.play_envelope(wav_path, time.monotonic())
                winsound.PlaySound(str(wav_path), winsound.SND_FILENAME)
            finally:
                try:
                    wav_path.unlink(missing_ok=True)
                except Exception:
                    pass

    def wait_until_idle(self) -> None:
        """Block the calling thread until the current playback (if any) finishes.

        speak() returns the moment synthesis finishes; actual audio plays in a
        background thread serialized by _play_lock. Acquiring + releasing the
        lock here waits for that thread to release it.
        """
        with self._play_lock:
            pass

    async def _get_engine(self, language: str) -> TTS:
        language = language.upper()
        if language not in self.SUPPORTED_LANGUAGES:
            raise MeloLocalError(f"Unsupported Melo language: {language}")
        if language in self._cache:
            return self._cache[language]
        try:
            from melo.api import TTS as MeloTTS
        except Exception as exc:
            raise MeloLocalError(
                "MeloTTS is not installed or could not be imported. "
                "Install the optional MeloTTS stack before using tts_provider=melo_local."
            ) from exc
        loop = asyncio.get_running_loop()
        engine = await loop.run_in_executor(
            None,
            lambda: MeloTTS(language=language, device=self._device),
        )
        self._cache[language] = engine
        return engine
