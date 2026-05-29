from __future__ import annotations

from dataclasses import dataclass, field


EVENT_TYPES = (
    "comment",
    "gift",
    "like",
    "follow",
    "member_join",
)


@dataclass(slots=True)
class LiveEvent:
    event_type: str
    platform: str = "douyin"
    user_id: str = ""
    nickname: str = ""
    content: str = ""
    room_id: str = ""
    gift_name: str = ""
    gift_count: int = 0
    metadata: dict[str, object] = field(default_factory=dict)

    def validate(self) -> None:
        if self.event_type not in EVENT_TYPES:
            raise ValueError(f"Unsupported event type '{self.event_type}'")
        if self.gift_count < 0:
            raise ValueError("gift_count must not be negative")
