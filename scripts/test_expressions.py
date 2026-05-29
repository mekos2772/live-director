"""Cycle emotions → expression activation to confirm in VTS."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from live_director.config import AppConfig
from live_director.integrations.vtube.expression import ExpressionDriver


async def main() -> None:
    cfg = AppConfig()
    driver = ExpressionDriver(cfg)
    print("Connecting expression driver to VTS...")
    driver.start()
    print("Driver ready. Cycling emotions...\n")

    emotions = [
        ("excited",  "xinxinyan"),
        ("shy",      "haixiu"),
        ("focused",  "heihua"),
    ]
    for emo, label in emotions:
        print(f"  -> {emo}  ({label})")
        driver.trigger(emo, intensity=0.4)
        await asyncio.sleep(6.0)  # 0.5 fade in + 3+0.4*4=4.6 hold + 0.5 fade out ≈ 5.6s

    print("\nDone. Resetting to neutral.")
    driver.trigger("neutral")
    await asyncio.sleep(1.0)
    driver.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
