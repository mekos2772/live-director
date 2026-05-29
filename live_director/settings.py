from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path


@dataclass(slots=True)
class RuntimeSettings:
    active_profile_id: str = ""
    ai_provider: str = "mock"
    ai_model: str = "gpt-4.1-mini"
    ai_base_url: str = "https://api.openai.com/v1"
    ai_api_key: str = ""
    ai_enabled: bool = True
    ai_temperature: float = 0.3
    ai_max_tokens: int = 256
    ai_persona: str = (
        "你是一个二次元虚拟主播（VTuber）,在抖音直播间和观众闲聊、互动、玩梗、卖萌,"
        "不是带货主播也不做商品讲解。性格温柔活泼,偶尔撒娇吐槽,但不谄媚。"
        "说话自然成段,1-3 句口语化回应,既不要冷淡地一句带过,也不要长篇大论;"
        "收到礼物会用对方昵称真诚地感谢;气氛冷场时主动找话题或抛个梗;"
        "尽量带称呼和情绪,像真人 VTuber 一样有温度;不要复读观众的话。"
    )
    ai_rpm_limit: int = 30
    ai_race_delay_seconds: float = 3.0
    tts_provider: str = "windows_speech"
    tts_voice: str = "Microsoft Huihui Desktop"
    tts_rate: int = 0
    tts_volume: int = 100
    tts_base_url: str = ""
    tts_api_key: str = ""
    tts_model: str = ""
    vtube_ws_url: str = "ws://localhost:8001"
    idle_enabled: bool = False                # idle talk loop: auto-speak when quiet
    idle_motion_enabled: bool = True          # idle motion driver: head sway / blink / fidget
    idle_interval_seconds: int = 90
    idle_min_quiet_seconds: int = 30
    dispatch_mode: str = "parallel"  # parallel | action_first | tts_first
    netease_api_url: str = ""  # NeteaseCloudMusicApi base url, 空则禁用远程点歌
    music_dir: str = "music"   # 本地歌曲目录（点歌 fallback）


class RuntimeSettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> RuntimeSettings:
        if not self.path.exists():
            settings = RuntimeSettings()
            self.save(settings)
            return settings
        raw = self.path.read_text(encoding="utf-8").strip()
        if not raw:
            settings = RuntimeSettings()
            self.save(settings)
            return settings
        data = json.loads(raw)
        allowed = {f.name for f in fields(RuntimeSettings)}
        filtered = {k: v for k, v in data.items() if k in allowed}
        return RuntimeSettings(**filtered)

    def save(self, settings: RuntimeSettings) -> None:
        self.path.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")
