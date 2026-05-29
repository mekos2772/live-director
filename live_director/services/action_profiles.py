from __future__ import annotations

import json
from pathlib import Path

from live_director.domain.actions import ACTION_NAMES, ActionBinding, ActionProfile


class ActionProfileStore:
    def __init__(self, profile_dir: Path) -> None:
        self.profile_dir = profile_dir

    def load_for_model(self, model_id: str) -> ActionProfile:
        path = self.profile_dir / f"{model_id}.json"
        if not path.exists():
            path = self.profile_dir / "default.json"
        if not path.exists():
            raise FileNotFoundError("No action profile found for current model and no default profile exists")
        return self._load(path)

    def load_by_id(self, profile_id: str) -> ActionProfile:
        path = self.profile_dir / f"{profile_id}.json"
        if not path.exists():
            raise FileNotFoundError(f"Action profile not found: {profile_id}")
        return self._load(path)

    def list_profiles(self) -> list[dict[str, str]]:
        profiles: list[dict[str, str]] = []
        for path in sorted(self.profile_dir.glob("*.json")):
            try:
                profile = self._load(path)
            except Exception:
                continue
            profiles.append(
                {
                    "profile_id": path.stem,
                    "profile_name": profile.profile_name,
                    "model_name": profile.model_name,
                    "model_id": profile.model_id,
                }
            )
        return profiles

    def _load(self, path: Path) -> ActionProfile:
        data = json.loads(path.read_text(encoding="utf-8"))
        raw_actions = data.get("actions", {})
        unknown = set(raw_actions) - set(ACTION_NAMES)
        if unknown:
            raise ValueError(f"Unknown action names in profile {path.name}: {sorted(unknown)}")

        actions: dict[str, ActionBinding] = {}
        for action_name, binding in raw_actions.items():
            actions[action_name] = ActionBinding(
                hotkey_id=binding["hotkey_id"],
                hotkey_name=binding.get("hotkey_name", ""),
                hotkey_type=binding.get("hotkey_type", ""),
                file=binding.get("file", ""),
                tags=list(binding.get("tags", [])),
            )

        return ActionProfile(
            profile_name=data.get("profile_name", path.stem),
            model_name=data.get("model_name", ""),
            model_id=data.get("model_id", path.stem),
            actions=actions,
        )
