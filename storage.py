"""
storage.py — Chhota SQLite store (users, chats, stats).
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._create_tables()

    # ------------------------------------------------------------- setup
    def _create_tables(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id      INTEGER PRIMARY KEY,
                    username     TEXT,
                    first_name   TEXT,
                    verified     INTEGER NOT NULL DEFAULT 0,
                    verified_at  TEXT,
                    started_at   TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chats (
                    chat_id    INTEGER PRIMARY KEY,
                    title      TEXT,
                    type       TEXT,
                    all_users  INTEGER NOT NULL DEFAULT 0,
                    trio       INTEGER NOT NULL DEFAULT 1,
                    added_at   TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS stickers (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_id     TEXT UNIQUE NOT NULL,
                    emoji       TEXT,
                    kind        TEXT,
                    source      TEXT,
                    created_at  TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS stats (
                    key    TEXT PRIMARY KEY,
                    value  INTEGER NOT NULL DEFAULT 0
                );
                """
            )
            # purani DB me `trio` column na ho to add karo
            cols = {
                row["name"]
                for row in self._conn.execute("PRAGMA table_info(chats)").fetchall()
            }
            if "trio" not in cols:
                self._conn.execute(
                    "ALTER TABLE chats ADD COLUMN trio INTEGER NOT NULL DEFAULT 1"
                )

    # ------------------------------------------------------------- users
    def add_user(self, user_id: int, username: str | None, first_name: str | None) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO users (user_id, username, first_name, started_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username   = excluded.username,
                    first_name = excluded.first_name
                """,
                (user_id, username, first_name, _now()),
            )

    def has_user(self, user_id: int) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return row is not None

    def set_verified(self, user_id: int, username: str | None, first_name: str | None) -> None:
        self.add_user(user_id, username, first_name)
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE users SET verified = 1, verified_at = ? WHERE user_id = ?",
                (_now(), user_id),
            )

    def is_verified(self, user_id: int) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT verified FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return bool(row and row["verified"])

    def verified_count(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE verified = 1"
            ).fetchone()
        return int(row["c"]) if row else 0

    def user_count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()
        return int(row["c"]) if row else 0

    def all_verified(self) -> list[int]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT user_id FROM users WHERE verified = 1"
            ).fetchall()
        return [int(r["user_id"]) for r in rows]

    # ------------------------------------------------------------- chats
    def add_chat(self, chat_id: int, title: str | None, chat_type: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO chats (chat_id, title, type, added_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                    title = excluded.title,
                    type  = excluded.type
                """,
                (chat_id, title, chat_type, _now()),
            )

    def all_users_enabled(self, chat_id: int) -> bool:
        """Unknown chat = ON (bot jahan add hai wahan sab par react kare)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT all_users FROM chats WHERE chat_id = ?", (chat_id,)
            ).fetchone()
        if row is None:
            return True
        return bool(row["all_users"])

    def set_all_users(self, chat_id: int, title: str | None, chat_type: str, enabled: bool) -> None:
        self.add_chat(chat_id, title, chat_type)
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE chats SET all_users = ? WHERE chat_id = ?",
                (1 if enabled else 0, chat_id),
            )

    def chat_count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM chats").fetchone()
        return int(row["c"]) if row else 0

    def trio_enabled(self, chat_id: int) -> bool:
        """Trio = text reply + emoji reaction + sticker. Default ON."""
        with self._lock:
            row = self._conn.execute(
                "SELECT trio FROM chats WHERE chat_id = ?", (chat_id,)
            ).fetchone()
        if row is None:
            return True
        return bool(row["trio"])

    def set_trio(self, chat_id: int, title: str | None, chat_type: str, enabled: bool) -> None:
        self.add_chat(chat_id, title, chat_type)
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE chats SET trio = ? WHERE chat_id = ?",
                (1 if enabled else 0, chat_id),
            )

    # ---------------------------------------------------------- stickers
    def add_sticker(self, file_id: str, emoji: str | None, kind: str | None, source: str | None) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO stickers (file_id, emoji, kind, source, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (file_id, emoji, kind, source, _now()),
            )
        return cur.rowcount > 0

    def sticker_count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM stickers").fetchone()
        return int(row["c"]) if row else 0

    def random_sticker(self, emojis: list[str] | None = None) -> str | None:
        """Pehle same-emoji sticker dhoondhta hai, warna koi bhi random."""
        with self._lock:
            if emojis:
                placeholders = ",".join("?" for _ in emojis)
                row = self._conn.execute(
                    f"SELECT file_id FROM stickers WHERE emoji IN ({placeholders}) "
                    "ORDER BY RANDOM() LIMIT 1",
                    tuple(emojis),
                ).fetchone()
                if row:
                    return str(row["file_id"])
            row = self._conn.execute(
                "SELECT file_id FROM stickers ORDER BY RANDOM() LIMIT 1"
            ).fetchone()
        return str(row["file_id"]) if row else None

    def clear_stickers(self) -> int:
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM stickers")
        return cur.rowcount

    # ------------------------------------------------------------- stats
    def bump(self, key: str, amount: int = 1) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO stats (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = value + excluded.value
                """,
                (key, amount),
            )

    def get_stat(self, key: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM stats WHERE key = ?", (key,)
            ).fetchone()
        return int(row["value"]) if row else 0
