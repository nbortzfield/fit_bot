"""SQLite storage. All times are Unix timestamps (UTC seconds)."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import List, Optional, Tuple

SCHEMA = """
CREATE TABLE IF NOT EXISTS fits (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    channel_id  INTEGER NOT NULL,
    message_id  INTEGER,
    thread_id   INTEGER,
    image_path  TEXT,
    caption     TEXT,
    posted_at   INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS fits_posted_at ON fits(posted_at);
CREATE INDEX IF NOT EXISTS fits_user ON fits(user_id);
CREATE UNIQUE INDEX IF NOT EXISTS fits_thread ON fits(thread_id);

CREATE TABLE IF NOT EXISTS ratings (
    fit_id    INTEGER NOT NULL REFERENCES fits(id),
    rater_id  INTEGER NOT NULL,
    score     INTEGER NOT NULL CHECK (score BETWEEN 0 AND 10),
    rated_at  INTEGER NOT NULL,
    PRIMARY KEY (fit_id, rater_id)
);

CREATE TABLE IF NOT EXISTS comments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fit_id      INTEGER NOT NULL REFERENCES fits(id),
    message_id  INTEGER NOT NULL UNIQUE,
    author_id   INTEGER NOT NULL,
    content     TEXT NOT NULL,
    created_at  INTEGER NOT NULL,
    edited_at   INTEGER
);
CREATE INDEX IF NOT EXISTS comments_fit ON comments(fit_id);

CREATE TABLE IF NOT EXISTS posted_boards (
    kind        TEXT NOT NULL,
    period_key  TEXT NOT NULL,
    posted_at   INTEGER NOT NULL,
    PRIMARY KEY (kind, period_key)
);

CREATE TABLE IF NOT EXISTS meta (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)
        if self.get_meta("installed_at") is None:
            self.set_meta("installed_at", str(int(time.time())))
        self.conn.commit()

    # --- meta -------------------------------------------------------------
    def get_meta(self, key: str) -> Optional[str]:
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def set_meta(self, key: str, value: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    @property
    def installed_at(self) -> int:
        return int(self.get_meta("installed_at") or 0)

    # --- fits -------------------------------------------------------------
    def create_fit(self, user_id: int, channel_id: int, caption: Optional[str], posted_at: int) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO fits(user_id, channel_id, caption, posted_at) VALUES (?, ?, ?, ?)",
                (user_id, channel_id, caption, posted_at),
            )
        return int(cur.lastrowid)

    def set_fit_image(self, fit_id: int, image_path: str) -> None:
        with self.conn:
            self.conn.execute("UPDATE fits SET image_path = ? WHERE id = ?", (image_path, fit_id))

    def set_fit_message(self, fit_id: int, message_id: int, thread_id: Optional[int]) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE fits SET message_id = ?, thread_id = ? WHERE id = ?", (message_id, thread_id, fit_id)
            )

    def discard_unposted_fit(self, fit_id: int) -> None:
        """Only for a submission that failed before it ever reached the channel."""
        with self.conn:
            self.conn.execute("DELETE FROM fits WHERE id = ? AND message_id IS NULL", (fit_id,))

    def get_fit(self, fit_id: int) -> Optional[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM fits WHERE id = ? AND message_id IS NOT NULL", (fit_id,)
        ).fetchone()

    def get_fit_by_thread(self, thread_id: int) -> Optional[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM fits WHERE thread_id = ?", (thread_id,)).fetchone()

    def user_fits(self, user_id: int) -> List[sqlite3.Row]:
        return self.conn.execute(
            """
            SELECT f.*, AVG(r.score) AS avg_score, COUNT(r.score) AS rating_count
            FROM fits f LEFT JOIN ratings r ON r.fit_id = f.id
            WHERE f.user_id = ? AND f.message_id IS NOT NULL
            GROUP BY f.id ORDER BY f.posted_at DESC
            """,
            (user_id,),
        ).fetchall()

    def fits_between(self, start_ts: int, end_ts: int) -> List[Tuple[int, int]]:
        rows = self.conn.execute(
            "SELECT id, user_id FROM fits WHERE posted_at >= ? AND posted_at < ? AND message_id IS NOT NULL",
            (start_ts, end_ts),
        ).fetchall()
        return [(r["id"], r["user_id"]) for r in rows]

    def ratings_for_fits_between(self, start_ts: int, end_ts: int) -> List[Tuple[int, int]]:
        rows = self.conn.execute(
            """
            SELECT r.fit_id, r.score FROM ratings r JOIN fits f ON f.id = r.fit_id
            WHERE f.posted_at >= ? AND f.posted_at < ? AND f.message_id IS NOT NULL
            """,
            (start_ts, end_ts),
        ).fetchall()
        return [(r["fit_id"], r["score"]) for r in rows]

    # --- ratings ----------------------------------------------------------
    def upsert_rating(self, fit_id: int, rater_id: int, score: int, rated_at: int) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO ratings(fit_id, rater_id, score, rated_at) VALUES (?, ?, ?, ?)
                ON CONFLICT(fit_id, rater_id) DO UPDATE SET score = excluded.score, rated_at = excluded.rated_at
                """,
                (fit_id, rater_id, score, rated_at),
            )

    def fit_ratings(self, fit_id: int) -> List[sqlite3.Row]:
        return self.conn.execute(
            "SELECT rater_id, score FROM ratings WHERE fit_id = ? ORDER BY score DESC, rated_at ASC", (fit_id,)
        ).fetchall()

    def get_rating(self, fit_id: int, rater_id: int) -> Optional[int]:
        row = self.conn.execute(
            "SELECT score FROM ratings WHERE fit_id = ? AND rater_id = ?", (fit_id, rater_id)
        ).fetchone()
        return row["score"] if row else None

    # --- comments ---------------------------------------------------------
    def add_comment(self, fit_id: int, message_id: int, author_id: int, content: str, created_at: int) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO comments(fit_id, message_id, author_id, content, created_at) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(message_id) DO NOTHING
                """,
                (fit_id, message_id, author_id, content, created_at),
            )

    def edit_comment(self, message_id: int, content: str, edited_at: int) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE comments SET content = ?, edited_at = ? WHERE message_id = ?",
                (content, edited_at, message_id),
            )

    def fit_comments(self, fit_id: int) -> List[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM comments WHERE fit_id = ? ORDER BY created_at ASC", (fit_id,)
        ).fetchall()

    # --- posted leaderboards ---------------------------------------------
    def board_posted(self, kind: str, period_key: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM posted_boards WHERE kind = ? AND period_key = ?", (kind, period_key)
        ).fetchone()
        return row is not None

    def mark_board_posted(self, kind: str, period_key: str, posted_at: int) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO posted_boards(kind, period_key, posted_at) VALUES (?, ?, ?)",
                (kind, period_key, posted_at),
            )

    def ratings_closed_for_year(self, year: int) -> bool:
        """Ratings for a year's fits close once that year's leaderboard is posted."""
        return self.board_posted("year", str(year))
