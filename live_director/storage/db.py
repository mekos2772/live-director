from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    mode TEXT NOT NULL DEFAULT 'assist'
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    event_type TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT 'douyin',
    user_id TEXT DEFAULT '',
    nickname TEXT DEFAULT '',
    content TEXT DEFAULT '',
    room_id TEXT DEFAULT '',
    gift_name TEXT DEFAULT '',
    gift_count INTEGER DEFAULT 0,
    metadata TEXT DEFAULT '{}',
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL,
    session_id TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    should_tts INTEGER DEFAULT 0,
    tts_text TEXT DEFAULT '',
    action_name TEXT,
    action_reason TEXT DEFAULT '',
    reply_suggest TEXT DEFAULT '',
    tags TEXT DEFAULT '[]',
    reason TEXT DEFAULT '',
    emotion TEXT DEFAULT 'neutral',
    intensity REAL DEFAULT 0.5,
    extra_action TEXT,
    music_request TEXT,
    FOREIGN KEY (event_id) REFERENCES events(id),
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE TABLE IF NOT EXISTS outputs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    decision_id INTEGER NOT NULL,
    session_id TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    output_type TEXT NOT NULL,
    text TEXT DEFAULT '',
    voice TEXT,
    rate INTEGER DEFAULT 0,
    volume INTEGER DEFAULT 100,
    action_name TEXT,
    result TEXT DEFAULT '{}',
    FOREIGN KEY (decision_id) REFERENCES decisions(id),
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_decisions_session ON decisions(session_id);
CREATE INDEX IF NOT EXISTS idx_outputs_session ON outputs(session_id);

CREATE TABLE IF NOT EXISTS viewers (
    user_id TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT 'douyin',
    nickname TEXT DEFAULT '',
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    interaction_count INTEGER DEFAULT 0,
    comment_count INTEGER DEFAULT 0,
    gift_count_total INTEGER DEFAULT 0,
    last_gift_name TEXT DEFAULT '',
    PRIMARY KEY (platform, user_id)
);

CREATE INDEX IF NOT EXISTS idx_viewers_last_seen ON viewers(last_seen);
"""


class StorageService:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._conn: sqlite3.Connection | None = None
        self._session_id: str | None = None

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.executescript(SCHEMA)
            self._migrate_decisions(self._conn)
            self._conn.commit()
        return self._conn

    @staticmethod
    def _migrate_decisions(conn: sqlite3.Connection) -> None:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(decisions)").fetchall()}
        if "emotion" not in cols:
            conn.execute("ALTER TABLE decisions ADD COLUMN emotion TEXT DEFAULT 'neutral'")
        if "intensity" not in cols:
            conn.execute("ALTER TABLE decisions ADD COLUMN intensity REAL DEFAULT 0.5")
        if "extra_action" not in cols:
            conn.execute("ALTER TABLE decisions ADD COLUMN extra_action TEXT")
        if "music_request" not in cols:
            conn.execute("ALTER TABLE decisions ADD COLUMN music_request TEXT")

    @property
    def session_id(self) -> str:
        return self._session_id or ""

    # ---- session lifecycle ----

    def start_session(self, mode: str = "assist") -> str:
        sid = uuid.uuid4().hex
        self._session_id = sid
        self.conn.execute(
            "INSERT INTO sessions (id, started_at, mode) VALUES (?, ?, ?)",
            (sid, _utc_now(), mode),
        )
        self.conn.commit()
        return sid

    def end_session(self) -> None:
        if self._session_id:
            self.conn.execute(
                "UPDATE sessions SET ended_at = ? WHERE id = ?",
                (_utc_now(), self._session_id),
            )
            self.conn.commit()

    # ---- event ----

    def save_event(self, event: dict) -> int:
        sid = self._session_id or self.start_session()
        row = self.conn.execute(
            """INSERT INTO events
               (session_id, recorded_at, event_type, platform, user_id, nickname,
                content, room_id, gift_name, gift_count, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                sid,
                _utc_now(),
                event.get("event_type", ""),
                event.get("platform", "douyin"),
                event.get("user_id", ""),
                event.get("nickname", ""),
                event.get("content", ""),
                event.get("room_id", ""),
                event.get("gift_name", ""),
                event.get("gift_count", 0),
                json.dumps(event.get("metadata", {}), ensure_ascii=False),
            ),
        )
        self._upsert_viewer(event)
        self.conn.commit()
        return row.lastrowid

    # ---- viewers ----

    def _upsert_viewer(self, event: dict) -> None:
        user_id = (event.get("user_id") or "").strip()
        if not user_id:
            return
        platform = event.get("platform") or "douyin"
        nickname = event.get("nickname") or ""
        event_type = event.get("event_type") or ""
        gift_count = int(event.get("gift_count") or 0) if event_type == "gift" else 0
        gift_name = event.get("gift_name") or "" if event_type == "gift" else ""
        is_comment = 1 if event_type == "comment" else 0
        now = _utc_now()

        self.conn.execute(
            """INSERT INTO viewers
                 (user_id, platform, nickname, first_seen, last_seen,
                  interaction_count, comment_count, gift_count_total, last_gift_name)
               VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)
               ON CONFLICT(platform, user_id) DO UPDATE SET
                 nickname = CASE WHEN excluded.nickname != '' THEN excluded.nickname ELSE viewers.nickname END,
                 last_seen = excluded.last_seen,
                 interaction_count = viewers.interaction_count + 1,
                 comment_count = viewers.comment_count + excluded.comment_count,
                 gift_count_total = viewers.gift_count_total + excluded.gift_count_total,
                 last_gift_name = CASE WHEN excluded.last_gift_name != ''
                                       THEN excluded.last_gift_name ELSE viewers.last_gift_name END
            """,
            (user_id, platform, nickname, now, now, is_comment, gift_count, gift_name),
        )

    def get_viewer(self, user_id: str, platform: str = "douyin") -> dict | None:
        if not user_id:
            return None
        row = self.conn.execute(
            "SELECT * FROM viewers WHERE platform = ? AND user_id = ?",
            (platform, user_id),
        ).fetchone()
        return dict(row) if row else None

    def top_viewers(self, limit: int = 10) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM viewers ORDER BY interaction_count DESC, gift_count_total DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ---- decision ----

    def save_decision(self, event_id: int, decision: dict) -> int:
        sid = self._session_id or self.start_session()
        row = self.conn.execute(
            """INSERT INTO decisions
               (event_id, session_id, recorded_at, should_tts, tts_text,
                action_name, action_reason, reply_suggest, tags, reason,
                emotion, intensity, extra_action, music_request)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                event_id,
                sid,
                _utc_now(),
                1 if decision.get("should_tts") else 0,
                decision.get("tts_text", ""),
                decision.get("action_name"),
                decision.get("action_reason", ""),
                decision.get("reply_suggest", ""),
                json.dumps(decision.get("tags", []), ensure_ascii=False),
                decision.get("reason", ""),
                str(decision.get("emotion", "neutral") or "neutral"),
                float(decision.get("intensity", 0.5) or 0.5),
                decision.get("extra_action"),
                decision.get("music_request"),
            ),
        )
        self.conn.commit()
        return row.lastrowid

    # ---- output ----

    def save_output(self, decision_id: int, output_type: str, detail: dict) -> int:
        sid = self._session_id or self.start_session()
        row = self.conn.execute(
            """INSERT INTO outputs
               (decision_id, session_id, recorded_at, output_type, text, voice,
                rate, volume, action_name, result)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                decision_id,
                sid,
                _utc_now(),
                output_type,
                detail.get("text", ""),
                detail.get("voice"),
                detail.get("rate", 0),
                detail.get("volume", 100),
                detail.get("action_name"),
                json.dumps(detail.get("result", {}), ensure_ascii=False),
            ),
        )
        self.conn.commit()
        return row.lastrowid

    # ---- query helpers ----

    def recent_events(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for r in rows:
            item = dict(r)
            try:
                item["metadata"] = json.loads(item.get("metadata", "{}"))
            except Exception:
                pass
            result.append(item)
        return result

    def recent_decisions(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM decisions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for r in rows:
            item = dict(r)
            try:
                item["tags"] = json.loads(item.get("tags", "[]"))
            except Exception:
                pass
            result.append(item)
        return result

    def recent_outputs(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM outputs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for r in rows:
            item = dict(r)
            try:
                item["result"] = json.loads(item.get("result", "{}"))
            except Exception:
                pass
            result.append(item)
        return result

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def reset_runtime_data(self) -> dict[str, int]:
        """Wipe events / decisions / outputs / viewers (keep sessions)."""
        conn = self.conn
        counts = {}
        for tbl in ("outputs", "decisions", "events", "viewers"):
            cur = conn.execute(f"DELETE FROM {tbl}")
            counts[tbl] = cur.rowcount
        conn.commit()
        return counts
