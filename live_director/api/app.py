from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from live_director.config import AppConfig, ensure_app_dirs
from live_director.control import LiveDirectorController
from live_director.domain.events import LiveEvent
from live_director.integrations.tts.windows_speech import WindowsSpeechError
from live_director.integrations.vtube.client import VTubeStudioError

from .dycast import DycastIngestRequest
from .events import EventRequest
from .settings import SettingsRequest
from .schemas import (
    ActiveProfileRequest,
    ActionTriggerRequest,
    CollectorStatusRequest,
    IdleToggleRequest,
    ModeRequest,
    OutputRequest,
    SpeakRequest,
    SourceStatusRequest,
    TestCommentRequest,
    TestGiftRequest,
)


ensure_app_dirs()
controller = LiveDirectorController(config=AppConfig())
app = FastAPI(title="Live Director API", version="0.1.0")

# Browser-based dycast sidecar runs at local Vite dev origins and POSTs here.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def _startup_idle() -> None:
    import asyncio

    if controller.settings.idle_motion_enabled:
        asyncio.create_task(asyncio.to_thread(controller._ensure_idle_breath))
    if controller.settings.idle_enabled:
        controller.start_idle()


@app.on_event("shutdown")
async def _shutdown_idle() -> None:
    await controller.stop_idle()


@app.get("/health")
async def health() -> dict:
    return {"ok": True}


@app.get("/state")
async def state() -> dict:
    return controller.state_snapshot()


@app.get("/config/runtime")
async def runtime_config() -> dict:
    return controller.runtime_config()


@app.get("/control/profiles")
async def control_profiles() -> dict:
    return controller.list_profiles()


@app.post("/control/profile")
async def control_profile(payload: ActiveProfileRequest) -> dict:
    return controller.set_active_profile(payload.profile_id)


@app.get("/settings")
async def get_settings() -> dict:
    return controller.get_settings()


@app.post("/settings")
async def set_settings(payload: SettingsRequest) -> dict:
    return controller.update_settings(payload.model_dump())


@app.get("/activity/recent")
async def activity_recent(limit: int = 30) -> dict:
    return controller.recent_activity(limit)


@app.get("/vtube/state")
async def vtube_state() -> dict:
    try:
        return {"api_state": await controller.vtube_state()}
    except VTubeStudioError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/vtube/hotkeys")
async def vtube_hotkeys() -> dict:
    try:
        return await controller.vtube_hotkeys()
    except VTubeStudioError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/actions/trigger")
async def trigger_action(payload: ActionTriggerRequest) -> dict:
    try:
        return await controller.trigger_action(payload.action_name, payload.reason)
    except VTubeStudioError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# --- Jukebox (点歌) ---------------------------------------------------------

class JukeboxEnqueueRequest(BaseModel):
    query: str
    user_id: str = "manual"
    nickname: str = ""


class JukeboxRemoveRequest(BaseModel):
    index: int | None = None
    track_id: str | None = None


@app.get("/jukebox/state")
async def jukebox_state() -> dict:
    return controller.jukebox.state()


@app.post("/jukebox/enqueue")
async def jukebox_enqueue(payload: JukeboxEnqueueRequest) -> dict:
    return controller.jukebox.enqueue(
        user_id=payload.user_id,
        query=payload.query,
        nickname=payload.nickname,
    )


@app.post("/jukebox/skip")
async def jukebox_skip() -> dict:
    return controller.jukebox.skip()


@app.post("/jukebox/start")
async def jukebox_start() -> dict:
    return controller.jukebox.start_playback()


@app.post("/jukebox/pause")
async def jukebox_pause() -> dict:
    return controller.jukebox.pause()


@app.post("/jukebox/resume")
async def jukebox_resume() -> dict:
    return controller.jukebox.resume()


@app.post("/jukebox/toggle")
async def jukebox_toggle() -> dict:
    return controller.jukebox.toggle_pause()


@app.post("/jukebox/remove")
async def jukebox_remove(payload: JukeboxRemoveRequest) -> dict:
    return controller.jukebox.remove(index=payload.index, track_id=payload.track_id)


@app.post("/jukebox/clear")
async def jukebox_clear() -> dict:
    return controller.jukebox.clear()


@app.get("/tts/voices")
async def tts_voices() -> dict:
    try:
        return await controller.list_voices()
    except WindowsSpeechError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/tts/speak")
async def tts_speak(payload: SpeakRequest) -> dict:
    try:
        return await controller.speak(payload.text, payload.voice, payload.rate, payload.volume)
    except WindowsSpeechError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/output")
async def output(payload: OutputRequest) -> dict:
    try:
        return await controller.dispatch_output(
            tts_text=payload.tts_text,
            voice=payload.voice,
            rate=payload.rate,
            volume=payload.volume,
            action_name=payload.action_name,
            action_reason=payload.action_reason,
            emotion=payload.emotion,
            extra_action=payload.extra_action,
        )
    except (VTubeStudioError, WindowsSpeechError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/control/mode")
async def control_mode(payload: ModeRequest) -> dict:
    return controller.set_mode(payload.mode)


@app.post("/control/reload-profiles")
async def control_reload_profiles() -> dict:
    return controller.reload_profiles()


@app.post("/control/collector-status")
async def control_collector_status(payload: CollectorStatusRequest) -> dict:
    return controller.report_collector_status(payload.running, payload.pid)


@app.post("/control/source-status")
async def control_source_status(payload: SourceStatusRequest) -> dict:
    return controller.report_source_status(payload.running, payload.pid)


@app.delete("/storage/runtime")
async def storage_runtime_clear() -> dict:
    """Wipe events / decisions / outputs / viewers — keep sessions/config."""
    counts = controller.storage.reset_runtime_data()
    controller.runtime_state.last_event = {}
    controller.runtime_state.last_decision = {}
    controller.runtime_state.last_tts = {}
    return {"ok": True, "deleted": counts}


@app.get("/control/idle")
async def control_idle_status() -> dict:
    return controller.idle_status()


@app.get("/presets")
async def presets_list() -> dict:
    return controller.preset_store.list()


@app.get("/presets/{name}")
async def presets_get(name: str) -> dict:
    p = controller.preset_store.get(name)
    if p is None:
        raise HTTPException(status_code=404, detail=f"preset not found: {name}")
    return p


@app.post("/presets/{name}")
async def presets_save(name: str, payload: SettingsRequest) -> dict:
    controller.preset_store.save(name, payload.model_dump())
    return controller.preset_store.list()


@app.post("/presets/{name}/activate")
async def presets_activate(name: str) -> dict:
    p = controller.preset_store.get(name)
    if p is None:
        raise HTTPException(status_code=404, detail=f"preset not found: {name}")
    applied = controller.update_settings(p)
    controller.preset_store.set_active(name)
    return {"active": name, "applied": applied}


@app.delete("/presets/{name}")
async def presets_delete(name: str) -> dict:
    ok = controller.preset_store.delete(name)
    if not ok:
        raise HTTPException(status_code=404, detail=f"preset not found: {name}")
    return controller.preset_store.list()


@app.get("/viewers/top")
async def viewers_top(limit: int = 10) -> dict:
    return {"viewers": controller.storage.top_viewers(limit)}


@app.get("/viewers/{user_id}")
async def viewers_get(user_id: str, platform: str = "douyin") -> dict:
    v = controller.storage.get_viewer(user_id, platform)
    if v is None:
        raise HTTPException(status_code=404, detail="viewer not found")
    return v


@app.get("/drivers/status")
async def drivers_status() -> dict:
    """Report which long-lived VTS drivers are connected."""
    def alive(d) -> bool:
        if d is None:
            return False
        client = getattr(d, "_client", None)
        return client is not None

    return {
        "lipsync": alive(controller._lipsync_driver),
        "expression": alive(controller._expression_driver),
        "motion": alive(controller._motion_driver),
        "idle_breath": alive(controller._idle_driver),
    }


@app.post("/control/build_profile")
async def control_build_profile() -> dict:
    """One-shot: ask AI to suggest an action profile for the current VTS model.
    Writes draft to data/action_profiles/<model_id>.draft.json."""
    import json
    from live_director.integrations.vtube.auth import ensure_authenticated
    from live_director.integrations.vtube.client import VTubeStudioClient
    from live_director.integrations.vtube.hotkeys import get_current_model, list_hotkeys
    from live_director.services.profile_builder import suggest_profile

    client = VTubeStudioClient(controller.config.vtube_ws_url)
    try:
        await client.connect()
        await ensure_authenticated(client, controller.config)
        model = await get_current_model(client)
        hotkeys = await list_hotkeys(client)
    except VTubeStudioError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        try:
            await client.close()
        except Exception:
            pass

    if not hotkeys:
        raise HTTPException(status_code=400, detail="model has no hotkeys to map")

    try:
        draft = await suggest_profile(
            config=controller.config,
            model_name=model.get("modelName", ""),
            model_id=model.get("modelID", ""),
            hotkeys=hotkeys,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"profile builder failed: {exc}") from exc

    out_path = controller.config.action_profile_dir / f"{model.get('modelID')}.draft.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "ok": True,
        "draft_path": str(out_path),
        "model_name": model.get("modelName"),
        "model_id": model.get("modelID"),
        "mapped": list((draft.get("actions") or {}).keys()),
        "unmapped": draft.get("_meta", {}).get("unmapped", []),
        "reasons": draft.get("_meta", {}).get("reasons", {}),
    }


@app.post("/control/idle")
async def control_idle_toggle(payload: IdleToggleRequest) -> dict:
    controller.settings.idle_enabled = payload.enabled
    controller.settings_store.save(controller.settings)
    if payload.enabled:
        controller.start_idle()
    else:
        await controller.stop_idle()
    return controller.idle_status()


@app.post("/control/idle/tick")
async def control_idle_tick() -> dict:
    return await controller.tick_idle()


@app.post("/control/test/gift")
async def control_test_gift(payload: TestGiftRequest) -> dict:
    try:
        return await controller.test_gift(
            nickname=payload.nickname,
            gift_name=payload.gift_name,
            gift_count=payload.gift_count,
        )
    except (VTubeStudioError, WindowsSpeechError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/control/test/comment")
async def control_test_comment(payload: TestCommentRequest) -> dict:
    try:
        return await controller.test_comment(
            nickname=payload.nickname,
            content=payload.content,
        )
    except (VTubeStudioError, WindowsSpeechError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/events")
async def events(payload: EventRequest) -> dict:
    try:
        event = LiveEvent(
            event_type=payload.event_type,
            platform=payload.platform,
            user_id=payload.user_id,
            nickname=payload.nickname,
            content=payload.content,
            room_id=payload.room_id,
            gift_name=payload.gift_name,
            gift_count=payload.gift_count,
            metadata=payload.metadata,
        )
        return await controller.process_event(
            event,
            auto_execute=payload.auto_execute,
            voice=payload.voice,
            rate=payload.rate,
            volume=payload.volume,
        )
    except (ValueError, VTubeStudioError, WindowsSpeechError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/ingest/dycast")
async def ingest_dycast(payload: DycastIngestRequest) -> dict:
    try:
        return await controller.process_dycast_message(
            payload.payload,
            auto_execute=payload.auto_execute,
            voice=payload.voice,
            rate=payload.rate,
            volume=payload.volume,
        )
    except (ValueError, VTubeStudioError, WindowsSpeechError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.websocket("/ws/dycast")
async def ws_dycast(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_json()
            payload = DycastIngestRequest.model_validate(raw)
            result = await controller.process_dycast_message(
                payload.payload,
                auto_execute=payload.auto_execute,
                voice=payload.voice,
                rate=payload.rate,
                volume=payload.volume,
            )
            await websocket.send_json(result)
    except WebSocketDisconnect:
        return
    except Exception as exc:
        await websocket.send_json({"error": str(exc)})
        await websocket.close()
