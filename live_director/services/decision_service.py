from __future__ import annotations

from live_director.ai.factory import build_ai_provider
from live_director.ai.providers.base import AIProvider
from live_director.config import AppConfig
from live_director.domain.decisions import OutputDecision
from live_director.domain.events import LiveEvent
from live_director.services.action_policy import refine_action
from live_director.services.rule_engine import RuleEngine


class DecisionService:
    def __init__(
        self,
        config: AppConfig,
        rule_engine: RuleEngine | None = None,
        ai_provider: AIProvider | None = None,
    ) -> None:
        self.config = config
        self.rule_engine = rule_engine or RuleEngine()
        self.ai_provider = ai_provider or build_ai_provider(config)

    async def decide(self, event: LiveEvent) -> OutputDecision:
        rule_decision = self.rule_engine.try_decide(event)
        if rule_decision is not None:
            return self._finalize(rule_decision)

        if self.config.ai_enabled:
            decision = await self.ai_provider.generate_decision(event)
            return self._finalize(decision)

        return self._finalize(
            OutputDecision(
                should_tts=False,
                tts_text="",
                action_name=None,
                action_reason="",
                reply_suggest="",
                tags=["noop"],
                reason="No rule matched and AI is disabled.",
            )
        )

    def _finalize(self, decision: OutputDecision) -> OutputDecision:
        refined, escalated = refine_action(decision.action_name, decision.emotion, decision.intensity)
        if escalated:
            decision.action_name = refined
            if "escalated" not in decision.tags:
                decision.tags = [*decision.tags, "escalated"]
        return decision
