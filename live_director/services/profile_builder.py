"""AI-assisted action profile draft generator.

Given a model's hotkey list, asks the AI to map each canonical action_name to the
most appropriate hotkey (or none). Output is a draft profile JSON that the user
reviews and saves under data/action_profiles/.
"""
from __future__ import annotations

import json
from typing import Any

import httpx

from live_director.config import AppConfig
from live_director.domain.actions import ACTION_NAMES

PROMPT_HEADER = """You are mapping a VTuber Live2D model's hotkeys to a fixed set of action_names.

The action_names and what they should look like:
  idle       — neutral / reset / no-op
  nod        — gentle agreement, simple head nod
  thinking   — pondering, hand to chin, looking up/aside, hmm
  happy_wave — greeting, big smile, waving, energetic
  thank_gift — gratitude, bowing, hand to heart
  heart      — love, hearts, blowing kiss, cute affection
  surprised  — shock, jump, big reaction

For each action_name, choose the BEST matching hotkey from the list (by name/file).
If nothing fits, leave it null. You may reuse the same hotkey for multiple actions
if it genuinely fits both — but prefer unique matches.

Output ONLY JSON in this exact shape (no markdown, no commentary):

{
  "mapping": {
    "idle":       {"hotkey_id": "<id or null>", "reason": "<short>"},
    "nod":        {"hotkey_id": "<id or null>", "reason": "<short>"},
    "thinking":   {"hotkey_id": "<id or null>", "reason": "<short>"},
    "happy_wave": {"hotkey_id": "<id or null>", "reason": "<short>"},
    "thank_gift": {"hotkey_id": "<id or null>", "reason": "<short>"},
    "heart":      {"hotkey_id": "<id or null>", "reason": "<short>"},
    "surprised":  {"hotkey_id": "<id or null>", "reason": "<short>"}
  }
}
"""


def _build_user_prompt(model_name: str, hotkeys: list[dict[str, Any]]) -> str:
    lines = [f"Model: {model_name}", "Available hotkeys:"]
    for h in hotkeys:
        lines.append(
            f"  - id={h.get('hotkeyID')}  type={h.get('type')}  name='{h.get('name')}'  file='{h.get('file')}'"
        )
    return "\n".join(lines)


async def _call_openai_compatible(
    *,
    base_url: str,
    api_key: str,
    model: str,
    system: str,
    user: str,
    temperature: float = 0.2,
    timeout: float = 60.0,
) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model.split(",")[0].strip(),  # use first if comma-list
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


def _extract_json(text: str) -> dict:
    """Tolerate ```json fences."""
    s = text.strip()
    if s.startswith("```"):
        s = s.strip("`")
        if s.lower().startswith("json"):
            s = s[4:]
        s = s.strip()
    return json.loads(s)


async def suggest_profile(
    *,
    config: AppConfig,
    model_name: str,
    model_id: str,
    hotkeys: list[dict[str, Any]],
) -> dict:
    """Return a draft profile dict ready to be saved as JSON.

    The AI's mapping is normalized: only known action_names are kept, hotkey_id must
    actually exist in the input list, and the binding metadata (name/type/file) is
    looked up from the hotkey list (so the AI doesn't have to echo it back).
    """
    if not config.ai_api_key or not config.ai_base_url:
        raise RuntimeError("AI is not configured (ai_api_key / ai_base_url missing).")

    user_prompt = _build_user_prompt(model_name, hotkeys)
    content = await _call_openai_compatible(
        base_url=config.ai_base_url,
        api_key=config.ai_api_key,
        model=config.ai_model,
        system=PROMPT_HEADER,
        user=user_prompt,
        temperature=config.ai_temperature,
    )

    parsed = _extract_json(content)
    raw_mapping = parsed.get("mapping", {}) if isinstance(parsed, dict) else {}

    hotkeys_by_id = {h["hotkeyID"]: h for h in hotkeys}
    actions: dict[str, dict] = {}
    reasons: dict[str, str] = {}

    for action_name in ACTION_NAMES:
        entry = raw_mapping.get(action_name) or {}
        hk_id = entry.get("hotkey_id")
        if not hk_id or hk_id not in hotkeys_by_id:
            continue
        hk = hotkeys_by_id[hk_id]
        actions[action_name] = {
            "hotkey_id": hk_id,
            "hotkey_name": hk.get("name", ""),
            "hotkey_type": hk.get("type", ""),
            "file": hk.get("file", ""),
            "tags": ["ai_suggested"],
        }
        reasons[action_name] = str(entry.get("reason", ""))[:200]

    return {
        "profile_name": f"{model_name} (AI draft)",
        "model_name": model_name,
        "model_id": model_id,
        "actions": actions,
        "_meta": {
            "source": "ai_draft",
            "ai_model": config.ai_model,
            "reasons": reasons,
            "unmapped": [a for a in ACTION_NAMES if a not in actions],
        },
    }
