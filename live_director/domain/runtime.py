from __future__ import annotations

import os
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _utc_ts() -> float:
    return datetime.now(timezone.utc).timestamp()


@dataclass(slots=True)
class RuntimeState:
    mode: str = "assist"
    started_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    tts_busy: bool = False
    current_action: str | None = None
    last_output_at: float = 0.0

    last_event: dict[str, object] = field(default_factory=dict)
    last_decision: dict[str, object] = field(default_factory=dict)
    last_tts: dict[str, object] = field(default_factory=dict)
    last_action_result: dict[str, object] = field(default_factory=dict)

    counters: dict[str, int] = field(
        default_factory=lambda: {
            "events_total": 0,
            "dycast_events_total": 0,
            "tts_total": 0,
            "actions_total": 0,
            "gift_total": 0,
        }
    )

    vtube: dict[str, object] = field(default_factory=lambda: {
        "connected": False,
        "reported_at": "",
    })

    # --- process-aware state ---
    api_pid: int = field(default_factory=os.getpid)
    api_started_at: str = field(default_factory=utc_now_iso)
    collector_status: dict[str, object] = field(default_factory=lambda: {
        "running": False, "pid": 0, "reported_at": "",
    })
    source_status: dict[str, object] = field(default_factory=lambda: {
        "running": False, "pid": 0, "reported_at": "",
    })
    last_error: dict[str, object] = field(default_factory=dict)
    last_relay_result: dict[str, object] = field(default_factory=dict)

    # Rolling window (events in last 60s)
    _event_timestamps: deque[float] = field(default_factory=deque)
    _dycast_timestamps: deque[float] = field(default_factory=deque)
    _tts_timestamps: deque[float] = field(default_factory=deque)
    _action_timestamps: deque[float] = field(default_factory=deque)

    def touch(self) -> None:
        self.updated_at = utc_now_iso()

    def _prune(self, dq: deque[float], window: float = 60.0) -> int:
        cutoff = _utc_ts() - window
        while dq and dq[0] < cutoff:
            dq.popleft()
        return len(dq)

    def rolling_counts(self) -> dict[str, int]:
        return {
            "events_60s": self._prune(self._event_timestamps),
            "dycast_events_60s": self._prune(self._dycast_timestamps),
            "tts_60s": self._prune(self._tts_timestamps),
            "actions_60s": self._prune(self._action_timestamps),
        }

    def record_event_ts(self) -> None:
        self._event_timestamps.append(_utc_ts())

    def record_dycast_ts(self) -> None:
        self._dycast_timestamps.append(_utc_ts())

    def record_tts_ts(self) -> None:
        self._tts_timestamps.append(_utc_ts())

    def record_action_ts(self) -> None:
        self._action_timestamps.append(_utc_ts())

    def mark_output(self) -> None:
        self.last_output_at = _utc_ts()

    def seconds_since_last_output(self) -> float:
        if self.last_output_at <= 0:
            return float("inf")
        return _utc_ts() - self.last_output_at

    def as_dict(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "started_at": self.started_at,
            "updated_at": self.updated_at,
            "tts_busy": self.tts_busy,
            "current_action": self.current_action,
            "last_output_at": self.last_output_at,
            "seconds_since_last_output": self.seconds_since_last_output(),
            "last_event": self.last_event,
            "last_decision": self.last_decision,
            "last_tts": self.last_tts,
            "last_action_result": self.last_action_result,
            "counters": self.counters,
            "vtube": self.vtube,
            "api_pid": self.api_pid,
            "api_started_at": self.api_started_at,
            "collector_status": self.collector_status,
            "source_status": self.source_status,
            "last_error": self.last_error,
            "last_relay_result": self.last_relay_result,
            "rolling_counters": self.rolling_counts(),
        }
