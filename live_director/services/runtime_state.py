from __future__ import annotations

from live_director.domain.decisions import OutputDecision
from live_director.domain.events import LiveEvent
from live_director.domain.runtime import RuntimeState, utc_now_iso


class RuntimeStateService:
    def __init__(self, mode: str = "assist") -> None:
        self.state = RuntimeState(mode=mode)

    def snapshot(self) -> dict[str, object]:
        return self.state.as_dict()

    def set_mode(self, mode: str) -> dict[str, object]:
        self.state.mode = mode
        self.state.touch()
        return self.snapshot()

    def record_event(self, event: LiveEvent) -> None:
        self.state.counters["events_total"] += 1
        if event.event_type == "gift":
            self.state.counters["gift_total"] += int(event.gift_count or 0)
        self.state.record_event_ts()
        self.state.last_event = {
            "event_type": event.event_type,
            "platform": event.platform,
            "user_id": event.user_id,
            "nickname": event.nickname,
            "content": event.content,
            "room_id": event.room_id,
            "gift_name": event.gift_name,
            "gift_count": event.gift_count,
            "metadata": event.metadata,
            "recorded_at": utc_now_iso(),
        }
        self.state.touch()

    def record_dycast(self) -> None:
        self.state.counters["dycast_events_total"] += 1
        self.state.record_dycast_ts()
        self.state.touch()

    def record_decision(self, decision: OutputDecision) -> None:
        self.state.last_decision = {
            **decision.as_dict(),
            "recorded_at": utc_now_iso(),
        }
        self.state.touch()

    def mark_tts_start(self, text: str, voice: str | None, rate: int, volume: int) -> None:
        self.state.tts_busy = True
        self.state.last_tts = {
            "status": "started",
            "text": text,
            "voice": voice,
            "rate": rate,
            "volume": volume,
            "recorded_at": utc_now_iso(),
        }
        self.state.touch()

    def mark_tts_end(self, text: str, voice: str | None, rate: int, volume: int) -> None:
        self.state.tts_busy = False
        self.state.counters["tts_total"] += 1
        self.state.record_tts_ts()
        self.state.last_tts = {
            "status": "completed",
            "text": text,
            "voice": voice,
            "rate": rate,
            "volume": volume,
            "recorded_at": utc_now_iso(),
        }
        self.state.mark_output()
        self.state.touch()

    def record_action_result(self, action_name: str, result: dict[str, object]) -> None:
        self.state.current_action = action_name
        self.state.counters["actions_total"] += 1
        self.state.record_action_ts()
        self.state.last_action_result = {
            "action": action_name,
            "result": result,
            "recorded_at": utc_now_iso(),
        }
        self.state.mark_output()
        self.state.touch()

    def record_error(self, message: str, traceback: str = "") -> None:
        self.state.last_error = {
            "message": message,
            "traceback": traceback,
            "recorded_at": utc_now_iso(),
        }
        self.state.touch()

    def record_relay_result(self, method: str, success: bool, detail: str = "") -> None:
        self.state.last_relay_result = {
            "method": method,
            "success": success,
            "detail": detail,
            "recorded_at": utc_now_iso(),
        }
        self.state.touch()

    def update_collector_status(self, running: bool, pid: int = 0) -> None:
        self.state.collector_status = {
            "running": running,
            "pid": pid,
            "reported_at": utc_now_iso(),
        }
        self.state.touch()

    def update_source_status(self, running: bool, pid: int = 0) -> None:
        self.state.source_status = {
            "running": running,
            "pid": pid,
            "reported_at": utc_now_iso(),
        }
        self.state.touch()

    def update_vtube_status(self, connected: bool) -> None:
        self.state.vtube = {
            "connected": connected,
            "reported_at": utc_now_iso(),
        }
        self.state.touch()
