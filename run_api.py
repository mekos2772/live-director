from __future__ import annotations

import os

import uvicorn


def main() -> None:
    host = os.getenv("LIVE_DIRECTOR_API_HOST", "127.0.0.1")
    port = int(os.getenv("LIVE_DIRECTOR_API_PORT", "8787"))
    uvicorn.run("live_director.api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
