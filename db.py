"""SQLite persistence for tasks, steps, sources, logs and reports."""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

_write_lock = threading.RLock()


def now() -> str:
    # SQLite's datetime('now') uses this format; keep timestamps comparable.
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def connection(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(db_path), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with _write_lock, connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                objective TEXT NOT NULL,
                norm_objective TEXT NOT NULL,
                status TEXT NOT NULL,
                mode TEXT NOT NULL,
                plan_json TEXT,
                report TEXT,
                error TEXT,
                current_step INTEGER DEFAULT 0,
                progress REAL DEFAULT 0.0,
                tool_calls INTEGER DEFAULT 0,
                stop_requested INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_norm ON tasks(norm_objective, status);
            CREATE TABLE IF NOT EXISTS steps (
                task_id TEXT NOT NULL,
                idx INTEGER NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                detail TEXT,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (task_id, idx)
            );
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                step_idx INTEGER NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                content TEXT NOT NULL,
                score REAL DEFAULT 0.0,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                level TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'member',
                created_at TEXT NOT NULL,
                last_login TEXT
            );
            CREATE TABLE IF NOT EXISTS auth_attempts (
                username TEXT PRIMARY KEY,
                failures INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT
            );
            CREATE TABLE IF NOT EXISTS knowledge (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                source TEXT NOT NULL,
                topic TEXT NOT NULL,
                published TEXT NOT NULL,
                summary TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                fetched_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_knowledge_topic ON knowledge(topic);
            CREATE INDEX IF NOT EXISTS idx_knowledge_fetched ON knowledge(fetched_at);
            CREATE TABLE IF NOT EXISTS knowledge_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        # Add the owner role to databases created before accounts existed.
        user_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "role" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'member'")
        # Normalize legacy ISO timestamps so SQLite datetime comparisons work.
        for table in ("tasks", "steps", "sources", "logs"):
            for column in ("created_at", "updated_at"):
                cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
                if column in cols:
                    conn.execute(
                        f"UPDATE {table} SET {column}=substr(replace({column},'T',' '),1,19) "
                        f"WHERE {column} LIKE '%T%'"
                    )


def create_task(db_path: Path, task_id: str, objective: str, norm: str, mode: str) -> None:
    ts = now()
    with _write_lock, connection(db_path) as conn:
        conn.execute(
            "INSERT INTO tasks (id,objective,norm_objective,status,mode,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
            (task_id, objective, norm, "queued", mode, ts, ts),
        )
        conn.execute(
            "INSERT INTO logs (task_id,level,message,created_at) VALUES (?,?,?,?)",
            (task_id, "INFO", "Task queued", ts),
        )


def get_task(db_path: Path, task_id: str) -> dict[str, Any] | None:
    with connection(db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None


def list_tasks(db_path: Path, limit: int = 25) -> list[dict[str, Any]]:
    with connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


def update_task(db_path: Path, task_id: str, **fields: Any) -> None:
    allowed = {
        "status", "plan_json", "report", "error", "current_step", "progress",
        "tool_calls", "stop_requested", "objective", "mode",
    }
    clean = {k: v for k, v in fields.items() if k in allowed}
    if not clean:
        return
    clean["updated_at"] = now()
    assignments = ", ".join(f"{k}=?" for k in clean)
    with _write_lock, connection(db_path) as conn:
        conn.execute(f"UPDATE tasks SET {assignments} WHERE id=?", (*clean.values(), task_id))


def find_recent_task(db_path: Path, norm: str, recent_seconds: int = 300) -> dict[str, Any] | None:
    """Prevent duplicate execution of an active or just-completed objective."""
    with connection(db_path) as conn:
        window = f"-{recent_seconds} seconds"
        row = conn.execute(
            """SELECT * FROM tasks WHERE norm_objective=?
               AND (created_at >= datetime('now', ?) OR updated_at >= datetime('now', ?))
               AND status IN ('queued','running','interrupted')
               ORDER BY created_at DESC LIMIT 1""",
            (norm, window, window),
        ).fetchone()
        return dict(row) if row else None


def add_step(db_path: Path, task_id: str, idx: int, title: str) -> None:
    with _write_lock, connection(db_path) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO steps (task_id,idx,title,status,updated_at) VALUES (?,?,?,'pending',?)",
            (task_id, idx, title, now()),
        )


def update_step(db_path: Path, task_id: str, idx: int, **fields: Any) -> None:
    allowed = {"status", "title", "detail"}
    clean = {k: v for k, v in fields.items() if k in allowed}
    if not clean:
        return
    clean["updated_at"] = now()
    assignments = ", ".join(f"{k}=?" for k in clean)
    with _write_lock, connection(db_path) as conn:
        conn.execute(
            f"UPDATE steps SET {assignments} WHERE task_id=? AND idx=?",
            (*clean.values(), task_id, idx),
        )


def list_steps(db_path: Path, task_id: str) -> list[dict[str, Any]]:
    with connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM steps WHERE task_id=? ORDER BY idx", (task_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def add_source(db_path: Path, task_id: str, step_idx: int, source: dict[str, Any]) -> None:
    with _write_lock, connection(db_path) as conn:
        conn.execute(
            """INSERT INTO sources (task_id,step_idx,title,url,content,score,created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (
                task_id, step_idx, str(source.get("title", ""))[:200],
                str(source.get("url", ""))[:500], str(source.get("content", ""))[:4000],
                float(source.get("score", 0) or 0), now(),
            ),
        )


def list_sources(db_path: Path, task_id: str) -> list[dict[str, Any]]:
    with connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM sources WHERE task_id=? ORDER BY id", (task_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def add_log(db_path: Path, task_id: str, level: str, message: str) -> None:
    safe = str(message)[:1000]
    with _write_lock, connection(db_path) as conn:
        conn.execute(
            "INSERT INTO logs (task_id,level,message,created_at) VALUES (?,?,?,?)",
            (task_id, level.upper(), safe, now()),
        )


def list_logs(db_path: Path, task_id: str, limit: int = 300) -> list[dict[str, Any]]:
    with connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM logs WHERE task_id=? ORDER BY id DESC LIMIT ?", (task_id, limit)
        ).fetchall()
        return [dict(r) for r in reversed(rows)]


def dump_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


# ---------- local news / knowledge library ----------

def upsert_knowledge(db_path: Path, item: dict[str, Any]) -> None:
    ts = now()
    with _write_lock, connection(db_path) as conn:
        conn.execute(
            """INSERT INTO knowledge
               (id,title,url,source,topic,published,summary,content,created_at,fetched_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 title=excluded.title, source=excluded.source, topic=excluded.topic,
                 published=excluded.published, summary=excluded.summary,
                 content=excluded.content, fetched_at=excluded.fetched_at""",
            (
                str(item["id"])[:100], str(item.get("title", ""))[:200],
                str(item.get("url", ""))[:500], str(item.get("source", ""))[:100],
                str(item.get("topic", ""))[:100], str(item.get("published", ""))[:50],
                str(item.get("summary", ""))[:1000], str(item.get("content", ""))[:4000],
                ts, ts,
            ),
        )


def list_knowledge(db_path: Path, topic: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    with connection(db_path) as conn:
        if topic and topic != "All":
            rows = conn.execute(
                "SELECT * FROM knowledge WHERE topic=? ORDER BY fetched_at DESC LIMIT ?",
                (topic, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM knowledge ORDER BY fetched_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]


_KNOWLEDGE_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "with",
    "is", "are", "was", "were", "be", "by", "from", "about", "latest",
    "news", "what", "why", "how", "update", "updates",
}


def search_knowledge(db_path: Path, query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Rank stored knowledge items by keyword overlap. No API key required."""
    terms = [
        t for t in re.findall(r"[\w]{2,}", (query or "").lower())
        if t not in _KNOWLEDGE_STOPWORDS
    ][:12]
    if not terms:
        return []
    rows = list_knowledge(db_path, limit=2000)
    scored: list[tuple[int, dict[str, Any]]] = []
    for row in rows:
        title = (row.get("title") or "").lower()
        topic = (row.get("topic") or "").lower()
        summary = (row.get("summary") or "").lower()
        content = (row.get("content") or "").lower()
        score = 0
        for term in terms:
            if term in title:
                score += 6
            if term in topic:
                score += 3
            if term in summary:
                score += 2
            elif term in content:
                score += 1
        if score:
            scored.append((score, row))
    scored.sort(key=lambda pair: (-pair[0], pair[1].get("fetched_at", "")), reverse=False)
    return [row for _, row in scored[:limit]]


def get_knowledge_meta(db_path: Path, key: str, default: str = "") -> str:
    with connection(db_path) as conn:
        row = conn.execute("SELECT value FROM knowledge_meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default


def set_knowledge_meta(db_path: Path, key: str, value: str) -> None:
    with _write_lock, connection(db_path) as conn:
        conn.execute(
            "INSERT INTO knowledge_meta (key,value) VALUES (?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)[:1000]),
        )


def prune_knowledge(db_path: Path, max_items: int) -> None:
    with _write_lock, connection(db_path) as conn:
        conn.execute(
            "DELETE FROM knowledge WHERE id IN "
            "(SELECT id FROM knowledge ORDER BY fetched_at DESC LIMIT -1 OFFSET ?)",
            (max(1, max_items),),
        )
