"""End-to-end smoke: real controller, real VTS, real AI, fake events.

Simulates 3 events:
  1. New viewer comment
  2. Same viewer sends a gift (should be recognized as repeat visitor)
  3. New viewer with a question

Watch VTS for expression + motion + lipsync, then check viewers table.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from live_director.control import LiveDirectorController
from live_director.domain.events import LiveEvent


async def run(ctrl: LiveDirectorController, event: LiveEvent, label: str) -> None:
    print(f"\n========== {label} ==========")
    print(f"  user={event.user_id!r} nick={event.nickname!r} type={event.event_type}")
    if event.user_id:
        prior = ctrl.storage.get_viewer(event.user_id, event.platform or "douyin")
        print(f"  prior viewer record: {prior}")
    result = await ctrl.process_event(event, auto_execute=True)
    decision = result.get("decision", {})
    executed = result.get("executed", {})
    print(f"  decision: action={decision.get('action_name')}  emotion={decision.get('emotion')}  "
          f"intensity={decision.get('intensity')}  extra={decision.get('extra_action')}  "
          f"tts={decision.get('tts_text')!r}")
    print(f"  executed: tts={'ok' if executed.get('tts', {}).get('spoken') else executed.get('tts')}  "
          f"action={executed.get('action', {}).get('action', executed.get('action'))}  "
          f"extra={executed.get('extra')}")
    # wait long enough for tts+motion+expression to play out
    await asyncio.sleep(7.0)


async def main() -> None:
    ctrl = LiveDirectorController()
    print(f"AI provider={ctrl.settings.ai_provider}  model={ctrl.settings.ai_model[:60]}...")
    print(f"TTS provider={ctrl.settings.tts_provider}  voice={ctrl.settings.tts_voice}")
    print(f"dispatch_mode={ctrl.settings.dispatch_mode}")

    events = [
        ("(1) 新观众进来打招呼",
         LiveEvent(event_type="comment", platform="douyin",
                   user_id="e2e-user-A", nickname="小明",
                   content="哈喽主播好")),
        ("(2) 同一观众送礼物（应识别为回访）",
         LiveEvent(event_type="gift", platform="douyin",
                   user_id="e2e-user-A", nickname="小明",
                   gift_name="小心心", gift_count=3)),
        ("(3) 新观众问问题",
         LiveEvent(event_type="comment", platform="douyin",
                   user_id="e2e-user-B", nickname="路人乙",
                   content="这个怎么用呀")),
    ]

    for label, ev in events:
        try:
            await run(ctrl, ev, label)
        except Exception as exc:
            print(f"  ERROR: {exc}")

    print("\n========== viewers 表最终状态 ==========")
    for v in ctrl.storage.top_viewers(10):
        if v["user_id"].startswith("e2e-"):
            print(f"  {v['user_id']}  {v['nickname']!r}  "
                  f"interactions={v['interaction_count']}  comments={v['comment_count']}  "
                  f"gifts={v['gift_count_total']}  last_gift={v['last_gift_name']!r}")

    ctrl.shutdown_lipsync()


if __name__ == "__main__":
    asyncio.run(main())
