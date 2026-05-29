from __future__ import annotations

import asyncio
import collections
import json
import logging
import time

import httpx
from pydantic import BaseModel, Field, ValidationError

from live_director.config import AppConfig
from live_director.domain.decisions import OutputDecision
from live_director.domain.events import LiveEvent

from .base import AIProvider

logger = logging.getLogger(__name__)

SYSTEM_PROMPT_HEADER = "你是抖音直播间的虚拟主播（VTuber），不是带货主播。你的工作是陪观众聊天、玩梗、互动、卖萌，让直播间有人气。"

SYSTEM_PROMPT_BODY = """每次只输出 JSON（无 markdown），字段如下：
should_tts(bool), tts_text(1~3句自然口语,30~80汉字), action_name, action_reason, emotion, intensity(0~1), reply_suggest, tags(list), reason, extra_action, music_request

action_name 取自: idle|nod|thinking|happy_wave|thank_gift|heart|surprised
emotion 取自: neutral|grateful|focused|encouraging|excited|curious|amused

extra_action 是当前模型自带的额外动作/表情，**只能从用户消息中"Available extras:"列表里精确选一个名字**，没合适的就用 null。
当标准 action_name 不能很好表达时，用 extra_action 补充（两者可同时出，extra 优先于 standard）。

**指令优先级**：观众如明确要求动作（如"比心/笑一个/卖萌/转一圈/猫耳/生气脸/摇头/眨眼"等），优先从 Available extras 里挑语义最贴的填 extra_action；找不到再退到 standard action_name。

**music_request 字段（点歌）**：
- 观众明确说"点歌 XXX""放 XXX"这种格式由前置规则处理，AI 看不到，不用管。
- 观众**模糊**表达想听歌时（如"放点轻音乐""换个 BGM""能放首治愈的吗""想听下雨天的歌""有没有适合学习的"），music_request 填**搜索关键词**(20字内)：
  - 提到具体歌手/曲名 → 直接抄："周杰伦 晴天"
  - 只说风格/情绪 → 给具体关键词："轻音乐 钢琴""下雨天 治愈""学习 lofi"
  - 完全猜不到 → 写 null，不强填
- 填了 music_request 时，tts_text 写一句"好嘞,给你来一首 XXX~"这种确认口播（点歌系统会自动入队搜歌；搜不到时系统会改口播）。
- 没人点歌时 music_request 永远为 null。

口吻要求：
- 像真人 VTuber，亲切、有梗、偶尔撒娇/吐槽/卖萌，但不油腻不谄媚
- 收到礼物 → should_tts=true, grateful, intensity≈0.8；用对方昵称真诚地谢一下，可以撒个娇
- 普通聊天 → 接话、反问、玩梗都行，别只回"你好呀"这种空话
- 老朋友（Viewer history 显示有多次互动）认出来打招呼，新朋友热情欢迎
- 绝不卖货、不报价、不引导购买；被问到价格就当玩笑带过
- tts_text 写成 1-3 句自然口语（30-80 汉字），带称呼带情绪能接话；不要书面语、不要一句话就结束、不要复读问题"""


def build_system_prompt(persona: str) -> str:
    parts = [SYSTEM_PROMPT_HEADER]
    persona = (persona or "").strip()
    if persona:
        parts.append(f"Persona:\n{persona}")
    parts.append(SYSTEM_PROMPT_BODY)
    return "\n\n".join(parts)


USER_PROMPT_TEMPLATE = """Event type: {event_type}
Platform: {platform}
User: {nickname}
Content: {content}
Gift: {gift_name} x{gift_count}
Viewer history: {viewer}
Available extras: {extras}
Additional info: {metadata}"""


def _build_event_line(label: str, value: str) -> str:
    return f"{label}: {value}"


class AIResponseSchema(BaseModel):
    should_tts: bool = False
    tts_text: str = ""
    action_name: str | None = None
    action_reason: str = ""
    emotion: str = "neutral"
    intensity: float = 0.5
    reply_suggest: str = ""
    tags: list[str] = Field(default_factory=list)
    reason: str = ""
    extra_action: str | None = None
    music_request: str | None = None


class _CallFailed(Exception):
    def __init__(self, model: str, detail: str) -> None:
        super().__init__(f"{model}: {detail}")
        self.model = model
        self.detail = detail


class _RPMLimiter:
    """Sliding-window per-minute counter, shared across requests."""

    def __init__(self) -> None:
        self.calls: collections.deque[float] = collections.deque()
        self.lock = asyncio.Lock()

    async def try_acquire(self, n: int, limit: int) -> bool:
        async with self.lock:
            now = time.monotonic()
            cutoff = now - 60.0
            while self.calls and self.calls[0] < cutoff:
                self.calls.popleft()
            if len(self.calls) + n > limit:
                return False
            for _ in range(n):
                self.calls.append(now)
            return True

    async def stats(self) -> int:
        async with self.lock:
            cutoff = time.monotonic() - 60.0
            while self.calls and self.calls[0] < cutoff:
                self.calls.popleft()
            return len(self.calls)


_GLOBAL_LIMITER = _RPMLimiter()


class OpenAICompatibleProvider(AIProvider):
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.limiter = _GLOBAL_LIMITER

    @staticmethod
    def _format_viewer(v: dict) -> str:
        ic = int(v.get("interaction_count") or 0)
        cc = int(v.get("comment_count") or 0)
        gc = int(v.get("gift_count_total") or 0)
        last_gift = v.get("last_gift_name") or ""
        first = (v.get("first_seen") or "")[:10]
        bits = [f"{ic}th interaction"]
        if cc > 0:
            bits.append(f"comments={cc}")
        if gc > 0:
            extra = f"gifts={gc}"
            if last_gift:
                extra += f"(last: {last_gift})"
            bits.append(extra)
        if first:
            bits.append(f"first_seen={first}")
        return ", ".join(bits)

    def _models(self) -> list[str]:
        return [m.strip() for m in (self.config.ai_model or "").split(",") if m.strip()]

    async def generate_decision(self, event: LiveEvent) -> OutputDecision:
        if not self.config.ai_api_key:
            raise RuntimeError("LIVE_DIRECTOR_AI_API_KEY is not configured")

        models = self._models()
        if not models:
            return self._fallback("no model configured")

        limit = max(1, int(getattr(self.config, "ai_rpm_limit", 30)))
        if not await self.limiter.try_acquire(1, limit):
            current = await self.limiter.stats()
            logger.warning("AI rate-limited (%d/%d in last 60s)", current, limit)
            return self._fallback(f"rate-limited {current}/{limit} per minute")

        if len(models) == 1:
            try:
                return await self._call_one(models[0], event)
            except _CallFailed as exc:
                return self._fallback(exc.detail)

        return await self._speculative_race(models, event, limit)

    async def _speculative_race(
        self,
        models: list[str],
        event: LiveEvent,
        limit: int,
    ) -> OutputDecision:
        race_delay = max(0.0, float(getattr(self.config, "ai_race_delay_seconds", 3.0)))
        primary, backups = models[0], models[1:]

        t0 = time.perf_counter()
        primary_task = asyncio.create_task(self._call_one(primary, event), name=primary)
        winner: OutputDecision | None = None
        winner_model: str | None = None
        failures: list[str] = []
        active: dict[asyncio.Task, str] = {primary_task: primary}
        backups_fired = False

        try:
            if race_delay > 0 and backups:
                done, _ = await asyncio.wait({primary_task}, timeout=race_delay)
                if done:
                    task = done.pop()
                    try:
                        winner = task.result()
                        winner_model = primary
                    except _CallFailed as exc:
                        failures.append(f"{exc.model}={exc.detail}")
                        active.pop(task)

            if winner is None and backups and not primary_task.done():
                fired = await self.limiter.try_acquire(len(backups), limit)
                if fired:
                    for m in backups:
                        t = asyncio.create_task(self._call_one(m, event), name=m)
                        active[t] = m
                    backups_fired = True

            pending = set(active.keys())
            while pending and winner is None:
                done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    model = active[task]
                    try:
                        winner = task.result()
                        winner_model = model
                        break
                    except _CallFailed as exc:
                        failures.append(f"{exc.model}={exc.detail}")
                    except Exception as exc:
                        failures.append(f"{model}={type(exc).__name__}")
        finally:
            for task in active.keys():
                if not task.done():
                    task.cancel()
            if active:
                await asyncio.gather(*active.keys(), return_exceptions=True)

        if winner is not None:
            elapsed = time.perf_counter() - t0
            logger.info(
                "AI won by %s in %.2fs (backups_fired=%s failures=%s)",
                winner_model, elapsed, backups_fired, failures or "none",
            )
            if winner_model and not any(t.startswith("race:") for t in winner.tags):
                winner.tags = [*winner.tags, f"race:{winner_model}"]
            return winner

        return self._fallback("all models failed: " + "; ".join(failures))

    async def _call_one(self, model: str, event: LiveEvent) -> OutputDecision:
        headers = {
            "Authorization": f"Bearer {self.config.ai_api_key}",
            "Content-Type": "application/json",
        }
        url = self.config.ai_base_url.rstrip("/") + "/chat/completions"
        payload = self._build_request(model, event)

        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
            content = data["choices"][0]["message"]["content"]
            parsed = self._parse_response(content)
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            raise _CallFailed(model, f"{type(exc).__name__}: {exc}".strip().rstrip(":")) from exc
        except (KeyError, json.JSONDecodeError) as exc:
            raise _CallFailed(model, f"Malformed: {exc}") from exc
        except ValidationError as exc:
            raise _CallFailed(model, f"Schema: {exc}") from exc

        return OutputDecision(
            should_tts=parsed.should_tts,
            tts_text=parsed.tts_text,
            action_name=parsed.action_name,
            action_reason=parsed.action_reason,
            emotion=parsed.emotion or "neutral",
            intensity=max(0.0, min(1.0, float(parsed.intensity))),
            reply_suggest=parsed.reply_suggest,
            tags=parsed.tags + ["ai"],
            reason=parsed.reason,
            extra_action=parsed.extra_action,
            music_request=parsed.music_request,
        )

    def _build_request(self, model: str, event: LiveEvent) -> dict:
        metadata = dict(event.metadata or {})
        user_prompt = self._build_user_prompt(event, metadata)
        payload: dict = {
            "model": model,
            "messages": [
                {"role": "system", "content": build_system_prompt(getattr(self.config, "ai_persona", ""))},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": self.config.ai_temperature,
            "max_tokens": self.config.ai_max_tokens,
        }
        # DeepSeek V4 defaults thinking=enabled which burns output tokens on an
        # internal reasoning trace before the final JSON. We just need a small
        # structured response, so disable it. Other OpenAI-compatible backends
        # would 400 on an unknown field, so guard by host.
        base_url = (self.config.ai_base_url or "").lower()
        if "deepseek.com" in base_url:
            payload["thinking"] = {"type": "disabled"}
        return payload

    def _build_user_prompt(self, event: LiveEvent, metadata: dict[str, object]) -> str:
        viewer = metadata.pop("viewer", None)
        extras_list = metadata.pop("extras", None) or []
        active_profile = metadata.pop("active_profile", None)
        runtime = metadata.pop("runtime", None)
        lines = [
            _build_event_line("Event type", event.event_type),
            _build_event_line("Platform", event.platform),
            _build_event_line("User", event.nickname or "(anonymous)"),
            _build_event_line("Content", event.content or "(none)"),
            _build_event_line("Gift", f"{event.gift_name or '(none)'} x{event.gift_count}"),
            _build_event_line("Viewer history", self._viewer_line(viewer)),
            _build_event_line("Available extras", self._extras_line(extras_list)),
            _build_event_line("Runtime mode", self._runtime_line(runtime)),
            _build_event_line("Active profile", self._active_profile_line(active_profile)),
            _build_event_line("Additional info", json.dumps(metadata, ensure_ascii=False) if metadata else "{}"),
        ]
        return "\n".join(lines)

    def _viewer_line(self, viewer: object) -> str:
        if not isinstance(viewer, dict):
            return "(first time)"
        return self._format_viewer(viewer)

    def _extras_line(self, extras_list: object) -> str:
        if not isinstance(extras_list, list) or not extras_list:
            return "(none — only use standard action_name)"
        return ", ".join(str(x) for x in extras_list)

    def _runtime_line(self, runtime: object) -> str:
        if not isinstance(runtime, dict):
            return "assist"
        return str(runtime.get("mode") or "assist")

    def _active_profile_line(self, active_profile: object) -> str:
        if not isinstance(active_profile, dict):
            return "(none)"
        profile_name = str(active_profile.get("profile_name") or active_profile.get("profile_id") or "(unnamed)")
        available_actions = active_profile.get("available_actions")
        if not isinstance(available_actions, list) or not available_actions:
            return profile_name
        return f"{profile_name} | actions={', '.join(str(x) for x in available_actions)}"

    def _parse_response(self, raw: str) -> AIResponseSchema:
        text = raw.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            if lines[-1].strip() == "```":
                lines = lines[1:-1]
            else:
                lines = lines[1:]
            text = "\n".join(lines).strip()
        return AIResponseSchema.model_validate_json(text)

    def _fallback(self, reason: str) -> OutputDecision:
        return OutputDecision(
            should_tts=False,
            tts_text="",
            action_name=None,
            action_reason="",
            reply_suggest="",
            tags=["ai", "fallback"],
            reason=f"AI provider failed - {reason}",
        )
