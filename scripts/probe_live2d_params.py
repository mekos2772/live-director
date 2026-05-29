"""Probe Live2D native parameters of current model."""
from __future__ import annotations

import asyncio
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
        resp = await client.request("Live2DParameterListRequest")
        params = resp.get("data", {}).get("parameters", [])
        print(f"Total Live2D parameters: {len(params)}\n")
        # Sort by name and group keywords
        keywords = ("mouth", "lip", "jaw", "brow", "eye", "cheek", "face", "head", "angle")
        for kw in keywords:
            hits = [p for p in params if kw in p.get("name", "").lower()]
            if not hits:
                continue
            print(f"=== {kw} ===")
            for p in hits:
                print(f"  {p['name']:30s} range=[{p.get('min')}, {p.get('max')}]  default={p.get('defaultValue')}  value={p.get('value')}")
            print()
        # Anything not matched
        seen = {p["name"] for kw in keywords for p in params if kw in p.get("name", "").lower()}
        rest = [p for p in params if p["name"] not in seen]
        if rest:
            print("=== other ===")
            for p in rest:
                print(f"  {p['name']:30s} range=[{p.get('min')}, {p.get('max')}]  default={p.get('defaultValue')}")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
