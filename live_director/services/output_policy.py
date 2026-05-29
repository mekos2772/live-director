from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class OutputPolicyDecision:
    allowed: bool
    reason: str = ""


class OutputPolicy:
    def decide(
        self,
        mode: str,
        tts_text: str | None,
        action_name: str | None,
        *,
        tags: list[str] | None = None,
        event_type: str | None = None,
    ) -> OutputPolicyDecision:
        if mode == "silent":
            return OutputPolicyDecision(False, "mode=silent")
        if mode == "focus":
            tags = tags or []
            if event_type == "gift":
                return OutputPolicyDecision(True)
            high_signal_actions = {"heart", "thank_gift", "surprised"}
            guided_actions = {
                ("thinking", "price"),
                ("nod", "buy"),
            }
            if tts_text or action_name in high_signal_actions:
                return OutputPolicyDecision(True)
            if any((action_name, tag) in guided_actions for tag in tags):
                return OutputPolicyDecision(True)
            return OutputPolicyDecision(False, "mode=focus suppressed low-priority output")
        return OutputPolicyDecision(True)
