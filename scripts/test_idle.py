"""Watch idle breath + blink for ~20s."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from live_director.config import AppConfig
from live_director.integrations.vtube.idle import IdleBreathDriver


async def main() -> None:
    cfg = AppConfig()
    driver = IdleBreathDriver(cfg)
    print("Connecting idle driver to VTS...")
    driver.start()
    print("Driver running. Watching 20s of breath + blink...")
    await asyncio.sleep(20.0)
    print("Stopping.")
    driver.stop()
    await asyncio.sleep(1.0)
    driver.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
