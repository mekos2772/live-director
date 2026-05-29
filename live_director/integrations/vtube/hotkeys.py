from __future__ import annotations

from live_director.integrations.vtube.client import VTubeStudioClient


async def get_api_state(client: VTubeStudioClient) -> dict:
    response = await client.request("APIStateRequest")
    return response.get("data", {})


async def get_current_model(client: VTubeStudioClient) -> dict:
    response = await client.request("CurrentModelRequest")
    return response.get("data", {})


async def list_hotkeys(client: VTubeStudioClient) -> list[dict]:
    response = await client.request("HotkeysInCurrentModelRequest")
    return response.get("data", {}).get("availableHotkeys", [])


async def trigger_hotkey(client: VTubeStudioClient, hotkey_id: str) -> dict:
    response = await client.request("HotkeyTriggerRequest", {"hotkeyID": hotkey_id})
    return response.get("data", {})
