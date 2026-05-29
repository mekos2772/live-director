"""Raw motion test — direct injection with visible errors."""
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
    print(f"Connecting to {cfg.vtube_ws_url}...")
    await client.connect()
    print("Connected. Authenticating...")
    try:
        await ensure_authenticated(client, cfg)
        print("Authenticated.\n")

        for value in (-15.0, -10.0, -5.0, 0.0, 5.0, 10.0):
            print(f"Inject ParamAngleY={value}")
            resp = await client.request(
                "InjectParameterDataRequest",
                {
                    "faceFound": True,
                    "mode": "set",
                    "parameterValues": [
                        {"id": "ParamAngleY", "value": value, "weight": 1.0},
                    ],
                },
            )
            print(json.dumps(resp.get("data", {}), ensure_ascii=False))
            await asyncio.sleep(0.5)

        # reset
        await client.request(
            "InjectParameterDataRequest",
            {"faceFound": True, "mode": "set",
             "parameterValues": [{"id": "ParamAngleY", "value": 0.0, "weight": 1.0}]},
        )
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
