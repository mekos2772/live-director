from __future__ import annotations

# Emotion-driven escalation: (low_action, high_action, intensity_threshold).
# Only escalates when current action equals low_action and intensity >= threshold.
# Keeps choice deterministic and bounded so behavior stays predictable.
EMOTION_ESCALATION: dict[str, tuple[str, str, float]] = {
    "grateful": ("heart", "thank_gift", 0.7),
    "encouraging": ("nod", "happy_wave", 0.7),
    "amused": ("nod", "happy_wave", 0.6),
}


def refine_action(action_name: str | None, emotion: str, intensity: float) -> tuple[str | None, bool]:
    """Return (final_action, escalated). escalated=True iff action was upgraded."""
    if not action_name:
        return action_name, False
    rule = EMOTION_ESCALATION.get(emotion)
    if rule is None:
        return action_name, False
    low, high, threshold = rule
    if action_name == low and intensity >= threshold:
        return high, True
    return action_name, False
