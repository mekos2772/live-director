from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def wait_for_port(host: str, port: int, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def main() -> None:
    host = os.getenv("LIVE_DIRECTOR_API_HOST", "127.0.0.1")
    port = int(os.getenv("LIVE_DIRECTOR_API_PORT", "8787"))

    process = subprocess.Popen(
        [sys.executable, str(ROOT / "run_api.py")],
        cwd=str(ROOT),
    )
    print(f"Started Live Director API with PID {process.pid}")

    if wait_for_port(host, port):
        print(f"API ready at http://{host}:{port}")
        print("Useful endpoints:")
        print(f"  GET  http://{host}:{port}/health")
        print(f"  GET  http://{host}:{port}/tts/voices")
        print(f"  POST http://{host}:{port}/events")
        print(f"  POST http://{host}:{port}/ingest/dycast")
        print(f"  WS   ws://{host}:{port}/ws/dycast")
    else:
        print(f"API did not become ready within timeout on {host}:{port}")

    print("Press Ctrl+C to stop.")
    try:
        process.wait()
    except KeyboardInterrupt:
        process.terminate()
        try:
            process.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    main()
