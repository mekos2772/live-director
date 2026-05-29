from __future__ import annotations

from typing import TYPE_CHECKING

from live_director.domain.tts import TTSRequest

if TYPE_CHECKING:
    from live_director.integrations.tts.http_openai_compat import HttpOpenAICompatTTSProvider
    from live_director.integrations.tts.melo_local import MeloLocalProvider
    from live_director.integrations.tts.supertonic_local import SupertonicLocalProvider
    from live_director.integrations.tts.windows_speech import WindowsSpeechProvider


class TTSService:
    def __init__(
        self,
        windows_provider: "WindowsSpeechProvider | None" = None,
        supertonic_provider: "SupertonicLocalProvider | None" = None,
        http_provider: "HttpOpenAICompatTTSProvider | None" = None,
        melo_provider: "MeloLocalProvider | None" = None,
    ) -> None:
        self._windows_provider = windows_provider
        self._supertonic_provider = supertonic_provider
        self._http_provider = http_provider
        self._melo_provider = melo_provider

    @property
    def windows_provider(self) -> "WindowsSpeechProvider":
        if self._windows_provider is None:
            from live_director.integrations.tts.windows_speech import WindowsSpeechProvider

            self._windows_provider = WindowsSpeechProvider()
        return self._windows_provider

    @property
    def supertonic_provider(self) -> "SupertonicLocalProvider":
        if self._supertonic_provider is None:
            from live_director.integrations.tts.supertonic_local import SupertonicLocalProvider

            self._supertonic_provider = SupertonicLocalProvider()
        return self._supertonic_provider

    @property
    def http_provider(self) -> "HttpOpenAICompatTTSProvider":
        if self._http_provider is None:
            from live_director.integrations.tts.http_openai_compat import HttpOpenAICompatTTSProvider

            self._http_provider = HttpOpenAICompatTTSProvider()
        return self._http_provider

    @property
    def melo_provider(self) -> "MeloLocalProvider":
        if self._melo_provider is None:
            from live_director.integrations.tts.melo_local import MeloLocalProvider

            self._melo_provider = MeloLocalProvider()
        return self._melo_provider

    async def list_voices(self, provider_name: str = "windows_speech", *, model: str = "") -> list[str]:
        if provider_name == "supertonic_local":
            return await self.supertonic_provider.list_voices(model)
        if provider_name == "http_openai_compat":
            return await self.http_provider.list_voices()
        if provider_name == "melo_local":
            return await self.melo_provider.list_voices(model)
        return await self.windows_provider.list_voices()

    async def speak(
        self,
        request: TTSRequest,
        *,
        provider_name: str = "windows_speech",
        base_url: str = "",
        api_key: str = "",
        model: str = "",
    ) -> None:
        if provider_name == "supertonic_local":
            await self.supertonic_provider.speak(request, model=model)
            return
        if provider_name == "http_openai_compat":
            await self.http_provider.speak(
                request,
                base_url=base_url,
                api_key=api_key,
                model=model,
            )
            return
        if provider_name == "melo_local":
            await self.melo_provider.speak(request, model=model)
            return
        await self.windows_provider.speak(request)
