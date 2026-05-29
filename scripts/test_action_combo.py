"""End-to-end: trigger actions through controller, observe motion + expression together."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from live_director.control import LiveDirectorController


async def main() -> None:
    ctrl = LiveDirectorController()
    actions = ["heart", "happy_wave", "thank_gift", "surprised", "thinking", "nod"]
    for a in actions:
        print(f"-> {a}")
        try:
            result = await ctrl.trigger_action(a, reason="combo test", intensity=0.6)
            paired = result.get("result", {}).get("paired_expression") if isinstance(result.get("result"), dict) else None
            print(f"   source={result.get('result', {}).get('source')}  paired={paired}")
        except Exception as exc:
            print(f"   ERROR: {exc}")
        await asyncio.sleep(5.0)

    ctrl.shutdown_lipsync()


if __name__ == "__main__":
    asyncio.run(main())
