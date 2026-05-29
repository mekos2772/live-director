from __future__ import annotations

from pydantic import BaseModel, Field


class SpeakRequest(BaseModel):
    text: str
    voice: str | None = None
    rate: int = Field(default=0, ge=-10, le=10)
    volume: int = Field(default=100, ge=0, le=100)


class ActionTriggerRequest(BaseModel):
    action_name: str
    reason: str = "api request"


class OutputRequest(BaseModel):
    tts_text: str | None = None
    voice: str | None = None
    rate: int = Field(default=0, ge=-10, le=10)
    volume: int = Field(default=100, ge=0, le=100)
    action_name: str | None = None
    action_reason: str = "api output request"
    emotion: str | None = None
    extra_action: str | None = None


class ModeRequest(BaseModel):
    mode: str


class TestGiftRequest(BaseModel):
    nickname: str = "测试观众"
    gift_name: str = "小心心"
    gift_count: int = Field(default=1, ge=0)


class CollectorStatusRequest(BaseModel):
    running: bool = False
    pid: int = 0


class SourceStatusRequest(BaseModel):
    running: bool = False
    pid: int = 0


class ActiveProfileRequest(BaseModel):
    profile_id: str = ""


class TestCommentRequest(BaseModel):
    nickname: str = "测试观众"
    content: str = "这个多少钱"


class IdleToggleRequest(BaseModel):
    enabled: bool
