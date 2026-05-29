from __future__ import annotations

from live_director.domain.decisions import OutputDecision
from live_director.domain.events import LiveEvent

from .base import AIProvider


class MockAIProvider(AIProvider):
    async def generate_decision(self, event: LiveEvent) -> OutputDecision:
        if event.event_type == "comment" and event.content.strip():
            return OutputDecision(
                should_tts=False,
                tts_text="",
                action_name="nod",
                action_reason="mock ai default comment response",
                emotion="curious",
                intensity=0.4,
                reply_suggest=f"可以顺着回答：{event.content.strip()}",
                tags=["ai", "mock"],
                reason="Mock AI fallback produced a generic reply suggestion.",
            )
        return OutputDecision(
            should_tts=False,
            tts_text="",
            action_name=None,
            action_reason="",
            reply_suggest="",
            tags=["ai", "noop"],
            reason="Mock AI found nothing useful to add.",
        )
