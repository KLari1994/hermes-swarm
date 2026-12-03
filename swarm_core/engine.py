"""Core Swarm Engine for Hermes Swarm.

Manages swarms, worker bots, shared message boards, channels, Antigravity-style plans/threads,
and real model-agnostic worker execution via Hermes's public ``PluginContext.subagent_lifecycle``.
"""

from __future__ import annotations

import base64
import contextvars
import json
import mimetypes
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .models import get_available_models
from .roles import (
    EXTERNAL_ADAPTERS,
    SWARM_TEMPLATES,
    TOOLSET_PRESETS,
    VALID_ACCESSORIES,
    find_role,
    find_template,
    normalize_role_id,
    resolve_toolsets_for_role,
)
from .storage import PLUGIN_ID, SwarmStore
from .targets import build_external_argv, build_profile_argv, get_available_targets, spawn_cli_process

_WORKER_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,23}$")
_RESERVED_NAMES = frozenset({"all", "coordinator", "user", "system"})
_MENTION_RE = re.compile(r"@(#?[a-z0-9][a-z0-9_-]{0,31})", re.IGNORECASE)
_DONE_RE = re.compile(r"(?:^|\s)\[done\](?:\s|$)", re.IGNORECASE)
_SCREENSHOT_RE = re.compile(r"^\s*Screenshot:\s*(.+?)\s*(?:\|\s*(.+?))?\s*$", re.IGNORECASE | re.MULTILINE)
_ALLOWED_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_MAX_IMAGE_BYTES = 6 * 1024 * 1024

VALID_WORKER_STATUSES = frozenset({"waiting", "working", "done", "failed", "stopped", "killed"})


def _now() -> float:
    return time.time()


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def extract_mentions(text: str) -> list[str]:
    seen: list[str] = []
    for match in _MENTION_RE.finditer(text or ""):
        token = match.group(1).lower()
        if token not in seen:
            seen.append(token)
    return seen


def validate_worker_name(raw: str) -> str:
    name = (raw or "").strip().lower()
    if not name or not _WORKER_NAME_RE.fullmatch(name):
        raise ValueError(
            "Worker name must be lowercase, start with a letter or digit, and be 1-24 chars of a-z, 0-9, -, _."
        )
    if name in _RESERVED_NAMES or name.startswith("coordinator-"):
        raise ValueError(f"Worker name {name!r} is reserved.")
    return name


def _broadcast(event: str, payload: dict[str, Any] | None = None) -> None:
    try:
        from hermes_cli.plugin_events import broadcast_plugin_event

        broadcast_plugin_event(PLUGIN_ID, event, payload or {})
    except Exception:
        pass


def _current_session_context(ctx: Any | None) -> tuple[str, str]:
    """Return (session_key, cwd) using public plugin APIs."""
    session_key = ""
    cwd = ""
    try:
        from gateway.session_context import get_session_env

        session_key = get_session_env("HERMES_SESSION_KEY", "") or ""
    except Exception:
        pass
    if ctx is not None:
        try:
            cwd = ctx.session_cwd() or ""
        except Exception:
            pass
    return session_key, cwd


def _parse_json(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        val = json.loads(raw)
        return val if val is not None else fallback
    except (TypeError, json.JSONDecodeError):
        return fallback


class SwarmEngine:
    """Thread-safe coordinator over SQLite state + live Hermes subagent handles."""

    def __init__(self, store: SwarmStore | None = None) -> None:
        self.store = store or SwarmStore()
        self._ctx_lock = threading.RLock()
        self._plugin_ctx: Any = None
        self._board_cond = threading.Condition()
        self._live_handles: dict[str, dict[str, Any]] = {}  # worker_id -> {"handle", "lifecycle", "started_at"}
        self._live_procs: dict[str, dict[str, Any]] = {}  # worker_id -> {"proc", "started_at", "cancelled"}

    def bind_context(self, ctx: Any) -> None:
        with self._ctx_lock:
            self._plugin_ctx = ctx

    @property
    def plugin_ctx(self) -> Any:
        with self._ctx_lock:
            return self._plugin_ctx

    def _bump_swarm_rev(self, conn, swarm_id: str) -> int:
        now = _now()
        conn.execute(
            "UPDATE swarms SET rev = rev + 1, updated_at = ? WHERE id = ?",
            (now, swarm_id),
        )
        row = conn.execute("SELECT rev FROM swarms WHERE id = ?", (swarm_id,)).fetchone()
        return int(row["rev"]) if row else 1

    # ── Settings & Models ────────────────────────────────────────────────────

    def get_settings(self) -> dict[str, Any]:
        settings = self.store.load_settings()
        return {
            **settings,
            "toolset_presets": TOOLSET_PRESETS,
            "templates": SWARM_TEMPLATES,
            "accessories": VALID_ACCESSORIES,
            "external_adapters": EXTERNAL_ADAPTERS,
        }

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        saved = self.store.save_settings(payload)
        _broadcast("settings.updated", {"updated_at": saved.get("updated_at")})
        return {
            **saved,
            "toolset_presets": TOOLSET_PRESETS,
            "templates": SWARM_TEMPLATES,
            "accessories": VALID_ACCESSORIES,
            "external_adapters": EXTERNAL_ADAPTERS,
        }

    def get_targets(self) -> dict[str, Any]:
        return get_available_targets()

    def export_swarm_markdown(self, swarm_id: str) -> str:
        snap = self.get_swarm_snapshot(swarm_id, include_messages=True, msg_limit=500)
        lines = [
            f"# Swarm Report: {snap['goal']['title']}",
            "",
            f"- **ID:** `{snap['id']}`",
            f"- **Status:** `{snap['status']}`",
            f"- **Coordinator Model:** `{snap['coordinator'].get('provider') or 'default'}/{snap['coordinator'].get('model') or 'default'}`",
        ]
        if snap["goal"].get("line"):
            lines.append(f"- **Goal:** {snap['goal']['line']}")
        if snap.get("cwd"):
            lines.append(f"- **Workspace:** `{snap['cwd']}`")
        lines.extend(["", "## Bots & Pieces", ""])
        if not snap["workers"]:
            lines.append("_No worker bots recorded._")
        else:
            lines.append("| Bot | Role | Model | Status | Piece |")
            lines.append("| --- | --- | --- | --- | --- |")
            for w in snap["workers"]:
                ml = f"{w['provider']}/{w['model']}".strip("/") or "inherit"
                lines.append(f"| `@{w['name']}` | `{w['role_id']}` | `{ml}` | `{w['status']}` | {w['piece']} |")
            lines.append("")
            for w in snap["workers"]:
                if w.get("summary") or w.get("error"):
                    lines.append(f"### @{w['name']} ({w['role_id']})")
                    lines.append(w["error"] if w.get("error") else w["summary"])
                    lines.append("")
        done_msgs = [m for m in snap["messages"] if m.get("is_done")]
        if done_msgs:
            lines.extend(["## Completed Milestones (`[done]`)", ""])
            for m in done_msgs:
                lines.append(f"- **#{m['seq']} `@{m['author']}`** (#{m['channel']}): {m['body']}")
        return "\n".join(lines).strip() + "\n"

    def get_models(self) -> dict[str, Any]:
        return get_available_models(self.store)

    def sync_models(self, payload: dict[str, Any]) -> dict[str, Any]:
        saved = self.store.save_cached_models(payload)
        return saved

    # ── Swarm Lifecycle ──────────────────────────────────────────────────────

    def create_swarm(
        self,
        title: str,
        *,
        goal_line: str = "",
        cwd: str = "",
        coordinator_provider: str = "",
        coordinator_model: str = "",
        template_id: str = "",
        starter_workers: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        clean_title = (title or "").strip()[:120]
        if not clean_title:
            raise ValueError("Swarm title is required.")

        session_id, active_cwd = _current_session_context(self.plugin_ctx)
        resolved_cwd = (cwd or active_cwd or "").strip()

        settings = self.store.load_settings()
        coord_role = find_role(settings, "coordinator")
        models_info = self.get_models()
        c_provider = (
            coordinator_provider
            or coord_role.get("provider")
            or models_info.get("current_provider")
            or ""
        )
        c_model = (
            coordinator_model
            or coord_role.get("model")
            or models_info.get("current_model")
            or ""
        )

        swarm_id = _new_id("swarm")
        now = _now()
        initial_plan = {
            "goal": {"title": clean_title, "line": (goal_line or "").strip()[:160]},
            "tasks": {},
            "threads": [],
            "attention": [],
            "milestones": [],
        }
        conn = self.store.connect()
        try:
            conn.execute(
                """
                INSERT INTO swarms (
                    id, title, goal_title, goal_line, status,
                    coordinator_session_id, coordinator_provider, coordinator_model,
                    cwd, plan_json, rev, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    swarm_id,
                    clean_title,
                    clean_title,
                    (goal_line or "").strip()[:160],
                    session_id,
                    c_provider,
                    c_model,
                    resolved_cwd,
                    json.dumps(initial_plan),
                    now,
                    now,
                ),
            )
            conn.execute(
                "INSERT INTO channels (swarm_id, name, topic, archived, created_at) VALUES (?, 'main', ?, 0, ?)",
                (swarm_id, "Swarm-wide decisions, handoffs, and final results", now),
            )
            conn.commit()
        finally:
            conn.close()

        self.post_board_message(
            swarm_id,
            author="coordinator",
            body=f"Swarm created: **{clean_title}**" + (f" — {goal_line.strip()}" if goal_line.strip() else ""),
            channel="main",
            steer_mentions=False,
        )

        if not starter_workers and template_id:
            tpl = find_template(template_id)
            if tpl:
                starter_workers = [
                    {
                        "name": w["name"],
                        "role": w["role"],
                        "piece": w["piece"],
                        "brief": f"{w['piece']} for goal: {clean_title}. Wait for coordinator instructions or start once briefed.",
                        "launch": False,
                    }
                    for w in tpl.get("workers", [])
                ]

        if starter_workers:
            for spec in starter_workers:
                if not isinstance(spec, dict) or not spec.get("name"):
                    continue
                self.add_worker(
                    swarm_id,
                    name=str(spec["name"]),
                    brief=str(spec.get("brief") or spec.get("piece") or "Standby for assignment."),
                    role=str(spec.get("role") or "builder"),
                    piece=str(spec.get("piece") or ""),
                    provider=str(spec.get("provider") or ""),
                    model=str(spec.get("model") or ""),
                    channel=str(spec.get("channel") or "main"),
                    launch=bool(spec.get("launch", False)),
                )

        _broadcast("changed", {"swarm_id": swarm_id, "reason": "swarm.created"})
        return self.get_swarm_snapshot(swarm_id)

    def resolve_active_swarm_id(self, swarm_id: str | None = None) -> str:
        if swarm_id and swarm_id.strip():
            return swarm_id.strip()
        conn = self.store.connect()
        try:
            row = conn.execute(
                "SELECT id FROM swarms WHERE status = 'active' ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
            if row:
                return str(row["id"])
            row = conn.execute("SELECT id FROM swarms ORDER BY updated_at DESC LIMIT 1").fetchone()
            if row:
                return str(row["id"])
        finally:
            conn.close()
        raise ValueError("No active swarm exists yet. Create one first with swarm_create.")

    def list_swarms(self, *, include_archived: bool = True) -> list[dict[str, Any]]:
        conn = self.store.connect()
        try:
            sql = "SELECT * FROM swarms"
            if not include_archived:
                sql += " WHERE status != 'archived'"
            sql += " ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'done' THEN 1 ELSE 2 END, updated_at DESC"
            rows = conn.execute(sql).fetchall()
            out: list[dict[str, Any]] = []
            for row in rows:
                sid = row["id"]
                w_rows = conn.execute("SELECT status FROM workers WHERE swarm_id = ?", (sid,)).fetchall()
                counts = {"total": len(w_rows), "working": 0, "waiting": 0, "done": 0, "failed": 0, "killed": 0}
                for w in w_rows:
                    st = w["status"]
                    if st in counts:
                        counts[st] += 1
                msg_cnt = conn.execute(
                    "SELECT COUNT(*) AS c FROM board_messages WHERE swarm_id = ?", (sid,)
                ).fetchone()["c"]
                out.append({
                    "id": sid,
                    "title": row["title"],
                    "goal_title": row["goal_title"],
                    "goal_line": row["goal_line"],
                    "status": row["status"],
                    "coordinator_provider": row["coordinator_provider"],
                    "coordinator_model": row["coordinator_model"],
                    "cwd": row["cwd"],
                    "rev": int(row["rev"]),
                    "created_at": float(row["created_at"]),
                    "updated_at": float(row["updated_at"]),
                    "worker_counts": counts,
                    "message_count": int(msg_cnt),
                })
            return out
        finally:
            conn.close()

    def update_swarm_title(self, swarm_id: str, title: str, goal_line: str | None = None) -> dict[str, Any]:
        clean = (title or "").strip()[:120]
        if not clean:
            raise ValueError("Title cannot be empty.")
        conn = self.store.connect()
        try:
            row = conn.execute("SELECT plan_json, goal_line FROM swarms WHERE id = ?", (swarm_id,)).fetchone()
            if not row:
                raise ValueError(f"Unknown swarm: {swarm_id}")
            plan = _parse_json(row["plan_json"], {})
            new_line = (goal_line.strip()[:160]) if goal_line is not None else row["goal_line"]
            plan["goal"] = {"title": clean, "line": new_line}
            conn.execute(
                "UPDATE swarms SET title = ?, goal_title = ?, goal_line = ?, plan_json = ? WHERE id = ?",
                (clean, clean, new_line, json.dumps(plan), swarm_id),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()
        _broadcast("changed", {"swarm_id": swarm_id, "reason": "swarm.title"})
        return self.get_swarm_snapshot(swarm_id)

    def update_plan(
        self,
        swarm_id: str,
        *,
        goal_title: str | None = None,
        goal_line: str | None = None,
        tasks: dict[str, str] | None = None,
        threads: list[dict[str, Any]] | None = None,
        attention: list[dict[str, Any]] | None = None,
        milestones: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        conn = self.store.connect()
        try:
            row = conn.execute(
                "SELECT title, goal_title, goal_line, plan_json FROM swarms WHERE id = ?", (swarm_id,)
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown swarm: {swarm_id}")
            plan = _parse_json(row["plan_json"], {})
            g_title = (goal_title.strip()[:120] if goal_title is not None else row["goal_title"]) or row["title"]
            g_line = goal_line.strip()[:160] if goal_line is not None else row["goal_line"]
            plan["goal"] = {"title": g_title, "line": g_line}
            if tasks is not None:
                merged = dict(plan.get("tasks") or {})
                for k, v in tasks.items():
                    merged[str(k)] = str(v)[:160]
                plan["tasks"] = merged
            if threads is not None:
                plan["threads"] = [
                    {
                        "id": str(t.get("id") or _new_id("t")),
                        "title": str(t.get("title") or "Workstream")[:64],
                        "goal": str(t.get("goal") or "")[:160],
                        "now": str(t.get("now") or "")[:120],
                        "tasks": [str(w) for w in (t.get("tasks") or t.get("workers") or [])],
                        "attention": [str(a) for a in (t.get("attention") or [])],
                    }
                    for t in threads
                    if isinstance(t, dict)
                ][:12]
            if attention is not None:
                plan["attention"] = [
                    {
                        "id": str(a.get("id") or _new_id("att")),
                        "kind": str(a.get("kind") or "decision"),
                        "severity": str(a.get("severity") or "med"),
                        "title": str(a.get("title") or "")[:120],
                        "why": str(a.get("why") or "")[:240],
                        "refs": list(a.get("refs") or []),
                    }
                    for a in attention
                    if isinstance(a, dict)
                ][:20]
            if milestones is not None:
                plan["milestones"] = [
                    {
                        "id": str(m.get("id") or _new_id("ms")),
                        "text": str(m.get("text") or "")[:180],
                        "refs": list(m.get("refs") or []),
                    }
                    for m in milestones
                    if isinstance(m, dict)
                ][:30]
            conn.execute(
                "UPDATE swarms SET title = ?, goal_title = ?, goal_line = ?, plan_json = ? WHERE id = ?",
                (g_title, g_title, g_line, json.dumps(plan), swarm_id),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()
        _broadcast("changed", {"swarm_id": swarm_id, "reason": "plan.updated"})
        return self.get_swarm_snapshot(swarm_id)

    def attach_coordinator_session(self, swarm_id: str, session_id: str) -> dict[str, Any]:
        sid = (session_id or "").strip()
        if not sid:
            raise ValueError("coordinator_session_id cannot be empty.")
        conn = self.store.connect()
        try:
            row = conn.execute("SELECT id FROM swarms WHERE id = ?", (swarm_id,)).fetchone()
            if not row:
                raise ValueError(f"Unknown swarm: {swarm_id}")
            conn.execute(
                "UPDATE swarms SET coordinator_session_id = ? WHERE id = ?",
                (sid, swarm_id),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()
        _broadcast("changed", {"swarm_id": swarm_id, "reason": "coordinator.attached"})
        return self.get_swarm_snapshot(swarm_id)

    def set_swarm_status(self, swarm_id: str, status: str, summary: str = "") -> dict[str, Any]:
        if status not in {"active", "done", "archived"}:
            raise ValueError(f"Invalid swarm status: {status!r}")
        conn = self.store.connect()
        try:
            row = conn.execute("SELECT id FROM swarms WHERE id = ?", (swarm_id,)).fetchone()
            if not row:
                raise ValueError(f"Unknown swarm: {swarm_id}")
            conn.execute("UPDATE swarms SET status = ? WHERE id = ?", (status, swarm_id))
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()
        if status == "done" and summary.strip():
            self.post_board_message(swarm_id, author="coordinator", body=f"[done] {summary.strip()}", steer_mentions=False)
        _broadcast("changed", {"swarm_id": swarm_id, "reason": f"swarm.{status}"})
        return self.get_swarm_snapshot(swarm_id)

    def delete_swarm(self, swarm_id: str) -> dict[str, Any]:
        # Cancel any live subagents for this swarm first
        conn = self.store.connect()
        try:
            workers = conn.execute("SELECT id FROM workers WHERE swarm_id = ?", (swarm_id,)).fetchall()
        finally:
            conn.close()
        for w in workers:
            self._cancel_live_handle(w["id"], reason="Swarm deleted")
        conn = self.store.connect()
        try:
            conn.execute("DELETE FROM swarms WHERE id = ?", (swarm_id,))
            conn.commit()
        finally:
            conn.close()
        _broadcast("changed", {"swarm_id": swarm_id, "reason": "swarm.deleted"})
        return {"deleted": True, "swarm_id": swarm_id}

    # ── Channels ─────────────────────────────────────────────────────────────

    def create_channel(self, swarm_id: str, name: str, topic: str = "") -> dict[str, Any]:
        clean = (name or "").strip().lstrip("#").lower()
        if not clean or not _WORKER_NAME_RE.fullmatch(clean):
            raise ValueError("Channel name must be lowercase alphanumeric/hyphen/underscore (1-24 chars).")
        now = _now()
        conn = self.store.connect()
        try:
            conn.execute(
                "INSERT OR IGNORE INTO channels (swarm_id, name, topic, archived, created_at) VALUES (?, ?, ?, 0, ?)",
                (swarm_id, clean, (topic or "").strip()[:160], now),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()
        _broadcast("changed", {"swarm_id": swarm_id, "reason": "channel.created"})
        return {"swarm_id": swarm_id, "name": clean, "topic": topic.strip()}

    # ── Workers ──────────────────────────────────────────────────────────────

    def add_worker(
        self,
        swarm_id: str,
        *,
        name: str,
        brief: str,
        role: str = "builder",
        piece: str = "",
        provider: str = "",
        model: str = "",
        reasoning_effort: str = "",
        channel: str = "main",
        launch: bool = True,
        target_type: str = "",
        target_profile: str = "",
        external_adapter: str = "",
        external_command: str = "",
    ) -> dict[str, Any]:
        clean_name = validate_worker_name(name)
        clean_brief = (brief or "").strip()
        if not clean_brief:
            raise ValueError("Worker brief is required.")

        settings = self.store.load_settings()
        role_spec = find_role(settings, role)
        role_id = role_spec["id"]
        defaults = settings.get("defaults") or {}
        max_concurrent = int(defaults.get("max_concurrent_workers", 4))

        clean_channel = (channel or defaults.get("default_channel") or "main").strip().lstrip("#").lower() or "main"

        resolved_target_type = (target_type or role_spec.get("target_type") or "model").strip().lower()
        if resolved_target_type not in {"model", "profile", "external"}:
            resolved_target_type = "model"
        resolved_profile = (target_profile or role_spec.get("target_profile") or "").strip()
        resolved_ext_adapter = (external_adapter or role_spec.get("external_adapter") or "").strip().lower()
        resolved_ext_cmd = (external_command or role_spec.get("external_command") or "").strip()

        resolved_provider = (provider or role_spec.get("provider") or "").strip()
        resolved_model = (model or role_spec.get("model") or "").strip()
        resolved_effort = (reasoning_effort or role_spec.get("reasoning_effort") or "").strip()
        toolsets = resolve_toolsets_for_role(role_spec)

        if resolved_target_type == "profile" and resolved_profile:
            target_label = f"profile:{resolved_profile}"
        elif resolved_target_type == "external":
            target_label = f"ext:{resolved_ext_adapter or 'custom'}"
        else:
            resolved_target_type = "model"
            target_label = f"{resolved_provider}/{resolved_model}".strip("/")

        clean_piece = (piece or clean_brief.splitlines()[0][:88]).strip()
        worker_id = _new_id("w")
        now = _now()

        conn = self.store.connect()
        try:
            swarm_row = conn.execute("SELECT id, plan_json, cwd FROM swarms WHERE id = ?", (swarm_id,)).fetchone()
            if not swarm_row:
                raise ValueError(f"Unknown swarm: {swarm_id}")
            swarm_cwd = swarm_row["cwd"] or ""
            exists = conn.execute(
                "SELECT id FROM workers WHERE swarm_id = ? AND name = ?", (swarm_id, clean_name)
            ).fetchone()
            if exists:
                raise ValueError(
                    f"Worker {clean_name!r} already exists in this swarm. "
                    f"Use swarm_assign_worker to retry or give a follow-up turn to an existing worker, "
                    f"or pick a new name (e.g. {clean_name}-2)."
                )
            active_working = conn.execute(
                "SELECT COUNT(*) AS c FROM workers WHERE swarm_id = ? AND status = 'working'", (swarm_id,)
            ).fetchone()["c"]
            if launch and active_working >= max_concurrent:
                raise ValueError(
                    f"Max concurrent working bots ({max_concurrent}) reached. Wait for one to finish or raise the limit in Settings → Plugins → Swarm."
                )

            conn.execute(
                "INSERT OR IGNORE INTO channels (swarm_id, name, topic, archived, created_at) VALUES (?, ?, '', 0, ?)",
                (swarm_id, clean_channel, now),
            )
            conn.execute(
                """
                INSERT INTO workers (
                    id, swarm_id, name, role_id, piece, brief,
                    provider, model, reasoning_effort, toolsets_json,
                    status, channel, target_type, target_label, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'waiting', ?, ?, ?, ?, ?)
                """,
                (
                    worker_id,
                    swarm_id,
                    clean_name,
                    role_id,
                    clean_piece,
                    clean_brief,
                    resolved_provider,
                    resolved_model,
                    resolved_effort,
                    json.dumps(list(toolsets) if toolsets else []),
                    clean_channel,
                    resolved_target_type,
                    target_label,
                    now,
                    now,
                ),
            )
            plan = _parse_json(swarm_row["plan_json"], {})
            tasks_map = dict(plan.get("tasks") or {})
            tasks_map[clean_name] = clean_piece
            plan["tasks"] = tasks_map
            conn.execute("UPDATE swarms SET plan_json = ? WHERE id = ?", (json.dumps(plan), swarm_id))
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()

        brief_msg = self.post_board_message(
            swarm_id,
            author="coordinator",
            body=f"@{clean_name} [{role_id}] {clean_brief}",
            channel=clean_channel,
            steer_mentions=False,
        )

        launch_info: dict[str, Any] = {"launched": False, "reason": "launch=False"}
        if launch:
            launch_info = self._dispatch_worker_run(
                swarm_id=swarm_id,
                worker_id=worker_id,
                name=clean_name,
                role_spec=role_spec,
                piece=clean_piece,
                brief=clean_brief,
                channel=clean_channel,
                brief_seq=brief_msg["seq"],
                cwd=swarm_cwd,
                target_type=resolved_target_type,
                target_profile=resolved_profile,
                external_adapter=resolved_ext_adapter,
                external_command=resolved_ext_cmd,
                provider=resolved_provider,
                model=resolved_model,
                reasoning_effort=resolved_effort,
                toolsets=toolsets,
            )

        _broadcast("changed", {"swarm_id": swarm_id, "worker": clean_name, "reason": "worker.added"})
        worker_snap = self.get_worker(swarm_id, clean_name)
        return {
            "worker": worker_snap,
            "brief_seq": brief_msg["seq"],
            "execution": launch_info,
        }

    def _dispatch_worker_run(
        self,
        *,
        swarm_id: str,
        worker_id: str,
        name: str,
        role_spec: dict[str, Any],
        piece: str,
        brief: str,
        channel: str,
        brief_seq: int,
        cwd: str = "",
        target_type: str = "model",
        target_profile: str = "",
        external_adapter: str = "",
        external_command: str = "",
        provider: str = "",
        model: str = "",
        reasoning_effort: str = "",
        toolsets: tuple[str, ...] | None = None,
        extra_context: str = "",
    ) -> dict[str, Any]:
        ttype = (target_type or "model").strip().lower()
        if ttype == "profile" and target_profile:
            return self._launch_cli_worker(
                swarm_id=swarm_id,
                worker_id=worker_id,
                name=name,
                role_spec=role_spec,
                piece=piece,
                brief=brief,
                channel=channel,
                brief_seq=brief_seq,
                cwd=cwd,
                target_type="profile",
                target_profile=target_profile,
                provider=provider,
                model=model,
                reasoning_effort=reasoning_effort,
                extra_context=extra_context,
            )
        if ttype == "external":
            return self._launch_cli_worker(
                swarm_id=swarm_id,
                worker_id=worker_id,
                name=name,
                role_spec=role_spec,
                piece=piece,
                brief=brief,
                channel=channel,
                brief_seq=brief_seq,
                cwd=cwd,
                target_type="external",
                external_adapter=external_adapter or "claude",
                external_command=external_command,
                extra_context=extra_context,
            )
        return self._launch_worker_subagent(
            swarm_id=swarm_id,
            worker_id=worker_id,
            name=name,
            role_spec=role_spec,
            piece=piece,
            brief=brief,
            provider=provider,
            model=model,
            channel=channel,
            toolsets=toolsets,
            brief_seq=brief_seq,
            extra_context=extra_context,
        )

    def _build_worker_prompt(
        self,
        *,
        swarm_id: str,
        name: str,
        role_spec: dict[str, Any],
        piece: str,
        brief: str,
        channel: str,
        brief_seq: int,
        extra_context: str = "",
        target_type: str = "model",
    ) -> tuple[str, str]:
        role_instr = (role_spec.get("instructions") or "").strip()
        goal = (
            f"You are swarm worker @{name} (role: {role_spec.get('label', role_spec.get('id'))}) "
            f"in Hermes Swarm `{swarm_id}` (channel: #{channel}).\n"
            f"Your piece: {piece}\n\n"
            f"Assignment (Board #{brief_seq}):\n{brief}"
        )
        context_parts = [
            f"SWARM_ID={swarm_id}",
            f"WORKER_NAME={name}",
            f"ROLE={role_spec.get('id')}",
            f"CHANNEL={channel}",
        ]
        if role_instr:
            context_parts.append(f"Role guidance: {role_instr}")
        if target_type == "model":
            context_parts.append(
                "Swarm Board Protocol:\n"
                f"- To share updates, questions, or handoffs, call `swarm_post_message(swarm_id='{swarm_id}', author='{name}', channel='{channel}', text='...')`.\n"
                f"- To inspect earlier board posts referenced by #seq, call `swarm_read_board(swarm_id='{swarm_id}', since=0)`.\n"
                "- For visual/UI changes, flag screenshots on their own line as `Screenshot: /absolute/path.png | short caption` so they appear in the Progress Reel.\n"
                "- Always prefix @mentions (`@coordinator`, `@<peer>`) so the recipient sees your post.\n"
                "- When finished, post `@coordinator [done] <concise summary of results/files/checks>` to the board AND return the same concise summary as your final response."
            )
        else:
            context_parts.append(
                "Swarm Output Protocol:\n"
                "- You are running as an isolated specialist worker; your final response will be posted automatically to the Swarm Board as `@coordinator [done]`.\n"
                "- For visual/UI changes, include any screenshot on its own line as `Screenshot: /absolute/path.png | short caption` so it appears in the Swarm Progress Reel.\n"
                "- Keep your final response self-contained with concrete file paths, findings, or verification results."
            )
        if extra_context:
            context_parts.append(extra_context)
        return goal, "\n\n".join(context_parts)

    def _launch_cli_worker(
        self,
        *,
        swarm_id: str,
        worker_id: str,
        name: str,
        role_spec: dict[str, Any],
        piece: str,
        brief: str,
        channel: str,
        brief_seq: int,
        cwd: str = "",
        target_type: str = "profile",
        target_profile: str = "",
        external_adapter: str = "",
        external_command: str = "",
        provider: str = "",
        model: str = "",
        reasoning_effort: str = "",
        extra_context: str = "",
    ) -> dict[str, Any]:
        goal, ctx_text = self._build_worker_prompt(
            swarm_id=swarm_id,
            name=name,
            role_spec=role_spec,
            piece=piece,
            brief=brief,
            channel=channel,
            brief_seq=brief_seq,
            extra_context=extra_context,
            target_type=target_type,
        )
        full_prompt = f"{goal}\n\n{ctx_text}"
        try:
            if target_type == "profile":
                argv = build_profile_argv(
                    target_profile,
                    cwd=cwd,
                    provider=provider,
                    model=model,
                    reasoning_effort=reasoning_effort,
                )
                stdin_text: str | None = full_prompt
                label = f"profile:{target_profile}"
            else:
                argv, stdin_text = build_external_argv(
                    external_adapter,
                    full_prompt,
                    custom_command=external_command,
                )
                label = f"ext:{external_adapter or 'custom'}"
            proc = spawn_cli_process(argv, cwd=cwd)
        except Exception as exc:
            self._mark_worker_launch_error(swarm_id, worker_id, str(exc))
            return {"launched": False, "reason": str(exc)}

        now = _now()
        conn = self.store.connect()
        try:
            conn.execute(
                """
                UPDATE workers
                SET status = 'working', target_type = ?, target_label = ?,
                    subagent_id = ?, error = '', updated_at = ?
                WHERE id = ?
                """,
                (target_type, label, f"pid-{proc.pid}", now, worker_id),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()

        entry = {"proc": proc, "started_at": now, "cancelled": False}
        with self._ctx_lock:
            self._live_procs[worker_id] = entry

        watcher = threading.Thread(
            target=self._watch_cli_process,
            args=(swarm_id, worker_id, name, channel, proc, stdin_text, entry),
            name=f"hermes-swarm-cli-{name}",
            daemon=True,
        )
        watcher.start()
        return {"launched": True, "target_type": target_type, "target_label": label, "pid": proc.pid}

    def _watch_cli_process(
        self,
        swarm_id: str,
        worker_id: str,
        name: str,
        channel: str,
        proc,
        stdin_text: str | None,
        entry: dict[str, Any],
    ) -> None:
        started = entry["started_at"]
        try:
            stdout, stderr = proc.communicate(input=stdin_text, timeout=900)
            rc = proc.returncode
        except Exception as exc:
            stdout, stderr, rc = "", str(exc), 1
            try:
                proc.kill()
            except Exception:
                pass
        with self._ctx_lock:
            self._live_procs.pop(worker_id, None)

        duration = round(_now() - started, 1)
        cancelled = bool(entry.get("cancelled"))
        summary = (stdout or "").strip()
        err_text = (stderr or "").strip() if rc != 0 else ""

        if cancelled:
            new_status = "stopped"
        elif rc == 0:
            new_status = "done"
        else:
            new_status = "failed"
            if not err_text:
                err_text = f"Process exited with code {rc}"

        already_killed = False
        conn = self.store.connect()
        try:
            row = conn.execute("SELECT status FROM workers WHERE id = ?", (worker_id,)).fetchone()
            if not row:
                return
            if row["status"] == "killed":
                already_killed = True
        finally:
            conn.close()

        # Post auto-summary BEFORE marking worker non-working so wait_for_board never races
        # and returns all_idle before the [done]/[error] message lands on the board.
        settings = self.store.load_settings()
        auto_post = bool((settings.get("defaults") or {}).get("auto_post_worker_summary", True))
        if not already_killed and auto_post:
            if new_status == "done":
                body = f"@coordinator [done] {summary}" if summary else "@coordinator [done] Completed."
                self.post_board_message(swarm_id, author=name, body=body[:6000], channel=channel, steer_mentions=False)
            elif new_status == "failed":
                self.post_board_message(
                    swarm_id, author=name, body=f"@coordinator [error] {err_text[:2000]}", channel=channel, steer_mentions=False
                )

        if not already_killed:
            conn = self.store.connect()
            try:
                conn.execute(
                    """
                    UPDATE workers
                    SET status = ?, summary = ?, error = ?, api_calls = api_calls + 1,
                        duration_seconds = duration_seconds + ?, updated_at = ?
                    WHERE id = ? AND status != 'killed'
                    """,
                    (new_status, summary[:8000], err_text[:1000], duration, _now(), worker_id),
                )
                self._bump_swarm_rev(conn, swarm_id)
                conn.commit()
            finally:
                conn.close()

        with self._board_cond:
            self._board_cond.notify_all()
        _broadcast("changed", {"swarm_id": swarm_id, "worker": name, "status": new_status, "reason": "worker.finished"})

    def _launch_worker_subagent(
        self,
        *,
        swarm_id: str,
        worker_id: str,
        name: str,
        role_spec: dict[str, Any],
        piece: str,
        brief: str,
        provider: str,
        model: str,
        channel: str,
        toolsets: tuple[str, ...] | None,
        brief_seq: int,
        extra_context: str = "",
    ) -> dict[str, Any]:
        ctx = self.plugin_ctx
        if ctx is None:
            return {"launched": False, "reason": "No active Hermes plugin context (worker queued as waiting)."}
        try:
            lifecycle = ctx.subagent_lifecycle
        except Exception as exc:
            return {"launched": False, "reason": f"Subagent lifecycle unavailable: {exc}"}
        if lifecycle is None:
            return {"launched": False, "reason": "Subagent lifecycle is not available in this context."}

        goal, context_text = self._build_worker_prompt(
            swarm_id=swarm_id,
            name=name,
            role_spec=role_spec,
            piece=piece,
            brief=brief,
            channel=channel,
            brief_seq=brief_seq,
            extra_context=extra_context,
        )

        req_payload: dict[str, Any] = {
            "goal": goal,
            "context": context_text,
            "role": "leaf",
            "correlation_id": f"{swarm_id}:{name}:{_new_id('c')}",
            "metadata": {
                "plugin": PLUGIN_ID,
                "swarm_id": swarm_id,
                "worker_name": name,
                "role_id": role_spec.get("id", "builder"),
            },
        }
        if provider:
            req_payload["provider"] = provider
        if model:
            req_payload["model"] = model
        if toolsets:
            req_payload["allowed_toolsets"] = tuple(toolsets)

        try:
            handle = lifecycle.launch(req_payload)
        except Exception as exc:
            # If toolset narrowing fails because a parent session doesn't expose one of the preset toolsets,
            # retry cleanly with inherited parent toolsets so the user's swarm still runs.
            if toolsets and "toolset" in str(exc).lower():
                req_payload.pop("allowed_toolsets", None)
                try:
                    handle = lifecycle.launch(req_payload)
                except Exception as exc2:
                    self._mark_worker_launch_error(swarm_id, worker_id, str(exc2))
                    return {"launched": False, "reason": str(exc2)}
            else:
                self._mark_worker_launch_error(swarm_id, worker_id, str(exc))
                return {"launched": False, "reason": str(exc)}

        actual_provider = getattr(handle, "provider", None) or provider
        actual_model = getattr(handle, "model", None) or model
        subagent_id = getattr(handle, "subagent_id", "") or ""
        handle_dict = handle.to_dict() if hasattr(handle, "to_dict") else {"subagent_id": subagent_id}

        now = _now()
        conn = self.store.connect()
        try:
            conn.execute(
                """
                UPDATE workers
                SET status = 'working', provider = ?, model = ?, subagent_id = ?,
                    handle_json = ?, error = '', updated_at = ?
                WHERE id = ?
                """,
                (actual_provider or "", actual_model or "", subagent_id, json.dumps(handle_dict), now, worker_id),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()

        # Snapshot the active execution Context (including Hermes's _ACTIVE_PARENT_AGENT
        # and profile/secret scope ContextVars!) so background wait(), result(), steer(),
        # and cancel() all pass SubagentLifecycleService's parent-session ownership check.
        watch_ctx = contextvars.copy_context()
        control_ctx = contextvars.copy_context()

        with self._ctx_lock:
            self._live_handles[worker_id] = {
                "handle": handle,
                "lifecycle": lifecycle,
                "started_at": now,
                "control_ctx": control_ctx,
            }

        watcher = threading.Thread(
            target=watch_ctx.run,
            args=(self._watch_worker_completion, swarm_id, worker_id, name, channel, lifecycle, handle),
            name=f"hermes-swarm-watch-{name}",
            daemon=True,
        )
        watcher.start()
        return {
            "launched": True,
            "subagent_id": subagent_id,
            "provider": actual_provider or "",
            "model": actual_model or "",
        }

    def _mark_worker_launch_error(self, swarm_id: str, worker_id: str, reason: str) -> None:
        # "No active Hermes parent session" is normal when triggered outside a chat turn (e.g. Desktop UI);
        # keep worker `waiting` with diagnostic note instead of `failed`.
        no_parent = "no active hermes parent session" in reason.lower()
        status = "waiting" if no_parent else "failed"
        conn = self.store.connect()
        try:
            conn.execute(
                "UPDATE workers SET status = ?, error = ?, updated_at = ? WHERE id = ?",
                (status, "" if no_parent else reason[:500], _now(), worker_id),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()
        _broadcast("changed", {"swarm_id": swarm_id, "reason": "worker.launch_status"})

    def _watch_worker_completion(
        self,
        swarm_id: str,
        worker_id: str,
        name: str,
        channel: str,
        lifecycle: Any,
        handle: Any,
    ) -> None:
        started = _now()
        wait_state = None
        wait_diag = ""
        try:
            wait_state = lifecycle.wait(handle)
            wait_diag = getattr(wait_state, "diagnostic", None) or ""
            res = lifecycle.result(handle)
        except Exception as exc:
            res = None
            err_text = str(exc)
            term_state = "FAILED"
        else:
            term_val = getattr(res, "terminal_state", None)
            term_state = getattr(term_val, "value", str(term_val or "FAILED")).upper()
            if term_state == "UNKNOWN" and wait_state is not None:
                ws_val = getattr(wait_state, "state", None)
                ws_str = getattr(ws_val, "value", str(ws_val or "")).upper()
                if ws_str and ws_str != "UNKNOWN":
                    term_state = ws_str
            err_msg = getattr(res, "error_message", None) or ""
            err_cls = getattr(res, "error_classification", None) or ""
            err_text = err_msg or (f"{err_cls}: {wait_diag}".strip(": ") if (err_cls or wait_diag) else "")

        with self._ctx_lock:
            self._live_handles.pop(worker_id, None)

        summary = (getattr(res, "summary", None) or "").strip() if res is not None else ""
        usage = getattr(res, "usage_metadata", None) or {}
        tool_exec = getattr(res, "tool_execution_summary", None) or {}
        api_calls = int(usage.get("api_calls", 0) or 0)
        duration = float(tool_exec.get("duration_seconds", 0.0) or (_now() - started))

        if term_state == "SUCCEEDED":
            new_status = "done"
        elif term_state in {"CANCELLED", "INTERRUPTED"}:
            new_status = "stopped"
        else:
            new_status = "failed"

        already_killed = False
        already_posted_done = False
        conn = self.store.connect()
        try:
            row = conn.execute("SELECT status FROM workers WHERE id = ?", (worker_id,)).fetchone()
            if not row:
                return
            if row["status"] == "killed":
                already_killed = True
            done_row = conn.execute(
                "SELECT id FROM board_messages WHERE swarm_id = ? AND author = ? AND is_done = 1 AND created_at >= ? LIMIT 1",
                (swarm_id, name, started - 1.0),
            ).fetchone()
            already_posted_done = done_row is not None
        finally:
            conn.close()

        # Post auto-summary BEFORE marking worker non-working so wait_for_board never races
        # and returns all_idle before the [done]/[error] message lands on the board.
        settings = self.store.load_settings()
        auto_post = bool((settings.get("defaults") or {}).get("auto_post_worker_summary", True))
        if not already_killed and auto_post:
            if new_status == "done" and not already_posted_done:
                body = f"@coordinator [done] {summary}" if summary else "@coordinator [done] Task finished."
                self.post_board_message(swarm_id, author=name, body=body[:6000], channel=channel, steer_mentions=False)
            elif new_status == "failed":
                body = f"@coordinator [error] {err_text or 'Worker failed without details.'}"
                self.post_board_message(swarm_id, author=name, body=body[:2000], channel=channel, steer_mentions=False)

        if not already_killed:
            conn = self.store.connect()
            try:
                conn.execute(
                    """
                    UPDATE workers
                    SET status = ?, summary = ?, error = ?, api_calls = api_calls + ?,
                        duration_seconds = duration_seconds + ?, updated_at = ?
                    WHERE id = ? AND status != 'killed'
                    """,
                    (new_status, summary[:8000], err_text[:1000], api_calls, duration, _now(), worker_id),
                )
                self._bump_swarm_rev(conn, swarm_id)
                conn.commit()
            finally:
                conn.close()

        with self._board_cond:
            self._board_cond.notify_all()
        _broadcast("changed", {"swarm_id": swarm_id, "worker": name, "status": new_status, "reason": "worker.finished"})

    def switch_worker_model(
        self,
        swarm_id: str,
        name: str,
        *,
        provider: str = "",
        model: str = "",
        reasoning_effort: str | None = None,
        relaunch: bool = False,
        reason: str = "",
    ) -> dict[str, Any]:
        clean_name = name.strip().lower()
        conn = self.store.connect()
        try:
            row = conn.execute(
                "SELECT * FROM workers WHERE swarm_id = ? AND name = ?", (swarm_id, clean_name)
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown worker {clean_name!r} in swarm {swarm_id}.")
            if row["status"] == "killed":
                raise ValueError(f"Worker {clean_name!r} is killed; add a new worker instead.")
            swarm_row = conn.execute("SELECT cwd FROM swarms WHERE id = ?", (swarm_id,)).fetchone()
            swarm_cwd = (swarm_row["cwd"] if swarm_row else "") or ""
            new_provider = provider.strip()
            new_model = model.strip()
            new_effort = row["reasoning_effort"] if reasoning_effort is None else reasoning_effort.strip()
            keys = row.keys()
            w_target_type = (row["target_type"] if "target_type" in keys else "model") or "model"
            w_target_label = (row["target_label"] if "target_label" in keys else "") or ""
            if w_target_type == "model":
                w_target_label = f"{new_provider}/{new_model}".strip("/")
            conn.execute(
                "UPDATE workers SET provider = ?, model = ?, reasoning_effort = ?, target_label = ?, updated_at = ? WHERE id = ?",
                (new_provider, new_model, new_effort, w_target_label, _now(), row["id"]),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
            worker_id = row["id"]
            role_id = row["role_id"]
            piece = row["piece"]
            brief = row["brief"]
            channel = row["channel"]
        finally:
            conn.close()

        label = f"{new_provider}/{new_model}".strip("/") or "inherit active model"
        note = f"Switched @{clean_name}'s model to `{label}`" + (f" ({reason.strip()})" if reason.strip() else "")
        msg = self.post_board_message(swarm_id, author="coordinator", body=note, channel=channel, steer_mentions=False)

        relaunch_info: dict[str, Any] = {"relaunched": False}
        if relaunch:
            self._cancel_live_handle(worker_id, reason="Switching model and relaunching")
            settings = self.store.load_settings()
            role_spec = find_role(settings, role_id)
            toolsets = resolve_toolsets_for_role(role_spec)
            t_profile = w_target_label.removeprefix("profile:") if w_target_type == "profile" else str(role_spec.get("target_profile") or "")
            t_ext = w_target_label.removeprefix("ext:") if w_target_type == "external" else str(role_spec.get("external_adapter") or "")
            relaunch_info = self._dispatch_worker_run(
                swarm_id=swarm_id,
                worker_id=worker_id,
                name=clean_name,
                role_spec=role_spec,
                piece=piece,
                brief=brief,
                channel=channel,
                brief_seq=msg["seq"],
                cwd=swarm_cwd,
                target_type=w_target_type,
                target_profile=t_profile,
                external_adapter=t_ext,
                external_command=str(role_spec.get("external_command") or ""),
                provider=new_provider,
                model=new_model,
                reasoning_effort=new_effort,
                toolsets=toolsets,
                extra_context=f"Model was switched to {label}. Continue or complete your assignment cleanly.",
            )

        _broadcast("changed", {"swarm_id": swarm_id, "worker": clean_name, "reason": "worker.model_switched"})
        return {
            "worker": self.get_worker(swarm_id, clean_name),
            "execution": relaunch_info,
        }

    def run_worker_turn(
        self,
        swarm_id: str,
        name: str,
        instruction: str = "",
        *,
        provider: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Assign a new task or follow-up turn to an existing waiting/done/failed worker (or steer if working)."""
        clean_name = name.strip().lower()
        text = (instruction or "").strip()
        settings = self.store.load_settings()
        max_concurrent = int((settings.get("defaults") or {}).get("max_concurrent_workers", 4))
        conn = self.store.connect()
        try:
            row = conn.execute(
                "SELECT * FROM workers WHERE swarm_id = ? AND name = ?", (swarm_id, clean_name)
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown worker {clean_name!r}.")
            if row["status"] == "killed":
                raise ValueError(f"Worker {clean_name!r} is killed.")
            swarm_row = conn.execute("SELECT cwd FROM swarms WHERE id = ?", (swarm_id,)).fetchone()
            swarm_cwd = (swarm_row["cwd"] if swarm_row else "") or ""
            worker_id = row["id"]
            status = row["status"]
            role_id = row["role_id"]
            piece = row["piece"]
            channel = row["channel"]
            effort = row["reasoning_effort"] or ""
            keys = row.keys()
            w_target_type = (row["target_type"] if "target_type" in keys else "model") or "model"
            w_target_label = (row["target_label"] if "target_label" in keys else "") or ""
            if not text:
                text = (row["brief"] or "").strip()
            if not text:
                raise ValueError("Instruction cannot be empty.")
            if status != "working":
                active_working = conn.execute(
                    "SELECT COUNT(*) AS c FROM workers WHERE swarm_id = ? AND status = 'working'", (swarm_id,)
                ).fetchone()["c"]
                if active_working >= max_concurrent:
                    raise ValueError(
                        f"Max concurrent working bots ({max_concurrent}) reached. Wait for one to finish or raise the limit in Settings → Plugins → Swarm."
                    )
            w_provider = row["provider"] if provider is None else provider.strip()
            w_model = row["model"] if model is None else model.strip()
            if provider is not None or model is not None:
                new_label = f"{w_provider}/{w_model}".strip("/") if w_target_type == "model" else w_target_label
                conn.execute(
                    "UPDATE workers SET provider = ?, model = ?, target_label = ?, updated_at = ? WHERE id = ?",
                    (w_provider, w_model, new_label, _now(), worker_id),
                )
                conn.commit()
        finally:
            conn.close()

        msg = self.post_board_message(
            swarm_id,
            author="coordinator",
            body=f"@{clean_name} {text}",
            channel=channel,
            steer_mentions=True,
        )
        if status == "working":
            return {"worker": self.get_worker(swarm_id, clean_name), "mode": "steered", "seq": msg["seq"]}

        role_spec = find_role(settings, role_id)
        toolsets = resolve_toolsets_for_role(role_spec)
        t_profile = w_target_label.removeprefix("profile:") if w_target_type == "profile" else str(role_spec.get("target_profile") or "")
        t_ext = w_target_label.removeprefix("ext:") if w_target_type == "external" else str(role_spec.get("external_adapter") or "")
        exec_info = self._dispatch_worker_run(
            swarm_id=swarm_id,
            worker_id=worker_id,
            name=clean_name,
            role_spec=role_spec,
            piece=piece,
            brief=text,
            channel=channel,
            brief_seq=msg["seq"],
            cwd=swarm_cwd,
            target_type=w_target_type,
            target_profile=t_profile,
            external_adapter=t_ext,
            external_command=str(role_spec.get("external_command") or ""),
            provider=w_provider,
            model=w_model,
            reasoning_effort=effort,
            toolsets=toolsets,
        )
        return {"worker": self.get_worker(swarm_id, clean_name), "mode": "launched", "seq": msg["seq"], "execution": exec_info}

    def steer_worker(self, swarm_id: str, name: str, text: str, *, author: str = "user") -> dict[str, Any]:
        clean_name = name.strip().lower()
        clean_text = (text or "").strip()
        if not clean_text:
            raise ValueError("Steer message cannot be empty.")
        conn = self.store.connect()
        try:
            row = conn.execute(
                "SELECT id, channel, status FROM workers WHERE swarm_id = ? AND name = ?",
                (swarm_id, clean_name),
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown worker {clean_name!r}.")
            worker_id = row["id"]
            channel = row["channel"]
        finally:
            conn.close()

        body = clean_text if f"@{clean_name}" in clean_text.lower() else f"@{clean_name} {clean_text}"
        msg = self.post_board_message(swarm_id, author=author, body=body, channel=channel, steer_mentions=False)
        steered = self._steer_live_handle(worker_id, f"[Board #{msg['seq']} from {author}]: {clean_text}")
        return {"seq": msg["seq"], "steered_live": steered, "worker": self.get_worker(swarm_id, clean_name)}

    def _steer_live_handle(self, worker_id: str, text: str) -> bool:
        with self._ctx_lock:
            entry = self._live_handles.get(worker_id)
        if not entry:
            return False
        try:
            ctrl_ctx = entry.get("control_ctx")
            if ctrl_ctx is not None:
                return bool(ctrl_ctx.copy().run(entry["lifecycle"].steer, entry["handle"], text))
            return bool(entry["lifecycle"].steer(entry["handle"], text))
        except Exception:
            return False

    def _cancel_live_handle(self, worker_id: str, *, reason: str) -> bool:
        with self._ctx_lock:
            entry = self._live_handles.get(worker_id)
            proc_entry = self._live_procs.get(worker_id)
        cancelled = False
        if entry:
            try:
                ctrl_ctx = entry.get("control_ctx")
                if ctrl_ctx is not None:
                    res = ctrl_ctx.copy().run(lambda: entry["lifecycle"].cancel(entry["handle"], reason=reason))
                else:
                    res = entry["lifecycle"].cancel(entry["handle"], reason=reason)
                cancelled = bool(getattr(res, "accepted", False))
            except Exception:
                pass
        if proc_entry:
            proc_entry["cancelled"] = True
            proc = proc_entry.get("proc")
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    cancelled = True
                except Exception:
                    pass
        return cancelled

    def kill_worker(self, swarm_id: str, name: str, *, reason: str = "Stopped by coordinator") -> dict[str, Any]:
        clean_name = name.strip().lower()
        conn = self.store.connect()
        try:
            row = conn.execute(
                "SELECT id, channel, status FROM workers WHERE swarm_id = ? AND name = ?",
                (swarm_id, clean_name),
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown worker {clean_name!r}.")
            worker_id = row["id"]
            channel = row["channel"]
            conn.execute(
                "UPDATE workers SET status = 'killed', updated_at = ? WHERE id = ?",
                (_now(), worker_id),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()

        cancelled = self._cancel_live_handle(worker_id, reason=reason)
        self.post_board_message(
            swarm_id,
            author="coordinator",
            body=f"Retired @{clean_name}" + (f": {reason}" if reason else ""),
            channel=channel,
            steer_mentions=False,
        )
        _broadcast("changed", {"swarm_id": swarm_id, "worker": clean_name, "reason": "worker.killed"})
        return {"killed": True, "cancelled_live": cancelled, "worker": self.get_worker(swarm_id, clean_name)}

    def get_worker(self, swarm_id: str, name: str) -> dict[str, Any]:
        clean_name = name.strip().lower()
        conn = self.store.connect()
        try:
            row = conn.execute(
                "SELECT * FROM workers WHERE swarm_id = ? AND name = ?", (swarm_id, clean_name)
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown worker {clean_name!r}.")
            return self._row_to_worker(row)
        finally:
            conn.close()

    def _row_to_worker(self, row) -> dict[str, Any]:
        wid = row["id"]
        with self._ctx_lock:
            live = self._live_handles.get(wid) or self._live_procs.get(wid)
        live_elapsed = round(_now() - live["started_at"], 1) if live else 0.0
        keys = row.keys()
        t_type = row["target_type"] if "target_type" in keys else "model"
        t_label = row["target_label"] if "target_label" in keys else ""
        return {
            "id": wid,
            "swarm_id": row["swarm_id"],
            "name": row["name"],
            "role_id": row["role_id"],
            "piece": row["piece"],
            "brief": row["brief"],
            "provider": row["provider"],
            "model": row["model"],
            "reasoning_effort": row["reasoning_effort"],
            "toolsets": _parse_json(row["toolsets_json"], []),
            "target_type": t_type or "model",
            "target_label": t_label or "",
            "status": row["status"],
            "channel": row["channel"],
            "subagent_id": row["subagent_id"],
            "summary": row["summary"],
            "error": row["error"],
            "api_calls": int(row["api_calls"]),
            "duration_seconds": round(float(row["duration_seconds"]) + live_elapsed, 1),
            "last_read_seq": int(row["last_read_seq"]),
            "created_at": float(row["created_at"]),
            "updated_at": float(row["updated_at"]),
            "is_live": live is not None,
        }

    # ── Screenshot Progress Reel ─────────────────────────────────────────────

    def add_reel_frame(
        self,
        swarm_id: str,
        *,
        path: str,
        caption: str = "",
        author: str = "coordinator",
        seq: int = 0,
    ) -> dict[str, Any]:
        clean_path = (path or "").strip()
        if not clean_path:
            raise ValueError("Screenshot path is required.")
        p = Path(clean_path).expanduser()
        if p.suffix.lower() not in _ALLOWED_IMAGE_EXTS:
            raise ValueError(f"Unsupported image extension {p.suffix!r}; allowed: .png, .jpg, .jpeg, .webp")
        frame_id = _new_id("frm")
        now = _now()
        conn = self.store.connect()
        try:
            row = conn.execute("SELECT id FROM swarms WHERE id = ?", (swarm_id,)).fetchone()
            if not row:
                raise ValueError(f"Unknown swarm: {swarm_id}")
            conn.execute(
                """
                INSERT INTO reel_frames (id, swarm_id, seq, author, path, caption, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (frame_id, swarm_id, int(seq or 0), (author or "coordinator").strip().lower(), str(p), (caption or "").strip()[:140], now),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
        finally:
            conn.close()
        _broadcast("changed", {"swarm_id": swarm_id, "reason": "reel.added"})
        return {
            "id": frame_id,
            "swarm_id": swarm_id,
            "seq": int(seq or 0),
            "author": (author or "coordinator").strip().lower(),
            "path": str(p),
            "caption": (caption or "").strip()[:140],
            "created_at": now,
        }

    def get_reel_frames(self, swarm_id: str, *, include_data_urls: bool = False) -> list[dict[str, Any]]:
        conn = self.store.connect()
        try:
            rows = conn.execute(
                "SELECT * FROM reel_frames WHERE swarm_id = ? ORDER BY created_at ASC, rowid ASC LIMIT 36",
                (swarm_id,),
            ).fetchall()
        finally:
            conn.close()
        out: list[dict[str, Any]] = []
        for r in rows:
            item: dict[str, Any] = {
                "id": r["id"],
                "swarm_id": r["swarm_id"],
                "seq": int(r["seq"]),
                "author": r["author"],
                "path": r["path"],
                "caption": r["caption"],
                "created_at": float(r["created_at"]),
            }
            if include_data_urls:
                item["data_url"], item["error"] = _safe_image_data_url(r["path"])
            out.append(item)
        return out

    # ── Shared Message Board ─────────────────────────────────────────────────

    def post_board_message(
        self,
        swarm_id: str,
        *,
        author: str,
        body: str,
        channel: str = "main",
        steer_mentions: bool = True,
    ) -> dict[str, Any]:
        clean_body = (body or "").strip()
        if not clean_body:
            raise ValueError("Message body cannot be empty.")
        clean_author = (author or "coordinator").strip().lower()
        clean_channel = (channel or "main").strip().lstrip("#").lower() or "main"
        mentions = extract_mentions(clean_body)
        is_done = 1 if _DONE_RE.search(clean_body) else 0
        now = _now()

        conn = self.store.connect()
        try:
            row = conn.execute("SELECT id FROM swarms WHERE id = ?", (swarm_id,)).fetchone()
            if not row:
                raise ValueError(f"Unknown swarm: {swarm_id}")
            conn.execute(
                "INSERT OR IGNORE INTO channels (swarm_id, name, topic, archived, created_at) VALUES (?, ?, '', 0, ?)",
                (swarm_id, clean_channel, now),
            )
            seq_row = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) + 1 AS next_seq FROM board_messages WHERE swarm_id = ?",
                (swarm_id,),
            ).fetchone()
            seq = int(seq_row["next_seq"])
            conn.execute(
                """
                INSERT INTO board_messages (swarm_id, seq, channel, author, mentions_json, body, is_done, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (swarm_id, seq, clean_channel, clean_author, json.dumps(mentions), clean_body, is_done, now),
            )
            self._bump_swarm_rev(conn, swarm_id)
            conn.commit()
            workers_to_steer: list[str] = []
            if steer_mentions and mentions:
                w_rows = conn.execute(
                    "SELECT id, name, channel FROM workers WHERE swarm_id = ? AND status = 'working'",
                    (swarm_id,),
                ).fetchall()
                for wr in w_rows:
                    wname = wr["name"].lower()
                    if wname == clean_author:
                        continue
                    if (
                        "all" in mentions
                        or wname in mentions
                        or f"#{wr['channel'].lower()}" in mentions
                    ):
                        workers_to_steer.append(wr["id"])
        finally:
            conn.close()

        steered_count = 0
        for wid in workers_to_steer:
            if self._steer_live_handle(wid, f"[Board #{seq} from @{clean_author} in #{clean_channel}]: {clean_body}"):
                steered_count += 1

        # Auto-extract Antigravity-style `Screenshot: <path> | <caption>` lines into the Progress Reel
        for match in _SCREENSHOT_RE.finditer(clean_body):
            img_path = (match.group(1) or "").strip()
            img_cap = (match.group(2) or "").strip()
            if img_path and Path(img_path).suffix.lower() in _ALLOWED_IMAGE_EXTS:
                try:
                    self.add_reel_frame(swarm_id, path=img_path, caption=img_cap, author=clean_author, seq=seq)
                except Exception:
                    pass

        msg = {
            "swarm_id": swarm_id,
            "seq": seq,
            "channel": clean_channel,
            "author": clean_author,
            "mentions": mentions,
            "body": clean_body,
            "is_done": bool(is_done),
            "created_at": now,
            "steered_count": steered_count,
        }
        with self._board_cond:
            self._board_cond.notify_all()
        _broadcast("changed", {"swarm_id": swarm_id, "seq": seq, "reason": "board.post"})
        return msg

    def read_board(
        self,
        swarm_id: str,
        *,
        since: int = 0,
        limit: int = 100,
        channel: str | None = None,
        reader: str | None = None,
    ) -> dict[str, Any]:
        clamped_limit = max(1, min(500, int(limit)))
        conn = self.store.connect()
        try:
            params: list[Any] = [swarm_id, int(since)]
            sql = "SELECT * FROM board_messages WHERE swarm_id = ? AND seq > ?"
            if channel and channel.strip() not in {"", "*"}:
                sql += " AND channel = ?"
                params.append(channel.strip().lstrip("#").lower())
            sql += " ORDER BY seq ASC LIMIT ?"
            params.append(clamped_limit)
            rows = conn.execute(sql, params).fetchall()
            head_row = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS head FROM board_messages WHERE swarm_id = ?",
                (swarm_id,),
            ).fetchone()
            head_seq = int(head_row["head"])
            messages = [
                {
                    "seq": int(r["seq"]),
                    "channel": r["channel"],
                    "author": r["author"],
                    "mentions": _parse_json(r["mentions_json"], []),
                    "body": r["body"],
                    "is_done": bool(r["is_done"]),
                    "created_at": float(r["created_at"]),
                }
                for r in rows
            ]
            if reader and messages:
                conn.execute(
                    "UPDATE workers SET last_read_seq = MAX(last_read_seq, ?) WHERE swarm_id = ? AND name = ?",
                    (messages[-1]["seq"], swarm_id, reader.strip().lower()),
                )
                conn.commit()
            return {
                "swarm_id": swarm_id,
                "head_seq": head_seq,
                "since": int(since),
                "messages": messages,
            }
        finally:
            conn.close()

    def wait_for_board(
        self,
        swarm_id: str,
        *,
        since: int = 0,
        mentions_only: bool = False,
        target: str = "coordinator",
        timeout_seconds: float = 30.0,
    ) -> dict[str, Any]:
        """Sleep until a new board message arrives (or all working workers finish) up to timeout."""
        deadline = _now() + max(0.5, min(180.0, float(timeout_seconds)))
        target_lc = (target or "coordinator").strip().lower()

        def _matching_messages() -> list[dict[str, Any]]:
            board = self.read_board(swarm_id, since=since, limit=200)
            msgs = board["messages"]
            if not mentions_only:
                return msgs
            return [
                m
                for m in msgs
                if "all" in m["mentions"] or target_lc in m["mentions"] or m["is_done"]
            ]

        while True:
            found = _matching_messages()
            if found:
                return {
                    "woke": True,
                    "reason": "messages",
                    "messages": found,
                    "head_seq": found[-1]["seq"],
                }
            # Also wake if nobody is working anymore so coordinator never deadlocks waiting for finished bots
            snap = self.get_swarm_snapshot(swarm_id, include_messages=False)
            working = [w for w in snap["workers"] if w["status"] == "working"]
            remaining = deadline - _now()
            if not working or remaining <= 0:
                return {
                    "woke": bool(found),
                    "reason": "all_idle" if not working else "timeout",
                    "messages": found,
                    "head_seq": snap["head_seq"],
                    "working_count": len(working),
                }
            with self._board_cond:
                self._board_cond.wait(timeout=min(remaining, 1.5))

    # ── Snapshot for UI & Status ─────────────────────────────────────────────

    def get_swarm_snapshot(self, swarm_id: str, *, include_messages: bool = True, msg_limit: int = 200) -> dict[str, Any]:
        conn = self.store.connect()
        try:
            row = conn.execute("SELECT * FROM swarms WHERE id = ?", (swarm_id,)).fetchone()
            if not row:
                raise ValueError(f"Unknown swarm: {swarm_id}")
            w_rows = conn.execute(
                "SELECT * FROM workers WHERE swarm_id = ? ORDER BY created_at ASC", (swarm_id,)
            ).fetchall()
            ch_rows = conn.execute(
                "SELECT * FROM channels WHERE swarm_id = ? ORDER BY CASE name WHEN 'main' THEN 0 ELSE 1 END, name ASC",
                (swarm_id,),
            ).fetchall()
            head_row = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS head FROM board_messages WHERE swarm_id = ?",
                (swarm_id,),
            ).fetchone()
            head_seq = int(head_row["head"])
            messages: list[dict[str, Any]] = []
            if include_messages:
                m_rows = conn.execute(
                    "SELECT * FROM board_messages WHERE swarm_id = ? ORDER BY seq DESC LIMIT ?",
                    (swarm_id, int(msg_limit)),
                ).fetchall()
                messages = [
                    {
                        "seq": int(r["seq"]),
                        "channel": r["channel"],
                        "author": r["author"],
                        "mentions": _parse_json(r["mentions_json"], []),
                        "body": r["body"],
                        "is_done": bool(r["is_done"]),
                        "created_at": float(r["created_at"]),
                    }
                    for r in reversed(m_rows)
                ]
        finally:
            conn.close()

        workers = [self._row_to_worker(w) for w in w_rows]
        plan = _parse_json(row["plan_json"], {})
        channels = [
            {
                "name": c["name"],
                "topic": c["topic"],
                "archived": bool(c["archived"]),
                "created_at": float(c["created_at"]),
            }
            for c in ch_rows
        ]
        counts = {"total": len(workers), "working": 0, "waiting": 0, "done": 0, "failed": 0, "stopped": 0, "killed": 0}
        for w in workers:
            if w["status"] in counts:
                counts[w["status"]] += 1

        # Auto-derive threads if the coordinator hasn't defined custom ones yet
        threads = list(plan.get("threads") or [])
        if not threads and workers:
            grouped: dict[str, list[dict[str, Any]]] = {}
            for w in workers:
                grouped.setdefault(w["channel"] or "main", []).append(w)
            for ch_name, ws in grouped.items():
                live_ws = [w for w in ws if w["status"] != "killed"]
                done_ws = [w for w in live_ws if w["status"] == "done"]
                working_ws = [w for w in live_ws if w["status"] == "working"]
                failed_ws = [w for w in live_ws if w["status"] == "failed"]
                if failed_ws:
                    now_line = f"{len(failed_ws)} bot(s) need attention"
                elif working_ws:
                    now_line = f"{', '.join('@' + w['name'] for w in working_ws[:3])} working"
                elif live_ws and len(done_ws) == len(live_ws):
                    now_line = f"All {len(done_ws)} piece(s) complete"
                else:
                    now_line = f"{len(done_ws)}/{len(live_ws)} pieces done"
                threads.append({
                    "id": f"t-{ch_name}",
                    "title": "Core Workstreams" if ch_name == "main" else f"#{ch_name}",
                    "goal": row["goal_line"] or row["title"],
                    "now": now_line,
                    "tasks": [w["name"] for w in ws],
                    "attention": [],
                    "derived": True,
                })

        # Auto-surface failed workers in attention list alongside explicit attention items
        attention = list(plan.get("attention") or [])
        existing_att_ids = {a.get("id") for a in attention}
        for w in workers:
            if w["status"] == "failed":
                att_id = f"att-failed-{w['name']}"
                if att_id not in existing_att_ids:
                    attention.append({
                        "id": att_id,
                        "kind": "failure",
                        "severity": "high",
                        "title": f"@{w['name']} failed",
                        "why": w["error"] or "Worker exited with an error.",
                        "refs": [{"member": w["name"]}],
                    })

        return {
            "id": row["id"],
            "title": row["title"],
            "goal": {
                "title": row["goal_title"] or row["title"],
                "line": row["goal_line"] or "",
            },
            "status": row["status"],
            "coordinator": {
                "session_id": row["coordinator_session_id"],
                "provider": row["coordinator_provider"],
                "model": row["coordinator_model"],
            },
            "cwd": row["cwd"],
            "rev": int(row["rev"]),
            "head_seq": head_seq,
            "created_at": float(row["created_at"]),
            "updated_at": float(row["updated_at"]),
            "worker_counts": counts,
            "workers": workers,
            "channels": channels,
            "threads": threads,
            "attention": attention,
            "milestones": list(plan.get("milestones") or []),
            "tasks": dict(plan.get("tasks") or {}),
            "messages": messages,
            "reel": self.get_reel_frames(swarm_id, include_data_urls=False),
        }


def _safe_image_data_url(raw_path: str) -> tuple[str | None, str | None]:
    p = Path(raw_path).expanduser()
    if p.suffix.lower() not in _ALLOWED_IMAGE_EXTS:
        return None, "Unsupported image type"
    try:
        from agent.file_safety import get_read_block_error

        blocked = get_read_block_error(str(p))
        if blocked:
            return None, str(blocked)
    except Exception:
        pass
    if not p.is_file():
        return None, "File not found on backend host"
    try:
        size = p.stat().st_size
        if size > _MAX_IMAGE_BYTES:
            return None, f"Image exceeds {_MAX_IMAGE_BYTES // (1024 * 1024)} MB cap"
        raw = p.read_bytes()
    except OSError as exc:
        return None, str(exc)
    mime = mimetypes.guess_type(str(p))[0] or "image/png"
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}", None


# Process-wide singleton used by tools, CLI, and FastAPI plugin_api.py
_ENGINE_LOCK = threading.Lock()
_ENGINE: SwarmEngine | None = None


def get_engine() -> SwarmEngine:
    global _ENGINE
    if _ENGINE is None:
        with _ENGINE_LOCK:
            if _ENGINE is None:
                _ENGINE = SwarmEngine()
    return _ENGINE
