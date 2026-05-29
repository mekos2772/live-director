"""Jukebox: 弹幕点歌 → 入队 → 后台 pygame.mixer 播放。

支持两种源（顺序）：
  1. NeteaseCloudMusicApi（settings.netease_api_url 非空时）—— 搜歌 + 拿 mp3 url
  2. 本地 music/ 目录（按文件名模糊匹配）

播放期间 control.py 会让位 TTS（不发新合成），主播保持安静听歌。
"""
from __future__ import annotations

import logging
import tempfile
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)


class JukeboxError(RuntimeError):
    pass


@dataclass
class Track:
    id: str
    title: str
    artist: str
    url_or_path: str
    user_id: str
    nickname: str
    source: str  # "netease" | "local"
    enqueued_at: float


def _track_dict(t: Track | None) -> dict | None:
    if t is None:
        return None
    return {
        "id": t.id,
        "title": t.title,
        "artist": t.artist,
        "user_id": t.user_id,
        "nickname": t.nickname,
        "source": t.source,
        "enqueued_at": t.enqueued_at,
    }


class JukeboxService:
    DEFAULT_MAX_QUEUE = 20
    DEFAULT_PER_USER_MAX = 2
    DEFAULT_PER_USER_COOLDOWN = 60.0

    def __init__(self, netease_api_url: str = "", music_dir: str = "music") -> None:
        self.netease_url = (netease_api_url or "").rstrip("/")
        self.music_dir = Path(music_dir)
        self.music_dir.mkdir(parents=True, exist_ok=True)
        self.queue: deque[Track] = deque()
        self.current: Track | None = None
        self._lock = threading.Lock()
        self._cooldowns: dict[str, float] = {}
        self._mixer_ok = False
        self._paused = False
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._tmpfiles: list[Path] = []

    def configure(self, netease_api_url: str = "", music_dir: str = "") -> None:
        if netease_api_url is not None:
            self.netease_url = (netease_api_url or "").rstrip("/")
        if music_dir:
            self.music_dir = Path(music_dir)
            self.music_dir.mkdir(parents=True, exist_ok=True)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        if not self._mixer_ok:
            try:
                import pygame
                pygame.mixer.init()
                self._mixer_ok = True
            except Exception as exc:
                logger.warning("jukebox: pygame.mixer.init failed: %s", exc)
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._play_loop, daemon=True)
        self._thread.start()

    def shutdown(self) -> None:
        self._stop_evt.set()
        try:
            if self._mixer_ok:
                import pygame
                pygame.mixer.music.stop()
                pygame.mixer.quit()
        except Exception:
            pass
        self._mixer_ok = False
        self._paused = False
        self._cleanup_tmp(force=True)

    def is_playing(self) -> bool:
        return self.current is not None

    def is_paused(self) -> bool:
        return self._paused

    def duck(self, level: float = 0.25) -> None:
        """Temporarily lower playback volume so TTS sits clearly on top.

        No-op if no track is currently loaded or pygame.mixer is not ready.
        """
        if not self._mixer_ok:
            return
        try:
            import pygame
            pygame.mixer.music.set_volume(max(0.0, min(1.0, float(level))))
        except Exception:
            pass

    def unduck(self) -> None:
        """Restore playback volume to full after TTS finishes."""
        if not self._mixer_ok:
            return
        try:
            import pygame
            pygame.mixer.music.set_volume(1.0)
        except Exception:
            pass

    def state(self) -> dict:
        with self._lock:
            current = self.current
            paused = self._paused
            return {
                "current": _track_dict(current),
                "queue": [_track_dict(t) for t in self.queue],
                "queue_len": len(self.queue),
                "is_playing": current is not None and not paused,
                "is_paused": current is not None and paused,
                "playback_state": "paused" if current is not None and paused else ("playing" if current is not None else "idle"),
                "source_modes": {
                    "netease": bool(self.netease_url),
                    "local_dir": str(self.music_dir),
                },
            }

    def enqueue(self, user_id: str, query: str, nickname: str = "") -> dict:
        user_id = (user_id or "anon").strip() or "anon"
        query = (query or "").strip()
        if not query:
            return {"ok": False, "reason": "empty_query"}
        now = time.monotonic()
        is_manual = user_id == "manual"
        with self._lock:
            if len(self.queue) >= self.DEFAULT_MAX_QUEUE:
                return {"ok": False, "reason": "queue_full", "queue_len": len(self.queue)}
            if not is_manual:
                last = self._cooldowns.get(user_id, 0.0)
                wait_left = self.DEFAULT_PER_USER_COOLDOWN - (now - last)
                if wait_left > 0:
                    return {"ok": False, "reason": "cooldown", "wait_seconds": round(wait_left, 1)}
                mine = sum(1 for t in self.queue if t.user_id == user_id)
                if mine >= self.DEFAULT_PER_USER_MAX:
                    return {"ok": False, "reason": "user_quota", "yours": mine}

        try:
            track = self._resolve(query, user_id, nickname)
        except JukeboxError as exc:
            return {"ok": False, "reason": "resolve_failed", "detail": str(exc)}

        with self._lock:
            self.queue.append(track)
            if not is_manual:
                self._cooldowns[user_id] = now
            pos = len(self.queue)

        return {"ok": True, "track": _track_dict(track), "queue_position": pos}

    def skip(self) -> dict:
        try:
            if self._mixer_ok:
                import pygame
                self._paused = False
                pygame.mixer.music.stop()  # _play_loop sees not busy → next
        except Exception:
            pass
        return {"ok": True}

    def pause(self) -> dict:
        if self.current is None:
            return {"ok": False, "reason": "nothing_playing"}
        if self._paused:
            return {"ok": True, "paused": True, "already": True}
        try:
            if self._mixer_ok:
                import pygame
                pygame.mixer.music.pause()
        except Exception as exc:
            return {"ok": False, "reason": "pause_failed", "detail": str(exc)}
        self._paused = True
        return {"ok": True, "paused": True}

    def resume(self) -> dict:
        if self.current is None:
            self._paused = False
            return {"ok": False, "reason": "nothing_playing"}
        if not self._paused:
            return {"ok": True, "paused": False, "already": True}
        try:
            if self._mixer_ok:
                import pygame
                pygame.mixer.music.unpause()
        except Exception as exc:
            return {"ok": False, "reason": "resume_failed", "detail": str(exc)}
        self._paused = False
        return {"ok": True, "paused": False}

    def start_playback(self) -> dict:
        self.start()
        if self.current is not None and self._paused:
            return self.resume()
        return {
            "ok": True,
            "playback_state": "playing" if self.current is not None else "idle",
            "queue_len": len(self.queue),
        }

    def toggle_pause(self) -> dict:
        if self._paused:
            return self.resume()
        return self.pause()

    def remove(self, index: int | None = None, track_id: str | None = None) -> dict:
        with self._lock:
            if not self.queue:
                return {"ok": False, "reason": "queue_empty"}
            removed: Track | None = None
            if track_id:
                for i, track in enumerate(self.queue):
                    if track.id == track_id:
                        removed = track
                        del self.queue[i]
                        break
            elif index is not None:
                if index < 0 or index >= len(self.queue):
                    return {"ok": False, "reason": "index_out_of_range", "queue_len": len(self.queue)}
                removed = self.queue[index]
                del self.queue[index]
            else:
                return {"ok": False, "reason": "missing_index_or_id"}
            if removed is None:
                return {"ok": False, "reason": "not_found"}
            return {"ok": True, "removed": _track_dict(removed), "queue_len": len(self.queue)}

    def clear(self) -> dict:
        with self._lock:
            cleared = len(self.queue)
            self.queue.clear()
        self._paused = False
        return {"ok": True, "cleared": cleared}

    # ---- resolution ---------------------------------------------------------

    def _resolve(self, query: str, user_id: str, nickname: str) -> Track:
        last_err: str | None = None
        if self.netease_url:
            try:
                return self._resolve_netease(query, user_id, nickname)
            except JukeboxError as exc:
                last_err = str(exc)
                logger.info("jukebox: netease failed for %r: %s — fallback to local", query, exc)
        try:
            return self._resolve_local(query, user_id, nickname)
        except JukeboxError as exc:
            if last_err:
                raise JukeboxError(f"netease+local both failed (netease={last_err}; local={exc})") from exc
            raise

    def _resolve_netease(self, query: str, user_id: str, nickname: str) -> Track:
        try:
            with httpx.Client(timeout=8.0) as c:
                r = c.get(f"{self.netease_url}/search", params={"keywords": query, "limit": 1, "type": 1})
                r.raise_for_status()
                data = r.json()
                songs = (data.get("result") or {}).get("songs") or []
                if not songs:
                    raise JukeboxError(f"no result: {query}")
                s = songs[0]
                song_id = s.get("id")
                title = s.get("name") or query
                artists = s.get("artists") or s.get("ar") or []
                artist = "/".join(a.get("name", "") for a in artists) or "?"

                r2 = c.get(f"{self.netease_url}/song/url", params={"id": song_id})
                r2.raise_for_status()
                d2 = r2.json()
                items = d2.get("data") or []
                if not items or not items[0].get("url"):
                    raise JukeboxError(f"VIP/unavailable: {title} - {artist}")
                mp3_url = items[0]["url"]
        except httpx.HTTPError as exc:
            raise JukeboxError(f"netease http: {type(exc).__name__}: {exc}") from exc

        return Track(
            id=str(song_id),
            title=title,
            artist=artist,
            url_or_path=mp3_url,
            user_id=user_id,
            nickname=nickname,
            source="netease",
            enqueued_at=time.time(),
        )

    def _resolve_local(self, query: str, user_id: str, nickname: str) -> Track:
        if not self.music_dir.exists():
            raise JukeboxError(f"music_dir missing: {self.music_dir}")
        q = query.lower().strip()
        for ext in ("*.mp3", "*.wav", "*.m4a", "*.ogg", "*.flac"):
            for f in sorted(self.music_dir.glob(ext)):
                if q in f.stem.lower():
                    return Track(
                        id=f.name,
                        title=f.stem,
                        artist="local",
                        url_or_path=str(f),
                        user_id=user_id,
                        nickname=nickname,
                        source="local",
                        enqueued_at=time.time(),
                    )
        raise JukeboxError(f"no local match in {self.music_dir}: {query}")

    # ---- playback loop ------------------------------------------------------

    def _play_loop(self) -> None:
        while not self._stop_evt.is_set():
            picked: Track | None = None
            with self._lock:
                if self.current is None and self.queue:
                    self.current = self.queue.popleft()
                    picked = self.current
            if picked is not None:
                self._play_current()
                with self._lock:
                    self.current = None
                self._cleanup_tmp()
            time.sleep(0.25)

    def _play_current(self) -> None:
        t = self.current
        if t is None or not self._mixer_ok:
            return
        import pygame
        path: str | None = None
        try:
            if t.source == "netease":
                # 下载 mp3 到 tmp 文件，pygame.mixer 不直接支持 streaming url
                tmp = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
                tmp.close()
                tmp_path = Path(tmp.name)
                self._tmpfiles.append(tmp_path)
                with httpx.stream("GET", t.url_or_path, timeout=30.0, follow_redirects=True) as r:
                    r.raise_for_status()
                    with open(tmp_path, "wb") as f:
                        for chunk in r.iter_bytes(1 << 16):
                            if self._stop_evt.is_set():
                                return
                            f.write(chunk)
                path = str(tmp_path)
            else:
                path = t.url_or_path

            pygame.mixer.music.load(path)
            pygame.mixer.music.play()
            self._paused = False
            logger.info("jukebox: playing %s - %s (%s)", t.title, t.artist, t.source)
            while not self._stop_evt.is_set():
                if self._paused:
                    time.sleep(0.25)
                    continue
                if not pygame.mixer.music.get_busy():
                    break
                time.sleep(0.5)
            self._paused = False
            pygame.mixer.music.stop()
            try:
                pygame.mixer.music.unload()
            except Exception:
                pass
        except Exception as exc:
            logger.warning("jukebox play error for %r: %s", t.title, exc)

    def _cleanup_tmp(self, force: bool = False) -> None:
        keep: list[Path] = []
        for p in self._tmpfiles:
            try:
                p.unlink()
            except Exception:
                if not force:
                    keep.append(p)
        self._tmpfiles = keep
