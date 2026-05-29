from __future__ import annotations

import json
from pathlib import Path


class NDJSONWriter:
    """Append-only JSON-lines writer for audit/debug logs."""

    def __init__(self, dir_path: Path) -> None:
        self.dir_path = dir_path
        self.dir_path.mkdir(parents=True, exist_ok=True)

    def _append(self, filename: str, record: dict) -> None:
        path = self.dir_path / filename
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)

    def write_event(self, event: dict) -> None:
        self._append("events.ndjson", event)

    def write_decision(self, decision: dict) -> None:
        self._append("decisions.ndjson", decision)

    def write_output(self, output: dict) -> None:
        self._append("outputs.ndjson", output)
