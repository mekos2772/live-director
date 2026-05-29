"""Direct ExpressionActivationRequest test — print response."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from live_director.config import AppConfig
from live_director.integrations.vtube.auth import ensure_authenticated
from live_director.integrations.vtube.client import VTubeStudioClient


async def main() -> None:
    cfg = AppConfig()
    client = VTubeStudioClient(cfg.vtube_ws_url)
    await client.connect()
    try:
        await ensure_authenticated(client, cfg)

        # 1. List expressions VTS currently knows about
        listing = await client.request("ExpressionStateRequest", {"details": True})
        print("== ExpressionStateRequest ==")
        print(json.dumps(listing.get("data", {}), indent=2, ensure_ascii=False))

        # 2. Try to activate Heart Eyes
        print("\n== Activating EyesLove.exp3.json ==")
        resp = await client.request(
            "ExpressionActivationRequest",
            {
                "expressionFile": "EyesLove.exp3.json",
                "active": True,
                "fadeTime": 0.5,
            },
        )
        print(json.dumps(resp, indent=2, ensure_ascii=False))

        await asyncio.sleep(3.0)

        print("\n== Deactivating EyesLove.exp3.json ==")
        resp = await client.request(
            "ExpressionActivationRequest",
            {
                "expressionFile": "EyesLove.exp3.json",
                "active": False,
                "fadeTime": 0.5,
            },
        )
        print(json.dumps(resp, indent=2, ensure_ascii=False))
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
