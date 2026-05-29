from __future__ import annotations

import re

from live_director.domain.decisions import OutputDecision
from live_director.domain.events import LiveEvent


MUSIC_TRIGGERS = re.compile(
    r"^\s*(?:点歌|点首歌|放歌|放一首|放首|放一个|来一首|来首|想听|播放)\s*[:：]?\s*(.+?)\s*$"
)


def _detect_music_query(content: str) -> str | None:
    if not content:
        return None
    m = MUSIC_TRIGGERS.match(content)
    if not m:
        return None
    q = m.group(1).strip().strip("《》\"'")
    if 1 <= len(q) <= 40:
        return q
    return None


class RuleEngine:
    def try_decide(self, event: LiveEvent) -> OutputDecision | None:
        event.validate()

        if event.event_type == "gift":
            gift_label = event.gift_name or "礼物"
            count_label = f"{event.gift_count}个" if event.gift_count else ""
            text = f"谢谢{event.nickname or '朋友'}送出的{count_label}{gift_label}"
            return OutputDecision(
                should_tts=True,
                tts_text=text,
                action_name="heart",
                action_reason="gift received",
                emotion="grateful",
                intensity=0.8,
                reply_suggest="谢谢支持，喜欢的话可以继续看看。",
                tags=["gift", "thanks"],
                reason="Gift events should produce immediate gratitude output.",
            )

        if event.event_type == "comment":
            q = _detect_music_query(event.content or "")
            if q:
                return OutputDecision(
                    should_tts=True,
                    tts_text=f"好嘞，马上给你点《{q}》",
                    action_name="happy_wave",
                    action_reason="music request acknowledged",
                    emotion="encouraging",
                    intensity=0.6,
                    reply_suggest="",
                    tags=["music_request"],
                    reason=f"music request matched: {q}",
                    music_request=q,
                )

        return None

    def decide(self, event: LiveEvent) -> OutputDecision:
        decision = self.try_decide(event)
        if decision is not None:
            return decision
        return OutputDecision(
            should_tts=False,
            action_name=None,
            reply_suggest="",
            tags=["noop"],
            reason="No rule matched; keep the event for future AI handling.",
        )
