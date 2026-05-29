from __future__ import annotations

from live_director.config import AppConfig

from .providers.base import AIProvider
from .providers.mock_provider import MockAIProvider
from .providers.openai_compatible import OpenAICompatibleProvider


def build_ai_provider(config: AppConfig) -> AIProvider:
    if config.ai_provider == "openai_compatible":
        return OpenAICompatibleProvider(config)
    return MockAIProvider()
