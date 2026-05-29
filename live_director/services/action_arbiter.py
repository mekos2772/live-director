from __future__ import annotations

import time
from collections import deque

from live_director.domain.actions import (
    ACTION_COOLDOWNS_MS,
    ACTION_PRIORITIES,
    ApprovedAction,
    ActionIntent,
)

INTENSITY_PRIORITY_RANGE = 10

# Actions that look unnatural at low intensity — require a strong AI signal to fire.
HIGH_ENERGY_ACTIONS = {"surprised", "heart", "happy_wave", "thank_gift"}
HIGH_ENERGY_MIN_INTENSITY = 0.4

# Reject if the same action would fire too many times in a row.
RECENT_HISTORY_LEN = 4
MAX_REPEAT_RUN = 2  # third consecutive same action is blocked


class ActionArbiter:
    def __init__(self) -> None:
        self._last_fired_at: dict[str, float] = {}
        self._recent: deque[str] = deque(maxlen=RECENT_HISTORY_LEN)

    def approve(self, intent: ActionIntent) -> ApprovedAction | None:
        intent.validate()

        if intent.name in HIGH_ENERGY_ACTIONS:
            intensity = intent.intensity if intent.intensity is not None else 0.5
            if intensity < HIGH_ENERGY_MIN_INTENSITY:
                return None

        if self._is_repeat_run(intent.name):
            return None

        cooldown_ms = ACTION_COOLDOWNS_MS[intent.name]
        last = self._last_fired_at.get(intent.name)
        if last is not None:
            elapsed_ms = (time.monotonic() - last) * 1000.0
            if elapsed_ms < cooldown_ms:
                return None

        self._last_fired_at[intent.name] = time.monotonic()
        self._recent.append(intent.name)
        base = intent.priority if intent.priority is not None else ACTION_PRIORITIES[intent.name]
        priority = base + self._intensity_offset(intent.intensity)
        return ApprovedAction(name=intent.name, priority=priority, reason=intent.reason)

    def _is_repeat_run(self, name: str) -> bool:
        """True if firing `name` now would make the trailing run too long."""
        run = 0
        for past in reversed(self._recent):
            if past == name:
                run += 1
            else:
                break
        return run >= MAX_REPEAT_RUN

    @staticmethod
    def _intensity_offset(intensity: float | None) -> int:
        if intensity is None:
            return 0
        clamped = max(0.0, min(1.0, float(intensity)))
        return round((clamped - 0.5) * 2 * INTENSITY_PRIORITY_RANGE)
