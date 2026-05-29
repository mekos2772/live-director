from __future__ import annotations

from pydantic import BaseModel, Field


class SettingsRequest(BaseModel):
    active_profile_id: str = ""
    ai_provider: str = "mock"
    ai_model: str = "gpt-4.1-mini"
    ai_base_url: str = "https://api.openai.com/v1"
    ai_api_key: str = ""
    clear_ai_api_key: bool = False
    ai_enabled: bool = True
    ai_temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    ai_max_tokens: int = Field(default=256, ge=16, le=8192)
    ai_persona: str = ""
    ai_rpm_limit: int = Field(default=30, ge=1, le=600)
    ai_race_delay_seconds: float = Field(default=3.0, ge=0.0, le=30.0)
    tts_provider: str = "windows_speech"
    tts_voice: str = "Microsoft Huihui Desktop"
    tts_rate: int = Field(default=0, ge=-10, le=10)
    tts_volume: int = Field(default=100, ge=0, le=100)
    tts_base_url: str = ""
    tts_api_key: str = ""
    clear_tts_api_key: bool = False
    tts_model: str = ""
    vtube_ws_url: str = "ws://localhost:8001"
    idle_enabled: bool = False
    idle_motion_enabled: bool = True
    idle_interval_seconds: int = Field(default=90, ge=10, le=3600)
    idle_min_quiet_seconds: int = Field(default=30, ge=5, le=3600)
    dispatch_mode: str = "parallel"
    netease_api_url: str = ""
    music_dir: str = "music"
