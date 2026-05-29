from __future__ import annotations

import json
from pathlib import Path

from live_director.config import AppConfig
from live_director.integrations.vtube.client import VTubeStudioClient, VTubeStudioError


def load_token(token_path: Path) -> str | None:
    if not token_path.exists():
        return None
    data = json.loads(token_path.read_text(encoding="utf-8"))
    return data.get("authentication_token")


def save_token(token_path: Path, token: str) -> None:
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(json.dumps({"authentication_token": token}, indent=2), encoding="utf-8")


async def ensure_authenticated(client: VTubeStudioClient, config: AppConfig) -> str:
    token = load_token(config.token_path)
    if token is None:
        token_response = await client.request(
            "AuthenticationTokenRequest",
            {
                "pluginName": config.plugin_name,
                "pluginDeveloper": config.plugin_developer,
            },
            timeout=60.0,
        )
        token = token_response["data"]["authenticationToken"]
        save_token(config.token_path, token)

    auth_response = await client.request(
        "AuthenticationRequest",
        {
            "pluginName": config.plugin_name,
            "pluginDeveloper": config.plugin_developer,
            "authenticationToken": token,
        },
    )
    if not auth_response.get("data", {}).get("authenticated"):
        raise VTubeStudioError(f"Authentication failed: {auth_response}")
    return token
