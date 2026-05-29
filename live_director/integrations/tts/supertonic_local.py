from __future__ import annotations

import asyncio
import tempfile
import threading
from pathlib import Path

import winsound

from supertonic import TTS

from live_director.domain.tts import TTSRequest


class SupertonicLocalError(RuntimeError):
    pass


class SupertonicLocalProvider:
    """Local low-resource TTS provider backed by Supertone's supertonic."""

    DEFAULT_MODEL = "supertonic-3"
    DEFAULT_STYLE = "F1"
    # Supertonic v1.3.x does not support 'zh'. 'na' is the language-neutral
    # path that accepts any text; quality for Chinese is approximate.
    NEUTRAL_LANG = "na"
    DEFAULT_LANG = "en"

    def __init__(self) -> None:
        self._cache: dict[str, TTS] = {}
        # winsound.PlaySound 是进程级的，后调会打断前一次。锁住保证并发请求顺序播完。
        self._play_lock = threading.Lock()

    async def list_voices(self, model: str = "") -> list[str]:
        engine = await self._get_engine(model or self.DEFAULT_MODEL)
        return list(engine.voice_style_names)

    async def speak(self, request: TTSRequest, *, model: str = "") -> None:
        request.validate()

        engine = await self._get_engine(model or self.DEFAULT_MODEL)
        style_name = request.voice or self.DEFAULT_STYLE

        try:
            style = engine.get_voice_style(style_name)
        except Exception as exc:
            raise SupertonicLocalError(f"Unknown Supertonic voice style: {style_name}") from exc

        lang = self._pick_lang(request.text)
        loop = asyncio.get_running_loop()

        try:
            wav, _ = await loop.run_in_executor(
                None,
                lambda: engine.synthesize(
                    request.text,
                    voice_style=style,
                    lang=lang,
                    speed=1.0,
                    verbose=False,
                ),
            )
        except Exception as exc:
            raise SupertonicLocalError(str(exc)) from exc

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            engine.save_audio(wav, str(tmp_path))

            def _play() -> None:
                with self._play_lock:
                    winsound.PlaySound(str(tmp_path), winsound.SND_FILENAME)

            await loop.run_in_executor(None, _play)
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass

    async def _get_engine(self, model_name: str) -> TTS:
        if model_name in self._cache:
            return self._cache[model_name]
        loop = asyncio.get_running_loop()
        engine = await loop.run_in_executor(None, lambda: TTS(model=model_name, auto_download=True))
        self._cache[model_name] = engine
        return engine

    def _pick_lang(self, text: str) -> str:
        for ch in text:
            if "\u4e00" <= ch <= "\u9fff":
                return self.NEUTRAL_LANG
        return self.DEFAULT_LANG
