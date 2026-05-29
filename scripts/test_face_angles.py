"""Pin FaceAngleX at extremes to see if model responds at all."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from live_director.config import AppConfig
from live_director.integrations.vtube.auth import ensure_authenticated
from live_director.integrations.vtube.client import VTubeStudioClient


async def inject(client, params):
    await client.request(
        "InjectParameterDataRequest",
        {"faceFound": True, "mode": "set",
         "parameterValues": [{"id": k, "value": v, "weight": 1.0} for k, v in params.items()]},
    )


async def main() -> None:
    cfg = AppConfig()
    client = VTubeStudioClient(cfg.vtube_ws_url)
    await client.connect()
    try:
        await ensure_authenticated(client, cfg)
        for tgt in ("FaceAngleX", "FaceAngleY", "FaceAngleZ"):
            for v in (-30.0, 30.0, 0.0):
                print(f"{tgt} = {v}")
                await inject(client, {tgt: v})
                await asyncio.sleep(2.0)
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
