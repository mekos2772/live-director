"""Generate an AI-suggested action profile draft for the current VTS model."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from live_director.config import AppConfig
from live_director.integrations.vtube.auth import ensure_authenticated
from live_director.integrations.vtube.client import VTubeStudioClient
from live_director.integrations.vtube.hotkeys import get_current_model, list_hotkeys
from live_director.services.profile_builder import suggest_profile
from live_director.settings import RuntimeSettingsStore


async def main() -> None:
    cfg = AppConfig()
    # Pick up settings (ai_api_key / ai_base_url / ai_model) like the running app does
    settings = RuntimeSettingsStore(cfg.settings_path).load()
    cfg.ai_provider = settings.ai_provider
    cfg.ai_model = settings.ai_model
    cfg.ai_base_url = settings.ai_base_url
    if settings.ai_api_key:
        cfg.ai_api_key = settings.ai_api_key
    cfg.ai_temperature = settings.ai_temperature

    client = VTubeStudioClient(cfg.vtube_ws_url)
    await client.connect()
    try:
        await ensure_authenticated(client, cfg)
        model = await get_current_model(client)
        hotkeys = await list_hotkeys(client)
    finally:
        await client.close()

    model_name = model.get("modelName", "")
    model_id = model.get("modelID", "")
    print(f"Model: {model_name}  id={model_id}  hotkeys={len(hotkeys)}\n")

    if not hotkeys:
        print("No hotkeys — nothing to map.")
        return

    print(f"Asking AI ({cfg.ai_model}) to map actions...")
    draft = await suggest_profile(
        config=cfg,
        model_name=model_name,
        model_id=model_id,
        hotkeys=hotkeys,
    )

    out_path = cfg.action_profile_dir / f"{model_id}.draft.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDraft written: {out_path}")

    actions = draft.get("actions", {})
    unmapped = draft.get("_meta", {}).get("unmapped", [])
    reasons = draft.get("_meta", {}).get("reasons", {})
    print(f"\nMapped ({len(actions)}):")
    for name, b in actions.items():
        print(f"  {name:12s} → {b.get('hotkey_name')!r}  ({reasons.get(name, '')})")
    if unmapped:
        print(f"\nUnmapped ({len(unmapped)}): {', '.join(unmapped)}")

    print("\nTo activate: rename to remove `.draft` and adjust as needed:")
    print(f"  mv {out_path.name} {model_id}.json")


if __name__ == "__main__":
    asyncio.run(main())
