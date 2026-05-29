from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class OutputDecision:
    should_tts: bool = False
    tts_text: str = ""
    action_name: str | None = None
    action_reason: str = ""
    emotion: str = "neutral"
    intensity: float = 0.5
    reply_suggest: str = ""
    tags: list[str] = field(default_factory=list)
    reason: str = ""
    extra_action: str | None = None  # model-specific hotkey name picked by AI
    music_request: str | None = None  # 点歌请求：search keyword 已抽出

    def as_dict(self) -> dict[str, object]:
        return {
            "should_tts": self.should_tts,
            "tts_text": self.tts_text,
            "action_name": self.action_name,
            "action_reason": self.action_reason,
            "emotion": self.emotion,
            "intensity": self.intensity,
            "reply_suggest": self.reply_suggest,
            "tags": self.tags,
            "reason": self.reason,
            "extra_action": self.extra_action,
            "music_request": self.music_request,
        }
