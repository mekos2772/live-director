from __future__ import annotations

from pydantic import BaseModel, Field

from live_director.integrations.dycast.models import DycastMessage


class DycastIngestRequest(BaseModel):
    auto_execute: bool = True
    voice: str | None = None
    rate: int = Field(default=0, ge=-10, le=10)
    volume: int = Field(default=100, ge=0, le=100)
    payload: DycastMessage
