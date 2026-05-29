from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import httpx
import websockets


def load_config(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build_payload(config: dict, message: dict) -> dict:
    return {
        "payload": message,
        "auto_execute": config.get("auto_execute", True),
        "voice": config.get("voice"),
        "rate": config.get("rate", 0),
        "volume": config.get("volume", 100),
    }


async def send_http(config: dict, payload: dict) -> dict:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(config["http_url"], json=payload)
        response.raise_for_status()
        return response.json()


async def send_ws(config: dict, payload: dict) -> dict:
    async with websockets.connect(config["ws_url"]) as ws:
        await ws.send(json.dumps(payload, ensure_ascii=False))
        raw = await ws.recv()
        return json.loads(raw)


async def main_async() -> None:
    parser = argparse.ArgumentParser(description="Sample dycast forwarder")
    parser.add_argument("--config", default="sidecars/dycast/bridge_config.example.json")
    parser.add_argument(
        "--message",
        default='{"method":"WebcastChatMessage","id":"msg-1","user":{"id":"u1","name":"观众A"},"content":"这个多少钱"}',
        help="Raw DycastMessage JSON",
    )
    parser.add_argument("--message-file", default=None, help="Path to a JSON file containing a DycastMessage")
    args = parser.parse_args()

    config = load_config(Path(args.config))
    if args.message_file:
        message = json.loads(Path(args.message_file).read_text(encoding="utf-8"))
    else:
        message = json.loads(args.message)
    payload = build_payload(config, message)

    transport = config.get("transport", "http")
    if transport == "ws":
        result = await send_ws(config, payload)
    else:
        result = await send_http(config, payload)

    print(json.dumps(result, ensure_ascii=False, indent=2))


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
