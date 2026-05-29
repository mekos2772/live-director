from __future__ import annotations

from dataclasses import dataclass, field


ACTION_NAMES = (
    "idle",
    "nod",
    "thinking",
    "happy_wave",
    "thank_gift",
    "heart",
    "surprised",
)

ACTION_COOLDOWNS_MS = {
    "idle": 500,
    "nod": 1500,
    "thinking": 3000,
    "happy_wave": 4000,
    "thank_gift": 2500,
    "heart": 3500,
    "surprised": 5000,
}

ACTION_PRIORITIES = {
    "idle": 10,
    "nod": 40,
    "happy_wave": 60,
    "heart": 65,
    "thinking": 70,
    "surprised": 80,
    "thank_gift": 90,
}


@dataclass(slots=True)
class ActionIntent:
    name: str
    source: str = "system"
    reason: str = ""
    priority: int | None = None
    intensity: float | None = None

    def validate(self) -> None:
        if self.name not in ACTION_NAMES:
            raise ValueError(f"Unknown action intent '{self.name}'")


@dataclass(slots=True)
class ApprovedAction:
    name: str
    priority: int
    reason: str


@dataclass(slots=True)
class ActionBinding:
    hotkey_id: str
    hotkey_name: str = ""
    hotkey_type: str = ""
    file: str = ""
    tags: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ActionProfile:
    profile_name: str
    model_name: str
    model_id: str
    actions: dict[str, ActionBinding]
