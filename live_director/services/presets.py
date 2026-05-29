"""Settings presets: named bundles of full RuntimeSettings.

Storage: storage/presets.json
{
  "active": "<name or empty>",
  "presets": { "<name>": { ...settings... }, ... }
}
"""
from __future__ import annotations

import json
from dataclasses import asdict, fields
from pathlib import Path

from live_director.settings import RuntimeSettings


SECRET_FIELDS = {"ai_api_key", "tts_api_key"}


class PresetStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _read(self) -> dict:
        if not self.path.exists():
            return {"active": "", "presets": {}}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {"active": "", "presets": {}}

    def _write(self, data: dict) -> None:
        self.path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def list(self) -> dict:
        data = self._read()
        return {"active": data.get("active", ""), "names": sorted(data.get("presets", {}).keys())}

    def get(self, name: str) -> dict | None:
        return self._read().get("presets", {}).get(name)

    def save(self, name: str, settings_dict: dict) -> None:
        """Save (create or overwrite) a preset from a settings dict.
        Unknown keys are filtered out via RuntimeSettings fields."""
        allowed = {f.name for f in fields(RuntimeSettings)}
        filtered = {
            k: v for k, v in settings_dict.items()
            if k in allowed and k not in SECRET_FIELDS
        }
        data = self._read()
        data.setdefault("presets", {})[name] = filtered
        self._write(data)

    def delete(self, name: str) -> bool:
        data = self._read()
        presets = data.get("presets", {})
        if name not in presets:
            return False
        presets.pop(name)
        if data.get("active") == name:
            data["active"] = ""
        self._write(data)
        return True

    def set_active(self, name: str) -> None:
        data = self._read()
        if name and name not in data.get("presets", {}):
            raise KeyError(name)
        data["active"] = name
        self._write(data)

    def seed_defaults(self, defaults: dict[str, dict]) -> None:
        """Insert built-in presets if they don't already exist (don't overwrite)."""
        data = self._read()
        presets = data.setdefault("presets", {})
        changed = False
        for name, payload in defaults.items():
            if name not in presets:
                allowed = {f.name for f in fields(RuntimeSettings)}
                presets[name] = {k: v for k, v in payload.items() if k in allowed}
                changed = True
        if changed:
            self._write(data)


# --- Built-in defaults --------------------------------------------------------

# Preset A: SiliconFlow free tier with DeepSeek race + Melo local Chinese TTS.
PRESET_A_SILICONFLOW: dict = {
    "ai_provider": "openai_compatible",
    "ai_model": "deepseek-ai/DeepSeek-V3,deepseek-ai/DeepSeek-V3.2,deepseek-ai/DeepSeek-V4-Flash",
    "ai_base_url": "https://api.siliconflow.cn/v1",
    "ai_enabled": True,
    "ai_temperature": 0.3,
    "ai_max_tokens": 256,
    "ai_persona": (
        "你是一个二次元虚拟主播(VTuber),在抖音直播间和观众闲聊、互动、玩梗、卖萌,"
        "不是带货主播也不做商品讲解。性格温柔活泼,偶尔撒娇吐槽,但不谄媚。"
        "说话自然成段,1-3 句口语化回应,既不要冷淡地一句带过,也不要长篇大论;"
        "收到礼物会用对方昵称真诚地感谢;气氛冷场时主动找话题或抛个梗;"
        "尽量带称呼和情绪,像真人 VTuber 一样有温度;不要复读观众的话。"
    ),
    "ai_rpm_limit": 30,
    "ai_race_delay_seconds": 3.0,
    "tts_provider": "melo_local",
    "tts_voice": "ZH",
    "tts_rate": 0,
    "tts_volume": 100,
    "tts_model": "ZH",
    "vtube_ws_url": "ws://localhost:8001",
    "idle_enabled": False,
    "idle_motion_enabled": True,
    "idle_interval_seconds": 90,
    "idle_min_quiet_seconds": 30,
    "dispatch_mode": "parallel",
}

BUILTIN_PRESETS: dict[str, dict] = {
    "硅基免费 (Melo 中文)": PRESET_A_SILICONFLOW,
}
