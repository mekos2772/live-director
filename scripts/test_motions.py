"""Cycle through procedural motions to confirm in VTS."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from live_director.config import AppConfig
from live_director.integrations.vtube.motion import MotionDriver, MOTIONS


async def main() -> None:
    cfg = AppConfig()
    driver = MotionDriver(cfg)
    print("Connecting motion driver to VTS...")
    driver.start()
    print("Driver ready.\n")

    sequence = ["nod", "thinking", "happy_wave", "thank_gift", "heart", "surprised"]
    for action in sequence:
        kfs = MOTIONS[action]
        duration = kfs[-1][0] if kfs else 0
        print(f"  -> {action}  (~{duration:.1f}s)")
        driver.trigger(action)
        await asyncio.sleep(duration + 1.0)

    driver.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
