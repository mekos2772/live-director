"""Live Director — pywebview entry point.

Spawns the FastAPI backend and the dycast Vite dev server, then opens a
single pywebview window pointing at app/index.html. The page drives a
hidden iframe to control the dycast headless collector — Python does not
manage that window directly, which avoids EdgeChromium's recursion bug
on hidden webview windows.
"""

from __future__ import annotations

import os
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import webview

PROJECT_ROOT = Path(__file__).resolve().parent

API_BASE = "http://127.0.0.1:8787"
DYCAST_BASE = "http://127.0.0.1:5173"
# Main UI is served by the vite dev server (same origin as the dycast iframe)
# to avoid WebView2's third-party-context restrictions on file:// parent + http
# child frames.
APP_URL = f"{DYCAST_BASE}/app/index.html" + (
    f"?room={os.environ['LD_AUTO_ROOM']}" if os.environ.get("LD_AUTO_ROOM") else ""
)
MUSIC_OVERLAY_URL = f"{DYCAST_BASE}/app/music_overlay.html"


# ─── Service readiness ────────────────────────────────────────────────


def http_ok(url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except Exception:
        return False


def http_json(url: str, timeout: float = 1.5) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            if r.status >= 500:
                return None
            data = r.read().decode("utf-8", errors="replace")
        obj = json.loads(data)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def same_path(left: str, right: Path) -> bool:
    try:
        return Path(left).resolve() == right.resolve()
    except Exception:
        return False


def existing_fastapi_matches() -> bool:
    info = http_json(f"{API_BASE}/config/runtime")
    return bool(
        info
        and info.get("version_flavor") == "new_version"
        and same_path(str(info.get("project_root") or ""), PROJECT_ROOT)
    )


def existing_dycast_matches() -> bool:
    info = http_json(f"{DYCAST_BASE}/__live_director_vite")
    return bool(
        info
        and info.get("versionFlavor") == "new_version"
        and same_path(str(info.get("projectRoot") or ""), PROJECT_ROOT)
    )


def port_busy(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def wait_for(url: str, label: str, max_wait: float = 30.0) -> bool:
    print(f"[run_app] waiting for {label} at {url} ...")
    deadline = time.time() + max_wait
    while time.time() < deadline:
        if http_ok(url):
            print(f"[run_app] {label} ready")
            return True
        time.sleep(0.4)
    print(f"[run_app] {label} did not come up after {max_wait}s")
    return False


# ─── Subprocess management ────────────────────────────────────────────


def spawn_fastapi() -> subprocess.Popen | None:
    if port_busy(8787):
        if existing_fastapi_matches():
            print("[run_app] port 8787 busy; reusing matching FastAPI")
            return None
        raise RuntimeError(
            "port 8787 is busy, but it is not this new_version FastAPI. "
            "Stop the old process before starting this version."
        )
    print("[run_app] spawning FastAPI ...")
    env = os.environ.copy()
    env.setdefault("HF_HUB_OFFLINE", "1")
    env.setdefault("TRANSFORMERS_OFFLINE", "1")
    return subprocess.Popen(
        [sys.executable, "run_api.py"],
        cwd=str(PROJECT_ROOT),
        env=env,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    )


def spawn_dycast() -> subprocess.Popen | None:
    if port_busy(5173):
        if existing_dycast_matches():
            print("[run_app] port 5173 busy; reusing matching dycast Vite")
            return None
        raise RuntimeError(
            "port 5173 is busy, but it is not this new_version dycast Vite. "
            "Stop the old process before starting this version."
        )
    print("[run_app] spawning dycast Vite dev server ...")
    cwd = PROJECT_ROOT / "vendor" / "dycast"
    is_win = sys.platform == "win32"
    if is_win:
        args = ["cmd", "/c", "npm run dev"]
    else:
        args = ["npm", "run", "dev"]
    return subprocess.Popen(
        args,
        cwd=str(cwd),
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if is_win else 0,
    )


def kill_tree(proc: subprocess.Popen | None) -> None:
    if not proc:
        return
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
    except Exception:
        pass


# ─── Main ─────────────────────────────────────────────────────────────


def main() -> None:
    fastapi_proc = spawn_fastapi()
    dycast_proc = spawn_dycast()

    if not wait_for(f"{API_BASE}/health", "FastAPI", max_wait=40):
        kill_tree(fastapi_proc)
        kill_tree(dycast_proc)
        raise RuntimeError("FastAPI did not become ready.")
    if not wait_for(f"{DYCAST_BASE}/__live_director_vite", "dycast vite", max_wait=60):
        kill_tree(fastapi_proc)
        kill_tree(dycast_proc)
        raise RuntimeError("dycast Vite did not become ready.")

    webview.create_window(
        title="Live Director",
        url=APP_URL,
        width=1440,
        height=900,
        min_size=(1024, 680),
        background_color="#000000",
    )
    webview.create_window(
        title="Live Director Music",
        url=MUSIC_OVERLAY_URL,
        width=820,
        height=150,
        min_size=(420, 110),
        frameless=True,
        transparent=True,
        on_top=True,
        shadow=False,
        background_color="#000000",
    )

    try:
        webview.start(debug=False)
    finally:
        print("[run_app] cleaning up subprocesses ...")
        kill_tree(fastapi_proc)
        kill_tree(dycast_proc)


if __name__ == "__main__":
    main()
