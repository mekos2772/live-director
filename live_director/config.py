from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
STORAGE_DIR = ROOT_DIR / "storage"


@dataclass(slots=True)
class AppConfig:
    vtube_ws_url: str = "ws://localhost:8001"
    plugin_name: str = "Live Director"
    plugin_developer: str = "14408"
    action_profile_dir: Path = DATA_DIR / "action_profiles"
    token_path: Path = STORAGE_DIR / "vts_token.json"
    db_path: Path = STORAGE_DIR / "live_director.db"
    ndjson_dir: Path = STORAGE_DIR / "ndjson"
    settings_path: Path = STORAGE_DIR / "settings.json"
    presets_path: Path = STORAGE_DIR / "presets.json"
    api_host: str = os.getenv("LIVE_DIRECTOR_API_HOST", "127.0.0.1")
    api_port: int = int(os.getenv("LIVE_DIRECTOR_API_PORT", "8787"))
    mode: str = os.getenv("LIVE_DIRECTOR_MODE", "assist")
    ai_enabled: bool = os.getenv("LIVE_DIRECTOR_AI_ENABLED", "1") != "0"
    ai_provider: str = os.getenv("LIVE_DIRECTOR_AI_PROVIDER", "mock")
    ai_model: str = os.getenv("LIVE_DIRECTOR_AI_MODEL", "gpt-4.1-mini")
    ai_base_url: str = os.getenv("LIVE_DIRECTOR_AI_BASE_URL", "https://api.openai.com/v1")
    ai_api_key: str = os.getenv("LIVE_DIRECTOR_AI_API_KEY", "")
    ai_temperature: float = float(os.getenv("LIVE_DIRECTOR_AI_TEMPERATURE", "0.3"))
    ai_max_tokens: int = int(os.getenv("LIVE_DIRECTOR_AI_MAX_TOKENS", "256"))
    ai_persona: str = os.getenv("LIVE_DIRECTOR_AI_PERSONA", "")
    ai_rpm_limit: int = int(os.getenv("LIVE_DIRECTOR_AI_RPM_LIMIT", "30"))
    ai_race_delay_seconds: float = float(os.getenv("LIVE_DIRECTOR_AI_RACE_DELAY", "3.0"))


def ensure_app_dirs() -> None:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
