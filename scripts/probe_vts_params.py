"""One-off: list VTS input parameters to find the mouth param name."""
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
        resp = await client.request("InputParameterListRequest")
        data = resp.get("data", {})
        default = data.get("defaultParameters", [])
        custom = data.get("customParameters", [])
        print("== defaultParameters ==")
        for p in default:
            name = p.get("name")
            if "mouth" in name.lower() or "lip" in name.lower() or "jaw" in name.lower():
                print(f"  *  {name}  range=[{p.get('min')}, {p.get('max')}]  default={p.get('defaultValue')}  value={p.get('value')}")
            else:
                print(f"     {name}")
        print("== customParameters ==")
        for p in custom:
            print(f"     {p.get('name')}  range=[{p.get('min')}, {p.get('max')}]")

        live2d = await client.request("Live2DParameterListRequest")
        live2d_data = live2d.get("data", {})
        print("== live2D parameters (mouth/lip/jaw only) ==")
        for p in live2d_data.get("parameters", []):
            name = p.get("name", "")
            if any(k in name.lower() for k in ("mouth", "lip", "jaw")):
                print(f"  *  {name}  range=[{p.get('min')}, {p.get('max')}]  value={p.get('value')}")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
