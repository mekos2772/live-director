from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DYCAST_DIR = ROOT / "vendor" / "dycast"


def main() -> None:
    if not DYCAST_DIR.exists():
        raise SystemExit(f"dycast fork not found: {DYCAST_DIR}")

    process = subprocess.Popen(
        ["npm", "run", "dev"],
        cwd=str(DYCAST_DIR),
    )
    print(f"Started dycast dev server with PID {process.pid}")
    print(f"Working directory: {DYCAST_DIR}")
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
