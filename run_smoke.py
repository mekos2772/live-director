from __future__ import annotations

import json
import os

from fastapi.testclient import TestClient

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from live_director.api.app import app


def main() -> None:
    client = TestClient(app)

    report: dict[str, object] = {}
    report["health"] = client.get("/health").json()
    report["settings"] = {
        key: value
        for key, value in client.get("/settings").json().items()
        if key not in {"ai_api_key", "tts_api_key"}
    }
    report["mode"] = client.post("/control/mode", json={"mode": "silent"}).json()
    report["event_gift"] = client.post(
        "/events",
        json={
            "event_type": "gift",
            "nickname": "smoke",
            "gift_name": "heart",
            "gift_count": 1,
            "auto_execute": False,
        },
    ).json()
    report["dycast_gift"] = client.post(
        "/ingest/dycast",
        json={
            "payload": {
                "method": "WebcastGiftMessage",
                "id": "smoke-gift-1",
                "user": {"id": "u-smoke", "name": "smoke"},
                "gift": {"name": "heart", "count": 1},
            }
        },
    ).json()
    report["jukebox"] = client.get("/jukebox/state").json()

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
