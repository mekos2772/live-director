"""List current model's hotkeys + expressions to remap emotions."""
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


async def main() -> None:
    cfg = AppConfig()
    client = VTubeStudioClient(cfg.vtube_ws_url)
    await client.connect()
    try:
        await ensure_authenticated(client, cfg)
        model = await get_current_model(client)
        print(f"Model: {model.get('modelName')}  id={model.get('modelID')}\n")

        hotkeys = await list_hotkeys(client)
        print(f"== Hotkeys ({len(hotkeys)}) ==")
        for h in hotkeys:
            print(f"  {h.get('type'):20s}  name='{h.get('name')}'  file='{h.get('file')}'  id={h.get('hotkeyID')}")

        expr = await client.request("ExpressionStateRequest", {"details": True})
        print("\n== Expressions ==")
        print(json.dumps(expr.get("data", {}).get("expressions", []), indent=2, ensure_ascii=False))
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
