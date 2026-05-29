from __future__ import annotations

from pydantic import BaseModel, Field


class EventRequest(BaseModel):
    event_type: str
    platform: str = "douyin"
    user_id: str = ""
    nickname: str = ""
    content: str = ""
    room_id: str = ""
    gift_name: str = ""
    gift_count: int = Field(default=0, ge=0)
    metadata: dict[str, object] = Field(default_factory=dict)
    auto_execute: bool = True
    voice: str | None = None
    rate: int = Field(default=0, ge=-10, le=10)
    volume: int = Field(default=100, ge=0, le=100)
