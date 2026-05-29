from __future__ import annotations

import asyncio
import random
from collections import OrderedDict

from live_director.api.settings import SettingsRequest
from live_director.config import AppConfig, ROOT_DIR
from live_director.domain.actions import ActionIntent
from live_director.domain.decisions import OutputDecision
from live_director.domain.events import LiveEvent
from live_director.domain.tts import TTSRequest
from live_director.integrations.dycast.models import DycastMessage
from live_director.integrations.dycast.normalizer import DycastNormalizer
from live_director.integrations.vtube.auth import ensure_authenticated
from live_director.integrations.vtube.client import VTubeStudioClient, VTubeStudioError
from live_director.integrations.vtube.hotkeys import (
    get_api_state,
    get_current_model,
    list_hotkeys,
    trigger_hotkey,
)
from live_director.integrations.vtube.lipsync import LipSyncDriver
from live_director.integrations.vtube.expression import ExpressionDriver
from live_director.integrations.vtube.motion import MotionDriver, supports as motion_supports, duration_seconds as motion_duration, FIDGET_ACTIONS, FIDGET_ACTIONS_TALKING
from live_director.integrations.vtube.idle import IdleBreathDriver
from live_director.services.action_arbiter import ActionArbiter
from live_director.services.action_profiles import ActionProfileStore
from live_director.services.decision_service import DecisionService
from live_director.services.jukebox import JukeboxService
from live_director.services.idle_loop import IdleLoop
from live_director.services.output_policy import OutputPolicy
from live_director.services.presets import PresetStore, BUILTIN_PRESETS
from live_director.services.rule_engine import RuleEngine
from live_director.services.runtime_state import RuntimeStateService
from live_director.services.tts_service import TTSService
from live_director.settings import RuntimeSettings, RuntimeSettingsStore
from live_director.storage.db import StorageService
from live_director.storage.writer import NDJSONWriter


IDLE_GREETINGS = (
    "大家好,我在这里陪大家",
    "欢迎刚来的朋友,坐下歇会儿",
    "有什么想看的可以打字告诉我",
    "在线的朋友说句话呗",
)

IDLE_SELF_TALK = (
    "今天聊点什么好呢",
    "随便聊聊也行,我都接得住",
    "弹幕区静悄悄的,不害羞嘛",
    "我在等你们的问题哦",
)

IDLE_ACTIONS = ("happy_wave", "nod")

# When triggering an action, also fire a matching expression for visual richness.
# Maps action_name → emotion key understood by ExpressionDriver.
ACTION_EMOTION_PAIRS: dict[str, str] = {
    "heart": "excited",      # xinxinyan (心心眼)
    "happy_wave": "excited", # xinxinyan
    "thank_gift": "shy",     # haixiu (害羞)
    "surprised": "focused",  # heihua (黑化, 用于强反应)
    "thinking": "focused",   # heihua
}


class LiveDirectorController:
    def __init__(
        self,
        config: AppConfig | None = None,
        tts_service: TTSService | None = None,
        arbiter: ActionArbiter | None = None,
        rule_engine: RuleEngine | None = None,
        decision_service: DecisionService | None = None,
        runtime_state: RuntimeStateService | None = None,
        storage: StorageService | None = None,
        ndjson_writer: NDJSONWriter | None = None,
        settings_store: RuntimeSettingsStore | None = None,
    ) -> None:
        self.config = config or AppConfig()
        self.tts_service = tts_service or TTSService()
        self.arbiter = arbiter or ActionArbiter()
        self.rule_engine = rule_engine or RuleEngine()
        self.runtime_state = runtime_state or RuntimeStateService(mode=self.config.mode)
        self.dycast_normalizer = DycastNormalizer()
        self.profile_store = ActionProfileStore(self.config.action_profile_dir)
        self.storage = storage or StorageService(self.config.db_path)
        self.ndjson = ndjson_writer or NDJSONWriter(self.config.ndjson_dir)
        self.settings_store = settings_store or RuntimeSettingsStore(self.config.settings_path)
        self.preset_store = PresetStore(self.config.presets_path)
        self.preset_store.seed_defaults(BUILTIN_PRESETS)
        self.settings = self.settings_store.load()
        self._apply_settings_to_config(self.settings)
        self.decision_service = self._build_decision_service(decision_service)
        self.storage.start_session(mode=self.config.mode)
        self.output_policy = OutputPolicy()
        self._idle_loop = IdleLoop(self.tick_idle, lambda: self.settings.idle_interval_seconds)
        self._lipsync_driver: LipSyncDriver | None = None
        self._expression_driver: ExpressionDriver | None = None
        self._motion_driver: MotionDriver | None = None
        self._idle_driver: IdleBreathDriver | None = None
        self.jukebox = JukeboxService(
            netease_api_url=self.settings.netease_api_url,
            music_dir=self.settings.music_dir,
        )
        self._extra_hotkeys_cache: list[str] = []
        self._extra_hotkeys_model_id: str = ""
        self._dycast_seen_ids: OrderedDict[str, None] = OrderedDict()
        self._dycast_dedup_capacity = 2048
        self._dispatch_lock: asyncio.Lock | None = None

    def _apply_settings_to_config(self, settings: RuntimeSettings) -> None:
        self.config.ai_provider = settings.ai_provider
        self.config.ai_model = settings.ai_model
        self.config.ai_base_url = settings.ai_base_url
        self.config.ai_api_key = settings.ai_api_key
        self.config.ai_enabled = settings.ai_enabled
        self.config.ai_temperature = settings.ai_temperature
        self.config.ai_max_tokens = settings.ai_max_tokens
        self.config.ai_persona = settings.ai_persona
        self.config.ai_rpm_limit = settings.ai_rpm_limit
        self.config.ai_race_delay_seconds = settings.ai_race_delay_seconds
        if settings.vtube_ws_url:
            self.config.vtube_ws_url = settings.vtube_ws_url

    def _build_decision_service(self, decision_service: DecisionService | None = None) -> DecisionService:
        if decision_service is not None:
            return decision_service
        return DecisionService(self.config, rule_engine=self.rule_engine)

    def _ensure_lipsync(self) -> None:
        if self._lipsync_driver is not None:
            return
        driver = LipSyncDriver(self.config)
        try:
            driver.start()
        except Exception:
            return
        self._lipsync_driver = driver
        melo = getattr(self.tts_service, "melo_provider", None)
        if melo is not None and hasattr(melo, "set_lipsync"):
            melo.set_lipsync(driver)

    def _ensure_expression(self) -> ExpressionDriver | None:
        if self._expression_driver is not None:
            return self._expression_driver
        driver = ExpressionDriver(self.config)
        try:
            driver.start()
        except Exception:
            return None
        self._expression_driver = driver
        return driver

    def _ensure_motion(self) -> MotionDriver | None:
        if self._motion_driver is not None:
            return self._motion_driver
        driver = MotionDriver(self.config)
        try:
            driver.start()
        except Exception:
            return None
        self._motion_driver = driver
        return driver

    def _ensure_idle_breath(self) -> IdleBreathDriver | None:
        if self._idle_driver is not None:
            self._idle_driver.start()
            self._idle_driver.set_fidget_callback(self._maybe_fidget)
            return self._idle_driver
        driver = IdleBreathDriver(self.config)
        try:
            driver.start()
        except Exception:
            return None
        driver.set_fidget_callback(self._maybe_fidget)
        self._idle_driver = driver
        return driver

    def _maybe_fidget(self) -> bool:
        """Idle driver asks if it can fire a small fidget right now.

        Quiet time = pure left/right sway (idle owns FaceAngleX), no fidget.
        Talking time = subtle Y-only fidgets layered on the sway.
        """
        import random
        state = self.runtime_state.state
        # During TTS, allow only the Y-axis "talking" subset (sway owns X).
        if getattr(state, "tts_busy", False):
            driver = self._ensure_motion()
            if driver is None:
                return False
            return driver.trigger(random.choice(FIDGET_ACTIONS_TALKING))
        # Quiet time: don't fidget — let the sway speak.
        return False

    def _stop_idle_breath(self) -> None:
        if self._idle_driver is not None:
            try:
                self._idle_driver.stop()
            except Exception:
                pass

    async def _get_extra_hotkeys(self) -> list[str]:
        client = VTubeStudioClient(self.config.vtube_ws_url)
        try:
            await client.connect()
            await ensure_authenticated(client, self.config)
            model = await get_current_model(client)
            model_id = model.get("modelID", "")
            if model_id and model_id == self._extra_hotkeys_model_id and self._extra_hotkeys_cache:
                return self._extra_hotkeys_cache
            hotkeys = await list_hotkeys(client)
            names = [h.get("name", "").strip() for h in hotkeys if h.get("name", "").strip()]
            self._extra_hotkeys_cache = names
            self._extra_hotkeys_model_id = model_id
            return names
        except Exception:
            return self._extra_hotkeys_cache
        finally:
            try:
                await client.close()
            except Exception:
                pass

    async def trigger_extra_hotkey(self, name: str) -> dict:
        """Fire a hotkey by display name (AI-picked extra_action)."""
        if not name:
            return {"ok": False, "error": "empty extra_action"}
        client = VTubeStudioClient(self.config.vtube_ws_url)
        try:
            await client.connect()
            await ensure_authenticated(client, self.config)
            hotkeys = await list_hotkeys(client)
            match = next((h for h in hotkeys if h.get("name", "").strip() == name.strip()), None)
            if match is None:
                return {"ok": False, "error": f"no hotkey named {name!r}", "name": name}
            result = await trigger_hotkey(client, match["hotkeyID"])
            return {"ok": True, "name": name, "hotkey_id": match["hotkeyID"], "result": result}
        except VTubeStudioError as exc:
            return {"ok": False, "error": str(exc), "name": name}
        finally:
            try:
                await client.close()
            except Exception:
                pass

    def shutdown_lipsync(self) -> None:
        if self._lipsync_driver is not None:
            try:
                self._lipsync_driver.shutdown()
            except Exception:
                pass
            self._lipsync_driver = None
        if self._expression_driver is not None:
            try:
                self._expression_driver.shutdown()
            except Exception:
                pass
            self._expression_driver = None
        if self._motion_driver is not None:
            try:
                self._motion_driver.shutdown()
            except Exception:
                pass
            self._motion_driver = None
        if self._idle_driver is not None:
            try:
                self._idle_driver.shutdown()
            except Exception:
                pass
            self._idle_driver = None
        if self.jukebox is not None:
            try:
                self.jukebox.shutdown()
            except Exception:
                pass

    def runtime_config(self) -> dict[str, object]:
        return {
            "project_root": str(ROOT_DIR),
            "version_flavor": "new_version",
            "api_host": self.config.api_host,
            "api_port": self.config.api_port,
            "vtube_ws_url": self.settings.vtube_ws_url or self.config.vtube_ws_url,
            "mode": self.runtime_state.state.mode,
            "active_profile_id": self.settings.active_profile_id,
            "ai_enabled": self.settings.ai_enabled,
            "ai_provider": self.settings.ai_provider,
            "ai_model": self.settings.ai_model,
            "ai_base_url": self.settings.ai_base_url,
            "ai_temperature": self.settings.ai_temperature,
            "ai_max_tokens": self.settings.ai_max_tokens,
            "action_profile_dir": str(self.config.action_profile_dir),
            "tts_provider": self.settings.tts_provider,
            "tts_voice": self.settings.tts_voice,
            "tts_rate": self.settings.tts_rate,
            "tts_volume": self.settings.tts_volume,
            "tts_base_url": self.settings.tts_base_url,
            "tts_model": self.settings.tts_model,
        }

    def get_settings(self) -> dict[str, object]:
        return {
            "active_profile_id": self.settings.active_profile_id,
            "ai_provider": self.settings.ai_provider,
            "ai_model": self.settings.ai_model,
            "ai_base_url": self.settings.ai_base_url,
            "ai_api_key": self.settings.ai_api_key,
            "ai_enabled": self.settings.ai_enabled,
            "ai_temperature": self.settings.ai_temperature,
            "ai_max_tokens": self.settings.ai_max_tokens,
            "ai_persona": self.settings.ai_persona,
            "ai_rpm_limit": self.settings.ai_rpm_limit,
            "ai_race_delay_seconds": self.settings.ai_race_delay_seconds,
            "tts_provider": self.settings.tts_provider,
            "tts_voice": self.settings.tts_voice,
            "tts_rate": self.settings.tts_rate,
            "tts_volume": self.settings.tts_volume,
            "tts_base_url": self.settings.tts_base_url,
            "tts_api_key": self.settings.tts_api_key,
            "tts_model": self.settings.tts_model,
            "vtube_ws_url": self.settings.vtube_ws_url,
            "idle_enabled": self.settings.idle_enabled,
            "idle_motion_enabled": self.settings.idle_motion_enabled,
            "idle_interval_seconds": self.settings.idle_interval_seconds,
            "idle_min_quiet_seconds": self.settings.idle_min_quiet_seconds,
            "dispatch_mode": self.settings.dispatch_mode,
            "netease_api_url": self.settings.netease_api_url,
            "music_dir": self.settings.music_dir,
        }

    def update_settings(self, settings_payload: dict[str, object]) -> dict[str, object]:
        current = self.settings
        validated = SettingsRequest.model_validate(settings_payload)
        validated_payload = validated.model_dump()
        if validated_payload.pop("clear_ai_api_key", False):
            validated_payload["ai_api_key"] = ""
        elif not validated_payload.get("ai_api_key"):
            validated_payload["ai_api_key"] = current.ai_api_key
        if validated_payload.pop("clear_tts_api_key", False):
            validated_payload["tts_api_key"] = ""
        elif not validated_payload.get("tts_api_key"):
            validated_payload["tts_api_key"] = current.tts_api_key
        self.settings = RuntimeSettings(**validated_payload)
        self.settings_store.save(self.settings)
        self._apply_settings_to_config(self.settings)
        self.decision_service = self._build_decision_service()
        if self.jukebox is not None:
            self.jukebox.configure(self.settings.netease_api_url, self.settings.music_dir)
        self._reconcile_idle(
            prev_talk=current.idle_enabled,
            prev_motion=current.idle_motion_enabled,
        )
        return self.get_settings()

    def _reconcile_idle(self, *, prev_talk: bool, prev_motion: bool) -> None:
        # idle talk loop (auto-speak when quiet)
        if self.settings.idle_enabled and not prev_talk:
            self._idle_loop.start()
        elif not self.settings.idle_enabled and prev_talk:
            import asyncio
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._idle_loop.stop())
            except RuntimeError:
                pass
        # idle motion driver (head sway / blink / fidget)
        if self.settings.idle_motion_enabled and not prev_motion:
            self._ensure_idle_breath()
        elif not self.settings.idle_motion_enabled and prev_motion:
            self._stop_idle_breath()

    def state_snapshot(self) -> dict[str, object]:
        return self.runtime_state.snapshot()

    def set_mode(self, mode: str) -> dict[str, object]:
        return self.runtime_state.set_mode(mode)

    def _output_allowed(
        self,
        tts_text: str | None,
        action_name: str | None,
        *,
        tags: list[str] | None = None,
        event_type: str | None = None,
    ) -> tuple[bool, str]:
        decision = self.output_policy.decide(
            self.runtime_state.state.mode,
            tts_text,
            action_name,
            tags=tags,
            event_type=event_type,
        )
        return decision.allowed, decision.reason

    def reload_profiles(self) -> dict[str, object]:
        self.profile_store = ActionProfileStore(self.config.action_profile_dir)
        return {
            "reloaded": True,
            "action_profile_dir": str(self.config.action_profile_dir),
        }

    def list_profiles(self) -> dict[str, object]:
        return {
            "profiles": self.profile_store.list_profiles(),
            "active_profile_id": self.settings.active_profile_id,
        }

    def set_active_profile(self, profile_id: str) -> dict[str, object]:
        if profile_id:
            self.profile_store.load_by_id(profile_id)
        self.settings.active_profile_id = profile_id
        self.settings_store.save(self.settings)
        return self.list_profiles()

    def recent_activity(self, limit: int = 30) -> dict[str, object]:
        events = self.storage.recent_events(limit)
        decisions = self.storage.recent_decisions(limit)
        outputs = self.storage.recent_outputs(limit)
        return {
            "events": events,
            "decisions": decisions,
            "outputs": outputs,
            "summary": {
                "event_count": len(events),
                "decision_count": len(decisions),
                "output_count": len(outputs),
            },
        }

    def report_collector_status(self, running: bool, pid: int = 0) -> dict[str, object]:
        self.runtime_state.update_collector_status(running, pid)
        return {"ok": True, "collector_status": self.runtime_state.state.collector_status}

    def report_source_status(self, running: bool, pid: int = 0) -> dict[str, object]:
        self.runtime_state.update_source_status(running, pid)
        return {"ok": True, "source_status": self.runtime_state.state.source_status}

    async def _connect_vtube(self) -> VTubeStudioClient:
        client = VTubeStudioClient(self.config.vtube_ws_url)
        await client.connect()
        return client

    @staticmethod
    def _binding_payload(binding) -> dict:
        return {
            "hotkey_id": binding.hotkey_id,
            "hotkey_name": binding.hotkey_name,
            "hotkey_type": binding.hotkey_type,
            "file": binding.file,
            "tags": binding.tags,
        }

    def _profile_payload(self, profile) -> dict:
        return {
            "profile_name": profile.profile_name,
            "model_name": profile.model_name,
            "model_id": profile.model_id,
            "actions": {
                action_name: self._binding_payload(binding)
                for action_name, binding in profile.actions.items()
            },
        }

    def _resolve_profile(self, model_id: str):
        if self.settings.active_profile_id:
            return self.profile_store.load_by_id(self.settings.active_profile_id)
        return self.profile_store.load_for_model(model_id)

    def _normalize_output_settings(
        self,
        voice: str | None,
        rate: int,
        volume: int,
    ) -> tuple[str | None, int, int]:
        if voice is None:
            voice = self.settings.tts_voice
        if rate == 0:
            rate = self.settings.tts_rate
        if volume == 100:
            volume = self.settings.tts_volume
        return voice, rate, volume

    def _event_payload(self, event: LiveEvent) -> dict[str, object]:
        return {
            "event_type": event.event_type,
            "platform": event.platform,
            "user_id": event.user_id,
            "nickname": event.nickname,
            "content": event.content,
            "room_id": event.room_id,
            "gift_name": event.gift_name,
            "gift_count": event.gift_count,
            "metadata": event.metadata,
        }

    def _persist_event_and_decision(self, event: LiveEvent, decision: OutputDecision) -> tuple[dict[str, object], dict[str, object], int]:
        self.runtime_state.record_event(event)
        self.runtime_state.record_decision(decision)
        event_dict = self._event_payload(event)
        decision_dict = decision.as_dict()
        event_id = self.storage.save_event(event_dict)
        decision_id = self.storage.save_decision(event_id, decision_dict)
        self.ndjson.write_event(event_dict)
        self.ndjson.write_decision(decision_dict)
        return event_dict, decision_dict, decision_id

    async def _execute_decision(
        self,
        decision_id: int,
        event: LiveEvent,
        decision: OutputDecision,
        voice: str | None,
        rate: int,
        volume: int,
    ) -> dict[str, object]:
        return await self.dispatch_output(
            decision_id=decision_id,
            tts_text=decision.tts_text if decision.should_tts else None,
            voice=voice,
            rate=rate,
            volume=volume,
            action_name=decision.action_name,
            action_reason=decision.action_reason or decision.reason,
            tags=decision.tags,
            event_type=event.event_type,
            intensity=decision.intensity,
            emotion=decision.emotion,
            extra_action=decision.extra_action,
        )

    def _apply_jukebox_decision(self, event: LiveEvent, decision: OutputDecision) -> dict | None:
        if not decision.music_request:
            return None
        if (self.runtime_state.state.mode or "").lower() == "silent":
            decision.tags = [*decision.tags, "jukebox:suppressed:silent"]
            return {"ok": False, "reason": "mode=silent", "suppressed": True}
        jukebox_result = self.jukebox.enqueue(
            user_id=event.user_id or "anon",
            query=decision.music_request,
            nickname=event.nickname or "",
        )
        if not jukebox_result.get("ok"):
            reason = jukebox_result.get("reason", "unknown")
            if reason == "cooldown":
                decision.tts_text = "别急别急，你刚才才点过~ 让其他朋友也点一下嘛"
            elif reason == "queue_full":
                decision.tts_text = "队列满啦，等会儿再点哦"
            elif reason == "user_quota":
                decision.tts_text = "你已经在队里有两首啦，先等等"
            elif reason == "resolve_failed":
                decision.tts_text = f"找不到这首歌呢，换一个？"
            else:
                decision.tts_text = "点歌好像出了点问题，等下再试"
            decision.emotion = "neutral"
            decision.intensity = 0.4
        decision.tags = [*decision.tags, f"jukebox:{jukebox_result.get('reason') or 'ok'}"]
        return jukebox_result

    def _active_profile_prompt_context(self) -> dict[str, object] | None:
        profile_id = (self.settings.active_profile_id or "").strip()
        if not profile_id:
            return None
        try:
            profile = self.profile_store.load_by_id(profile_id)
        except Exception:
            return None
        return {
            "profile_id": profile_id,
            "profile_name": profile.profile_name,
            "model_name": profile.model_name,
            "model_id": profile.model_id,
            "available_actions": sorted(profile.actions.keys()),
        }

    async def _enrich_event_metadata(self, event: LiveEvent) -> LiveEvent:
        metadata = dict(event.metadata or {})
        metadata["runtime"] = {
            "mode": self.runtime_state.state.mode,
        }

        if event.user_id:
            viewer = self.storage.get_viewer(event.user_id, event.platform or "douyin")
            if viewer:
                metadata["viewer"] = viewer

        extras = await self._get_extra_hotkeys()
        if extras:
            metadata["extras"] = extras

        active_profile = self._active_profile_prompt_context()
        if active_profile is not None:
            metadata["active_profile"] = active_profile

        event.metadata = metadata
        return event

    async def vtube_state(self) -> dict:
        client = await self._connect_vtube()
        try:
            api_state = await get_api_state(client)
            self.runtime_state.update_vtube_status(True)
            return api_state
        except Exception:
            self.runtime_state.update_vtube_status(False)
            raise
        finally:
            await client.close()

    async def vtube_hotkeys(self) -> dict:
        client = await self._connect_vtube()
        try:
            api_state = await get_api_state(client)
            self.runtime_state.update_vtube_status(True)
            await ensure_authenticated(client, self.config)
            model = await get_current_model(client)
            hotkeys = await list_hotkeys(client)
            profile = self._resolve_profile(model["modelID"])
            return {
                "api_state": api_state,
                "model": model,
                "hotkeys": hotkeys,
                "loaded_profile": self._profile_payload(profile),
            }
        except Exception:
            self.runtime_state.update_vtube_status(False)
            raise
        finally:
            await client.close()

    def _trigger_paired_expression(self, action_name: str, intensity: float | None = None) -> str | None:
        paired_emotion = ACTION_EMOTION_PAIRS.get(action_name)
        if not paired_emotion:
            return None
        expr = self._ensure_expression()
        if expr is None:
            return None
        expr.trigger(paired_emotion, intensity if intensity is not None else 0.5)
        return paired_emotion

    def _procedural_motion_payload(self, action_name: str, intensity: float | None = None) -> dict | None:
        if not motion_supports(action_name):
            return None
        driver = self._ensure_motion()
        if driver is None or not driver.trigger(action_name):
            return None
        paired_emotion = self._trigger_paired_expression(action_name, intensity)
        return {
            "approved": True,
            "action": action_name,
            "binding": None,
            "result": {"source": "procedural_motion", "paired_expression": paired_emotion},
        }

    def _with_vtube_context(self, payload: dict[str, object], *, api_state: dict, model_id: str, profile_name: str = "") -> dict[str, object]:
        return {
            **payload,
            "api_state": api_state,
            "model_id": model_id,
            "profile_name": profile_name,
        }

    async def trigger_action(self, action_name: str, reason: str = "manual", intensity: float | None = None) -> dict:
        approved = self.arbiter.approve(
            ActionIntent(name=action_name, source="manual", reason=reason, intensity=intensity)
        )
        if approved is None:
            blocked = {
                "approved": False,
                "blocked": True,
                "action": action_name,
                "reason": "cooldown",
            }
            self.runtime_state.record_action_result(action_name, blocked)
            return blocked

        payload = self._procedural_motion_payload(approved.name, intensity)
        if payload is not None:
            self.runtime_state.record_action_result(approved.name, payload)
            return payload

        client = await self._connect_vtube()
        try:
            api_state = await get_api_state(client)
            self.runtime_state.update_vtube_status(True)
            await ensure_authenticated(client, self.config)
            model = await get_current_model(client)
            try:
                profile = self._resolve_profile(model["modelID"])
                binding = profile.actions.get(approved.name)
            except Exception:
                profile = None
                binding = None

            if binding is None:
                payload = self._procedural_motion_payload(approved.name, intensity)
                if payload is not None:
                    payload = self._with_vtube_context(
                        payload,
                        api_state=api_state,
                        model_id=model["modelID"],
                        profile_name=profile.profile_name if profile else "",
                    )
                    self.runtime_state.record_action_result(approved.name, payload)
                    return payload
                raise VTubeStudioError(
                    f"Action '{approved.name}' has no hotkey binding and no procedural motion"
                )

            result = await trigger_hotkey(client, binding.hotkey_id)
            payload = {
                "approved": True,
                "api_state": api_state,
                "model_id": model["modelID"],
                "profile_name": profile.profile_name,
                "action": approved.name,
                "binding": self._binding_payload(binding),
                "result": result,
            }
            self.runtime_state.record_action_result(approved.name, payload)
            return payload
        finally:
            await client.close()

    async def list_voices(self) -> dict:
        return {"voices": await self.tts_service.list_voices(self.settings.tts_provider, model=self.settings.tts_model)}

    async def speak(self, text: str, voice: str | None, rate: int, volume: int) -> dict:
        request = TTSRequest(text=text, voice=voice, rate=rate, volume=volume)
        self.runtime_state.mark_tts_start(text, voice, rate, volume)
        if self.settings.tts_provider == "melo_local":
            self._ensure_lipsync()
        await self.tts_service.speak(
            request,
            provider_name=self.settings.tts_provider,
            base_url=self.settings.tts_base_url,
            api_key=self.settings.tts_api_key,
            model=self.settings.tts_model,
        )
        payload = {
            "spoken": True,
            "provider": self.settings.tts_provider,
            "voice": voice,
            "rate": rate,
            "volume": volume,
            "text": text,
        }
        self.runtime_state.mark_tts_end(text, voice, rate, volume)
        return payload

    async def dispatch_output(
        self,
        decision_id: int = 0,
        tts_text: str | None = None,
        voice: str | None = None,
        rate: int = 0,
        volume: int = 100,
        action_name: str | None = None,
        action_reason: str = "output dispatch",
        tags: list[str] | None = None,
        event_type: str | None = None,
        intensity: float | None = None,
        emotion: str | None = None,
        extra_action: str | None = None,
    ) -> dict:
        allowed, suppression_reason = self._output_allowed(
            tts_text,
            action_name,
            tags=tags,
            event_type=event_type,
        )
        if not allowed:
            return {
                "suppressed": True,
                "mode": self.runtime_state.state.mode,
                "reason": suppression_reason,
                "requested": {
                    "tts_text": tts_text,
                    "voice": voice,
                    "rate": rate,
                    "volume": volume,
                    "action_name": action_name,
                    "action_reason": action_reason,
                    "tags": tags or [],
                    "event_type": event_type,
                },
            }
        return await self._dispatch_output(
            decision_id=decision_id,
            tts_text=tts_text,
            voice=voice,
            rate=rate,
            volume=volume,
            action_name=action_name,
            action_reason=action_reason,
            intensity=intensity,
            emotion=emotion,
            extra_action=extra_action,
        )

    async def _dispatch_output(
        self,
        decision_id: int = 0,
        tts_text: str | None = None,
        voice: str | None = None,
        rate: int = 0,
        volume: int = 100,
        action_name: str | None = None,
        action_reason: str = "output dispatch",
        intensity: float | None = None,
        emotion: str | None = None,
        extra_action: str | None = None,
    ) -> dict:
        # Lazy-init: asyncio.Lock 必须在有 running loop 时使用，这里第一次 await 前才创建
        if self._dispatch_lock is None:
            self._dispatch_lock = asyncio.Lock()
        async with self._dispatch_lock:
            return await self._dispatch_output_locked(
                decision_id=decision_id,
                tts_text=tts_text,
                voice=voice,
                rate=rate,
                volume=volume,
                action_name=action_name,
                action_reason=action_reason,
                intensity=intensity,
                emotion=emotion,
                extra_action=extra_action,
            )

    async def _dispatch_output_locked(
        self,
        decision_id: int = 0,
        tts_text: str | None = None,
        voice: str | None = None,
        rate: int = 0,
        volume: int = 100,
        action_name: str | None = None,
        action_reason: str = "output dispatch",
        intensity: float | None = None,
        emotion: str | None = None,
        extra_action: str | None = None,
    ) -> dict:
        response: dict[str, object] = {}
        ducked = False
        try:
            # 播歌期间不再丢掉 TTS — 改为合成 + 播放期间给 mixer 降音量 (ducking),
            # 让 AI 仍能正常营业回弹幕,背景音乐自动让位。
            if tts_text and self.jukebox.is_playing():
                self.jukebox.duck(0.25)
                ducked = True
                response["jukebox_ducked"] = True
            if emotion and emotion.lower() != "neutral":
                driver = self._ensure_expression()
                if driver is not None:
                    driver.trigger(emotion, intensity if intensity is not None else 0.5)
            if extra_action:
                try:
                    response["extra"] = await self.trigger_extra_hotkey(extra_action)
                except Exception as exc:
                    response["extra"] = {"ok": False, "error": str(exc), "name": extra_action}

            mode = (self.settings.dispatch_mode or "parallel").lower()

            async def _do_tts() -> None:
                if not tts_text:
                    return
                try:
                    tts_result = await self.speak(tts_text, voice, rate, volume)
                    response["tts"] = tts_result
                    if decision_id:
                        self.storage.save_output(decision_id, "tts", {
                            "text": tts_text, "voice": voice, "rate": rate, "volume": volume,
                            "result": tts_result,
                        })
                        self.ndjson.write_output({"type": "tts", "text": tts_text, "result": tts_result})
                except Exception as exc:
                    response["tts"] = {"ok": False, "error": str(exc), "type": "tts"}
                    self.runtime_state.record_error(str(exc))

            async def _do_action() -> None:
                if not action_name:
                    return
                try:
                    action_result = await self.trigger_action(action_name, action_reason, intensity=intensity)
                    response["action"] = action_result
                    if decision_id:
                        self.storage.save_output(decision_id, "action", {
                            "action_name": action_name, "result": action_result,
                        })
                        self.ndjson.write_output({"type": "action", "action_name": action_name, "result": action_result})
                except Exception as exc:
                    response["action"] = {"ok": False, "error": str(exc), "type": "action", "action_name": action_name}
                    self.runtime_state.record_error(str(exc))

            if mode == "action_first":
                await _do_action()
                # Procedural motions are fire-and-forget; sleep for their duration so the TTS
                # doesn't step on them. Hotkey-triggered actions return ~immediately, so the
                # sleep is harmless (no motion duration → 0).
                wait = motion_duration(action_name) if action_name else 0.0
                if wait > 0:
                    await asyncio.sleep(wait)
                await _do_tts()
            elif mode == "tts_first":
                await _do_tts()
                await _do_action()
            else:  # parallel (default) — for melo, speak() returns the moment synth
                   # finishes, audio plays in a background thread. Trigger action right
                   # after so voice + motion start within ~tens of ms of each other.
                await _do_tts()
                await _do_action()

            # melo 的 speak() 在合成完就 return，实际音频在 daemon thread 里。
            # 锁要等播完才能释放，否则下一段 TTS 进来 daemon 会排队 _play_lock，
            # 而 jukebox ducking 已经被错位放掉 → 这里统一等播完。
            if self.settings.tts_provider == "melo_local" and tts_text:
                try:
                    await asyncio.to_thread(self.tts_service.melo_provider.wait_until_idle)
                except Exception:
                    pass

            return response
        finally:
            if ducked:
                self.jukebox.unduck()

    async def process_event(
        self,
        event: LiveEvent,
        *,
        auto_execute: bool = True,
        voice: str | None = None,
        rate: int = 0,
        volume: int = 100,
    ) -> dict:
        voice, rate, volume = self._normalize_output_settings(voice, rate, volume)
        event = await self._enrich_event_metadata(event)
        decision = await self.decision_service.decide(event)
        jukebox_result = self._apply_jukebox_decision(event, decision)
        event_dict, decision_dict, decision_id = self._persist_event_and_decision(event, decision)

        result = {
            "event": event_dict,
            "decision": decision_dict,
            "executed": {},
            "mode": self.runtime_state.state.mode,
        }
        if auto_execute:
            result["executed"] = await self._execute_decision(
                decision_id,
                event,
                decision,
                voice,
                rate,
                volume,
            )
        if jukebox_result is not None:
            result["jukebox"] = jukebox_result
        return result

    async def process_dycast_message(
        self,
        message: DycastMessage,
        *,
        auto_execute: bool = True,
        voice: str | None = None,
        rate: int = 0,
        volume: int = 100,
    ) -> dict:
        # 同一条 message_id 已经处理过 → 直接 dedup，避免重连后服务器重发触发指令二次
        msg_id = (message.id or "").strip()
        if msg_id:
            if msg_id in self._dycast_seen_ids:
                self._dycast_seen_ids.move_to_end(msg_id)
                return {
                    "accepted": False,
                    "deduped": True,
                    "message_id": msg_id,
                    "method": message.method,
                }
            self._dycast_seen_ids[msg_id] = None
            while len(self._dycast_seen_ids) > self._dycast_dedup_capacity:
                self._dycast_seen_ids.popitem(last=False)

        event = self.dycast_normalizer.normalize(message)
        if event is None:
            return {
                "accepted": False,
                "reason": f"Unsupported dycast method: {message.method}",
                "raw_method": message.method,
            }

        result = await self.process_event(
            event,
            auto_execute=auto_execute,
            voice=voice,
            rate=rate,
            volume=volume,
        )
        result["dycast"] = {
            "method": message.method,
            "message_id": message.id,
        }
        self.runtime_state.record_dycast()
        self.runtime_state.record_relay_result(
            method=message.method or "unknown",
            success=True,
        )
        return result

    async def test_gift(self, nickname: str = "测试观众", gift_name: str = "小心心", gift_count: int = 1) -> dict:
        return await self.process_event(
            LiveEvent(
                event_type="gift",
                platform="douyin",
                nickname=nickname,
                gift_name=gift_name,
                gift_count=gift_count,
            ),
            auto_execute=True,
        )

    async def test_comment(self, nickname: str = "测试观众", content: str = "这个多少钱") -> dict:
        return await self.process_event(
            LiveEvent(
                event_type="comment",
                platform="douyin",
                nickname=nickname,
                content=content,
            ),
            auto_execute=True,
        )

    # ---- idle loop ----

    def _pick_idle_line(self) -> tuple[str, str]:
        pool = IDLE_GREETINGS if random.random() < 0.4 else IDLE_SELF_TALK
        return random.choice(pool), random.choice(IDLE_ACTIONS)

    async def tick_idle(self) -> dict:
        if self.runtime_state.state.mode == "silent":
            return {"triggered": False, "reason": "mode=silent"}
        quiet = self.runtime_state.state.seconds_since_last_output()
        if quiet < self.settings.idle_min_quiet_seconds:
            return {"triggered": False, "reason": "not_quiet_enough", "quiet_seconds": round(quiet, 1)}

        line, action = self._pick_idle_line()
        decision = OutputDecision(
            should_tts=True,
            tts_text=line,
            action_name=action,
            action_reason="idle prompt",
            emotion="curious",
            intensity=0.4,
            tags=["idle"],
            reason="idle loop tick",
        )
        self.runtime_state.record_decision(decision)

        executed = await self.dispatch_output(
            tts_text=line,
            voice=self.settings.tts_voice,
            rate=self.settings.tts_rate,
            volume=self.settings.tts_volume,
            action_name=action,
            action_reason="idle prompt",
            tags=["idle"],
            event_type="idle",
            intensity=0.4,
            emotion="curious",
        )
        return {"triggered": True, "line": line, "action": action, "executed": executed}

    def start_idle(self) -> dict:
        self._idle_loop.start()
        return {"running": self._idle_loop.running}

    async def stop_idle(self) -> dict:
        await self._idle_loop.stop()
        return {"running": self._idle_loop.running}

    def idle_status(self) -> dict:
        return {
            "enabled": self.settings.idle_enabled,
            "running": self._idle_loop.running,
            "interval_seconds": self.settings.idle_interval_seconds,
            "min_quiet_seconds": self.settings.idle_min_quiet_seconds,
            "seconds_since_last_output": round(
                self.runtime_state.state.seconds_since_last_output(), 1
            ),
        }
