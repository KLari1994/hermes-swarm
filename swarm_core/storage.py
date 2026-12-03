"""Profile-scoped SQLite & JSON storage for Hermes Swarm.

Uses Hermes's public ``plugins.plugin_storage`` when available, with an environment-variable
override (``HERMES_SWARM_DATA_DIR``) so unit tests run completely isolated.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from .roles import default_settings, sanitize_settings

PLUGIN_ID = "hermes-swarm"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS swarms (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    goal_title TEXT NOT NULL DEFAULT '',
    goal_line TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    coordinator_session_id TEXT NOT NULL DEFAULT '',
    coordinator_provider TEXT NOT NULL DEFAULT '',
    coordinator_model TEXT NOT NULL DEFAULT '',
    cwd TEXT NOT NULL DEFAULT '',
    plan_json TEXT NOT NULL DEFAULT '{}',
    rev INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS channels (
    swarm_id TEXT NOT NULL,
    name TEXT NOT NULL,
    topic TEXT NOT NULL DEFAULT '',
    archived INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    PRIMARY KEY (swarm_id, name),
    FOREIGN KEY (swarm_id) REFERENCES swarms(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS workers (
    id TEXT PRIMARY KEY,
    swarm_id TEXT NOT NULL,
    name TEXT NOT NULL,
    role_id TEXT NOT NULL DEFAULT 'builder',
    piece TEXT NOT NULL DEFAULT '',
    brief TEXT NOT NULL DEFAULT '',
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    reasoning_effort TEXT NOT NULL DEFAULT '',
    toolsets_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'waiting',
    channel TEXT NOT NULL DEFAULT 'main',
    subagent_id TEXT NOT NULL DEFAULT '',
    handle_json TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    api_calls INTEGER NOT NULL DEFAULT 0,
    duration_seconds REAL NOT NULL DEFAULT 0.0,
    last_read_seq INTEGER NOT NULL DEFAULT 0,
    target_type TEXT NOT NULL DEFAULT 'model',
    target_label TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    UNIQUE (swarm_id, name),
    FOREIGN KEY (swarm_id) REFERENCES swarms(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS board_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    swarm_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    channel TEXT NOT NULL DEFAULT 'main',
    author TEXT NOT NULL,
    mentions_json TEXT NOT NULL DEFAULT '[]',
    body TEXT NOT NULL,
    is_done INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    UNIQUE (swarm_id, seq),
    FOREIGN KEY (swarm_id) REFERENCES swarms(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reel_frames (
    id TEXT PRIMARY KEY,
    swarm_id TEXT NOT NULL,
    seq INTEGER NOT NULL DEFAULT 0,
    author TEXT NOT NULL DEFAULT 'coordinator',
    path TEXT NOT NULL,
    caption TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    FOREIGN KEY (swarm_id) REFERENCES swarms(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_board_swarm_seq ON board_messages (swarm_id, seq);
CREATE INDEX IF NOT EXISTS idx_workers_swarm ON workers (swarm_id, created_at);
CREATE INDEX IF NOT EXISTS idx_reel_swarm ON reel_frames (swarm_id, created_at);
"""


def get_data_dir() -> Path:
    """Resolve profile-scoped plugin data directory on every call (never cache across profiles)."""
    override = os.environ.get("HERMES_SWARM_DATA_DIR", "").strip()
    if override:
        path = Path(override).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return path
    try:
        from plugins.plugin_storage import plugin_data_dir

        return plugin_data_dir(PLUGIN_ID)
    except Exception:
        fallback = Path.home() / ".hermes" / "plugin-data" / PLUGIN_ID
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def _open_connection(db_path: Path) -> sqlite3.Connection:
    override = os.environ.get("HERMES_SWARM_DATA_DIR", "").strip()
    if not override:
        try:
            from plugins.plugin_storage import plugin_db

            conn = plugin_db(PLUGIN_ID, "swarm.db")
            conn.row_factory = sqlite3.Row
            return conn
        except Exception:
            pass
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.Error:
        pass
    return conn


class SwarmStore:
    """Thread-safe persistence layer keyed per Hermes profile data directory."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._explicit_dir = data_dir
        self._lock = threading.RLock()
        self._initialized_paths: set[str] = set()

    @property
    def data_dir(self) -> Path:
        if self._explicit_dir is not None:
            self._explicit_dir.mkdir(parents=True, exist_ok=True)
            return self._explicit_dir
        return get_data_dir()

    @property
    def db_path(self) -> Path:
        return self.data_dir / "swarm.db"

    @property
    def settings_path(self) -> Path:
        return self.data_dir / "settings.json"

    @property
    def model_cache_path(self) -> Path:
        return self.data_dir / "models_cache.json"

    def connect(self) -> sqlite3.Connection:
        path = self.db_path
        conn = _open_connection(path)
        key = str(path.resolve())
        if key not in self._initialized_paths:
            with self._lock:
                if key not in self._initialized_paths:
                    conn.executescript(_SCHEMA_SQL)
                    # Non-destructive migration for existing v0.1.x swarm.db files
                    cols = {r["name"] for r in conn.execute("PRAGMA table_info(workers)").fetchall()}
                    if "target_type" not in cols:
                        conn.execute("ALTER TABLE workers ADD COLUMN target_type TEXT NOT NULL DEFAULT 'model'")
                    if "target_label" not in cols:
                        conn.execute("ALTER TABLE workers ADD COLUMN target_label TEXT NOT NULL DEFAULT ''")
                    conn.commit()
                    self._initialized_paths.add(key)
        return conn

    # ── Settings ─────────────────────────────────────────────────────────────

    def load_settings(self) -> dict[str, Any]:
        with self._lock:
            p = self.settings_path
            if not p.is_file():
                return default_settings()
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return default_settings()
            return sanitize_settings(raw)

    def save_settings(self, raw: dict[str, Any]) -> dict[str, Any]:
        clean = sanitize_settings(raw)
        clean["updated_at"] = time.time()
        with self._lock:
            p = self.settings_path
            tmp = p.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(clean, indent=2, sort_keys=False), encoding="utf-8")
            os.replace(tmp, p)
        return clean

    # ── Synced Model Catalog Cache (credential-free) ─────────────────────────

    def load_cached_models(self) -> dict[str, Any] | None:
        with self._lock:
            p = self.model_cache_path
            if not p.is_file():
                return None
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else None
            except (OSError, json.JSONDecodeError):
                return None

    def save_cached_models(self, payload: dict[str, Any]) -> dict[str, Any]:
        cleaned = _sanitize_model_catalog(payload)
        cleaned["synced_at"] = time.time()
        with self._lock:
            p = self.model_cache_path
            tmp = p.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(cleaned, indent=2), encoding="utf-8")
            os.replace(tmp, p)
        return cleaned

    # ── Global Revision Counter ──────────────────────────────────────────────

    def global_rev(self) -> int:
        with self._lock:
            conn = self.connect()
            try:
                row = conn.execute(
                    "SELECT COALESCE(SUM(rev), 0) AS total, COUNT(*) AS cnt FROM swarms"
                ).fetchone()
                settings_mtime = 0
                if self.settings_path.is_file():
                    settings_mtime = int(self.settings_path.stat().st_mtime * 10) % 1_000_000
                return int(row["total"]) * 1000 + int(row["cnt"]) + settings_mtime
            finally:
                conn.close()


def _sanitize_model_catalog(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip anything that isn't a public, credential-free provider/model descriptor."""
    providers_out: list[dict[str, Any]] = []
    for row in payload.get("providers") or []:
        if not isinstance(row, dict):
            continue
        slug = str(row.get("slug") or row.get("id") or "").strip()
        if not slug:
            continue
        models_raw = row.get("models") or []
        models_clean: list[dict[str, Any]] = []
        for m in models_raw:
            if isinstance(m, str) and m.strip():
                models_clean.append({"id": m.strip(), "label": m.strip()})
            elif isinstance(m, dict):
                mid = str(m.get("id") or m.get("model") or m.get("name") or "").strip()
                if mid:
                    models_clean.append({
                        "id": mid,
                        "label": str(m.get("label") or m.get("name") or mid).strip(),
                        "featured": bool(m.get("featured")),
                    })
        providers_out.append({
            "slug": slug,
            "name": str(row.get("name") or slug).strip(),
            "authenticated": bool(row.get("authenticated", True)),
            "is_current": bool(row.get("is_current", False)),
            "models": models_clean,
        })
    return {
        "current_provider": str(payload.get("provider") or payload.get("current_provider") or "").strip(),
        "current_model": str(payload.get("model") or payload.get("current_model") or "").strip(),
        "providers": providers_out,
    }
