from __future__ import annotations

from pydantic import BaseModel, Field


class DycastUser(BaseModel):
    id: str | None = None
    name: str | None = None
    avatar: str | None = None
    gender: int | None = None


class DycastGift(BaseModel):
    id: str | None = None
    name: str | None = None
    price: int | None = None
    type: int | None = None
    desc: str | None = None
    icon: str | None = None
    count: int | str | None = None
    repeatEnd: int | None = None


class DycastRoom(BaseModel):
    audienceCount: int | str | None = None
    likeCount: int | str | None = None
    followCount: int | str | None = None
    totalUserCount: int | str | None = None
    status: int | None = None


class DycastMessage(BaseModel):
    id: str | None = None
    method: str | None = None
    user: DycastUser | None = None
    toUser: DycastUser | None = None
    gift: DycastGift | None = None
    content: str | None = None
    room: DycastRoom | None = None
    rank: list[dict] = Field(default_factory=list)
