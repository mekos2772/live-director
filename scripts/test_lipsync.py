"""End-to-end lipsync test: Melo synth + VTS MouthOpen drive."""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from live_director.config import AppConfig
from live_director.domain.tts import TTSRequest
from live_director.integrations.tts.melo_local import MeloLocalProvider
from live_director.integrations.vtube.lipsync import LipSyncDriver


async def main() -> None:
    cfg = AppConfig()
    driver = LipSyncDriver(cfg)
    print("Connecting lipsync driver to VTS...")
    driver.start()
    print("Driver ready. Synthesizing...")

    provider = MeloLocalProvider(lipsync=driver)
    text = sys.argv[1] if len(sys.argv) > 1 else "大家好呀，我是阿卡丽，今天又来直播啦，记得多多关注哦。"
    req = TTSRequest(text=text, voice="ZH", rate=0, volume=100)
    t0 = time.monotonic()
    await provider.speak(req, model="ZH")
    print(f"speak() returned in {time.monotonic() - t0:.2f}s (background play+lipsync running)")

    # Wait long enough for playback + lipsync to finish before exit
    await asyncio.sleep(10)
    driver.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
