"""Watch 30s of idle with fidget callback connected to motion driver."""
from __future__ import annotations

import asyncio
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from live_director.config import AppConfig
from live_director.integrations.vtube.idle import IdleBreathDriver
from live_director.integrations.vtube.motion import MotionDriver, FIDGET_ACTIONS


async def main() -> None:
    cfg = AppConfig()
    motion = MotionDriver(cfg)
    idle = IdleBreathDriver(cfg)
    print("Connecting motion + idle to VTS...")
    motion.start()
    idle.start()

    def fidget_cb() -> bool:
        action = random.choice(FIDGET_ACTIONS)
        print(f"  fidget -> {action}")
        return motion.trigger(action)

    idle.set_fidget_callback(fidget_cb)
    print("Running 30s — expect blinks + sway + 4-7 fidgets...")
    await asyncio.sleep(30.0)
    print("Done.")
    idle.stop()
    await asyncio.sleep(0.5)
    idle.shutdown()
    motion.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
