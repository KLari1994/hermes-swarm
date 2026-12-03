"""Hermes Agent tool definitions and handlers for Hermes Swarm."""

from __future__ import annotations

import json
from typing import Any, Callable

from .engine import get_engine

TOOLSET_NAME = "hermes-swarm"


def _wrap(fn: Callable[..., Any]) -> Callable[..., str]:
    def _handler(args: dict[str, Any] | None = None, **kwargs: Any) -> str:
        try:
            result = fn(args or {}, **kwargs)
            return json.dumps(result, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    return _handler


SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "swarm_create",
        "description": (
            "Create a new multi-agent swarm with a clear title and goal line, opening a shared message board "
            "visible in Hermes Desktop's Swarm Control Center and Side Pane."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short 4-8 word goal title for the swarm."},
                "goal_line": {"type": "string", "description": "One-sentence summary of the target outcome."},
                "template": {
                    "type": "string",
                    "description": "Optional starter blueprint: 'feature-build', 'bug-hunt', 'deep-research', or 'code-audit'.",
                },
                "cwd": {"type": "string", "description": "Optional working directory path."},
            },
            "required": ["title"],
        },
    },
    {
        "name": "swarm_add_worker",
        "description": (
            "Add and launch a named worker bot in the swarm. Each worker owns a specific non-colliding piece of work "
            "and uses the provider/model configured for its role in Settings → Plugins → Swarm (unless overridden here). "
            "Its brief is posted publicly to the board."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "swarm_id": {"type": "string", "description": "Target swarm id (defaults to active swarm)."},
                "name": {"type": "string", "description": "Short lowercase unique name for the worker (e.g. 'parser', 'verifier', 'ui')."},
                "role": {"type": "string", "description": "Role id from Swarm settings (e.g. 'architect', 'builder', 'researcher', 'verifier', 'narrator', or custom role). Defaults to 'builder'."},
                "piece": {"type": "string", "description": "Short phrase (3-10 words) describing the exact piece this bot owns."},
                "brief": {"type": "string", "description": "Complete self-contained assignment: what it owns, what not to touch, and what 'done' looks like."},
                "provider": {"type": "string", "description": "Optional Hermes provider slug override (otherwise uses the role's configured provider)."},
                "model": {"type": "string", "description": "Optional model id override (otherwise uses the role's configured model)."},
                "target_type": {"type": "string", "enum": ["model", "profile", "external"], "description": "Optional execution backend override: 'model' (default), 'profile' (named Hermes profile), or 'external' (CLI agent like claude/codex/devin)."},
                "target_profile": {"type": "string", "description": "Named Hermes profile when target_type='profile' (e.g. 'coder', 'qa')."},
                "external_adapter": {"type": "string", "description": "External CLI adapter when target_type='external' ('claude', 'codex', 'devin', 'grok', 'opencode', 'custom')."},
                "channel": {"type": "string", "description": "Board channel (defaults to 'main')."},
                "launch": {"type": "boolean", "description": "Launch subagent immediately (default true)."},
            },
            "required": ["name", "brief"],
        },
    },
    {
        "name": "swarm_status",
        "description": (
            "Inspect the swarm's current state: goal, every worker bot (name, role, piece owned, provider/model, "
            "status: working/waiting/done/failed/killed, elapsed time), threads, attention items, and board head #seq."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "swarm_id": {"type": "string", "description": "Target swarm id (defaults to active swarm)."},
                "include_messages": {"type": "boolean", "description": "Include recent board messages (default false)."},
            },
        },
    },
    {
        "name": "swarm_post_message",
        "description": (
            "Post a message to the swarm's shared message board. Use @name to target a worker (live working bots are "
            "steered immediately!), @all for broadcast, or @coordinator [done] <summary> when completing a piece."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "swarm_id": {"type": "string", "description": "Target swarm id (defaults to active swarm)."},
                "text": {"type": "string", "description": "Message text. Include @mentions and reference earlier posts by #seq."},
                "author": {"type": "string", "description": "Sender name ('coordinator' or worker name). Defaults to 'coordinator'."},
                "channel": {"type": "string", "description": "Channel name (defaults to 'main')."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "swarm_read_board",
        "description": "Read chronological messages from the swarm's shared message board after a given #seq.",
        "parameters": {
            "type": "object",
            "properties": {
                "swarm_id": {"type": "string", "description": "Target swarm id (defaults to active swarm)."},
                "since": {"type": "integer", "description": "Return messages with seq > since (default 0)."},
                "limit": {"type": "integer", "description": "Max messages to return (default 100)."},
                "channel": {"type": "string", "description": "Optional channel filter ('*' or omit for all)."},
                "reader": {"type": "string", "description": "Optional worker name to advance its last_read_seq cursor."},
            },
        },
    },
    {
        "name": "swarm_wait",
        "description": (
            "Sleep cleanly until new board posts arrive or all working bots become idle (instead of polling in a loop)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "swarm_id": {"type": "string", "description": "Target swarm id (defaults to active swarm)."},
                "since": {"type": "integer", "description": "Highest #seq you have already read."},
                "mentions_only": {"type": "boolean", "description": "Wake only on @mentions or [done] posts (default false)."},
                "target": {"type": "string", "description": "Recipient name to watch mentions for (default 'coordinator')."},
                "timeout_seconds": {"type": "number", "description": "Max seconds to wait (default 30, max 180)."},
            },
        },
    },
    {
        "name": "swarm_assign_worker",
        "description": (
            "Give an existing waiting or completed worker a follow-up task (or steer it live if currently working). "
            "Optionally override its provider/model for this turn."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "swarm_id": {"type": "string", "description": "Target swarm id (defaults to active swarm)."},
                "name": {"type": "string", "description": "Worker name."},
                "instruction": {"type": "string", "description": "Follow-up task or feedback (reference board posts by #seq)."},
                "provider": {"type": "string", "description": "Optional provider override."},
                "model": {"type": "string", "description": "Optional model override."},
            },
            "required": ["name", "instruction"],
        },
    },
    {
        "name": "swarm_switch_model",
        "description": (
            "Switch a worker bot's provider and/or model (e.g., for quota, cost, or capability). "
            "Set relaunch=true to restart the worker on the new model immediately."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "swarm_id": {"type": "string", "description": "Target swarm id (defaults to active swarm)."},
                "name": {"type": "string", "description": "Worker name."},
                "provider": {"type": "string", "description": "New Hermes provider slug (empty string = inherit active)."},
                "model": {"type": "string", "description": "New model id (empty string = inherit active)."},
                "relaunch": {"type": "boolean", "description": "Cancel current run and relaunch on the new model (default false)."},
                "reason": {"type": "string", "description": "Short reason posted to the board."},
            },
            "required": ["name"],
        },
    },
    {
        "name": "swarm_kill_worker",
        "description": "Permanently stop and retire a worker bot, cancelling its active run if working.",
        "parameters": {
            "type": "object",
            "properties": {
                "swarm_id": {"type": "string", "description": "Target swarm id (defaults to active swarm)."},
                "name": {"type": "string", "description": "Worker name to retire."},
                "reason": {"type": "string", "description": "Optional reason."},
            },
            "required": ["name"],
        },
    },
    {
        "name": "swarm_update_plan",
        "description": (
            "Update the Swarm Overview's goal, outcome-grouped threads, attention items, milestones, or mark the swarm done."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "swarm_id": {"type": "string", "description": "Target swarm id (defaults to active swarm)."},
                "goal_title": {"type": "string", "description": "4-8 word goal title."},
                "goal_line": {"type": "string", "description": "Short current status line."},
                "threads": {
                    "type": "array",
                    "description": "1-6 outcome-oriented workstreams: [{id, title, goal, now, tasks: [worker_names]}].",
                    "items": {"type": "object"},
                },
                "attention": {
                    "type": "array",
                    "description": "Items needing decision/review/fix: [{id, kind, severity, title, why, refs}].",
                    "items": {"type": "object"},
                },
                "milestones": {
                    "type": "array",
                    "description": "Completed milestones: [{id, text, refs}].",
                    "items": {"type": "object"},
                },
                "status": {"type": "string", "enum": ["active", "done", "archived"], "description": "Optionally transition swarm status."},
                "done_summary": {"type": "string", "description": "Final summary posted when status='done'."},
            },
        },
    },
    {
        "name": "swarm_list_models",
        "description": (
            "List available Hermes providers/models, named Hermes profiles, external CLI agents, and the user's current "
            "'Who handles what' role assignments from Settings → Plugins → Swarm."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "swarm_add_screenshot",
        "description": (
            "Attach a UI screenshot frame to the swarm's visual Progress Reel (also auto-extracted whenever a board "
            "message includes a line like `Screenshot: /abs/path.png | short caption`)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "swarm_id": {"type": "string", "description": "Target swarm id (defaults to active swarm)."},
                "path": {"type": "string", "description": "Absolute path to a .png, .jpg, .jpeg, or .webp screenshot."},
                "caption": {"type": "string", "description": "Short caption describing what changed (at most 12 words)."},
                "author": {"type": "string", "description": "Worker or coordinator name (default 'coordinator')."},
            },
            "required": ["path"],
        },
    },
]


def _h_create(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    snap = eng.create_swarm(
        title=str(args.get("title") or ""),
        goal_line=str(args.get("goal_line") or ""),
        cwd=str(args.get("cwd") or ""),
        template_id=str(args.get("template") or ""),
    )
    return {
        "ok": True,
        "swarm_id": snap["id"],
        "title": snap["title"],
        "goal": snap["goal"],
        "hint": "Swarm is live in Hermes Desktop → Swarm. Add workers with swarm_add_worker.",
    }


def _h_add_worker(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    sid = eng.resolve_active_swarm_id(args.get("swarm_id"))
    res = eng.add_worker(
        sid,
        name=str(args.get("name") or ""),
        brief=str(args.get("brief") or ""),
        role=str(args.get("role") or "builder"),
        piece=str(args.get("piece") or ""),
        provider=str(args.get("provider") or ""),
        model=str(args.get("model") or ""),
        channel=str(args.get("channel") or "main"),
        launch=bool(args.get("launch", True)),
        target_type=str(args.get("target_type") or ""),
        target_profile=str(args.get("target_profile") or ""),
        external_adapter=str(args.get("external_adapter") or ""),
    )
    return {"ok": True, "swarm_id": sid, **res}


def _h_status(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    sid = eng.resolve_active_swarm_id(args.get("swarm_id"))
    snap = eng.get_swarm_snapshot(sid, include_messages=bool(args.get("include_messages", False)))
    return {"ok": True, **snap}


def _h_post(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    sid = eng.resolve_active_swarm_id(args.get("swarm_id"))
    msg = eng.post_board_message(
        sid,
        author=str(args.get("author") or "coordinator"),
        body=str(args.get("text") or ""),
        channel=str(args.get("channel") or "main"),
    )
    return {"ok": True, **msg}


def _h_read_board(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    sid = eng.resolve_active_swarm_id(args.get("swarm_id"))
    res = eng.read_board(
        sid,
        since=int(args.get("since", 0) or 0),
        limit=int(args.get("limit", 100) or 100),
        channel=args.get("channel"),
        reader=args.get("reader"),
    )
    return {"ok": True, **res}


def _h_wait(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    sid = eng.resolve_active_swarm_id(args.get("swarm_id"))
    res = eng.wait_for_board(
        sid,
        since=int(args.get("since", 0) or 0),
        mentions_only=bool(args.get("mentions_only", False)),
        target=str(args.get("target") or "coordinator"),
        timeout_seconds=float(args.get("timeout_seconds", 30.0) or 30.0),
    )
    return {"ok": True, "swarm_id": sid, **res}


def _h_assign(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    sid = eng.resolve_active_swarm_id(args.get("swarm_id"))
    res = eng.run_worker_turn(
        sid,
        name=str(args.get("name") or ""),
        instruction=str(args.get("instruction") or ""),
        provider=args.get("provider"),
        model=args.get("model"),
    )
    return {"ok": True, "swarm_id": sid, **res}


def _h_switch_model(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    sid = eng.resolve_active_swarm_id(args.get("swarm_id"))
    res = eng.switch_worker_model(
        sid,
        name=str(args.get("name") or ""),
        provider=str(args.get("provider") or ""),
        model=str(args.get("model") or ""),
        relaunch=bool(args.get("relaunch", False)),
        reason=str(args.get("reason") or ""),
    )
    return {"ok": True, "swarm_id": sid, **res}


def _h_kill(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    sid = eng.resolve_active_swarm_id(args.get("swarm_id"))
    res = eng.kill_worker(
        sid,
        name=str(args.get("name") or ""),
        reason=str(args.get("reason") or "Stopped by coordinator"),
    )
    return {"ok": True, "swarm_id": sid, **res}


def _h_update_plan(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    sid = eng.resolve_active_swarm_id(args.get("swarm_id"))
    snap = eng.update_plan(
        sid,
        goal_title=args.get("goal_title"),
        goal_line=args.get("goal_line"),
        threads=args.get("threads"),
        attention=args.get("attention"),
        milestones=args.get("milestones"),
    )
    if args.get("status"):
        snap = eng.set_swarm_status(
            sid,
            str(args["status"]),
            summary=str(args.get("done_summary") or ""),
        )
    return {"ok": True, "swarm_id": sid, "status": snap["status"], "goal": snap["goal"], "threads": snap["threads"]}


def _h_list_models(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    return {
        "ok": True,
        "models": eng.get_models(),
        "targets": eng.get_targets(),
        "roles": eng.get_settings().get("roles", []),
        "defaults": eng.get_settings().get("defaults", {}),
    }


def _h_add_screenshot(args: dict[str, Any], **kw: Any) -> dict[str, Any]:
    eng = get_engine()
    sid = eng.resolve_active_swarm_id(args.get("swarm_id"))
    frame = eng.add_reel_frame(
        sid,
        path=str(args.get("path") or ""),
        caption=str(args.get("caption") or ""),
        author=str(args.get("author") or "coordinator"),
    )
    return {"ok": True, "frame": frame}


HANDLERS: dict[str, Callable[..., str]] = {
    "swarm_create": _wrap(_h_create),
    "swarm_add_worker": _wrap(_h_add_worker),
    "swarm_status": _wrap(_h_status),
    "swarm_post_message": _wrap(_h_post),
    "swarm_read_board": _wrap(_h_read_board),
    "swarm_wait": _wrap(_h_wait),
    "swarm_assign_worker": _wrap(_h_assign),
    "swarm_switch_model": _wrap(_h_switch_model),
    "swarm_kill_worker": _wrap(_h_kill),
    "swarm_update_plan": _wrap(_h_update_plan),
    "swarm_list_models": _wrap(_h_list_models),
    "swarm_add_screenshot": _wrap(_h_add_screenshot),
}
