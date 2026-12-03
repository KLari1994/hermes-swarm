"""CLI subcommand (`hermes swarm ...`) and chat slash command (`/swarm`) handlers."""

from __future__ import annotations

import json
import shlex
from typing import Any

from .engine import get_engine


def slash_handler(raw_args: str = "", **kwargs: Any) -> str:
    """In-session `/swarm` command.

    Usage:
      /swarm                      Show active swarm status and role-model map
      /swarm status [id]          Show workers & recent board posts
      /swarm roles                Show 'Who handles what' role-to-model mapping
      /swarm models               List available Hermes providers/models
      /swarm new <title>          Create a new swarm right away
      /swarm post <message>       Post directly to the active swarm's board
    """
    eng = get_engine()
    text = (raw_args or "").strip()
    if not text or text == "status":
        return _format_status(eng, None)

    parts = text.split(None, 1)
    cmd = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""

    try:
        if cmd == "status":
            return _format_status(eng, rest or None)
        if cmd == "list":
            swarms = eng.list_swarms()
            if not swarms:
                return "No swarms yet. Use `/swarm new <goal>` or ask the agent to run a swarm."
            lines = ["**Swarms:**"]
            for s in swarms[:12]:
                wc = s["worker_counts"]
                lines.append(
                    f"- `{s['id']}` [{s['status']}] **{s['title']}** "
                    f"({wc['working']} working · {wc['done']} done / {wc['total']} bots · {s['message_count']} posts)"
                )
            return "\n".join(lines)
        if cmd == "roles":
            settings = eng.get_settings()
            lines = ["**Swarm Roles (Who handles what):**"]
            for r in settings.get("roles", []):
                ttype = r.get("target_type") or "model"
                if ttype == "profile" and r.get("target_profile"):
                    target = f"profile:{r['target_profile']}"
                elif ttype == "external":
                    target = f"ext:{r.get('external_adapter') or 'custom'}"
                else:
                    target = f"{r['provider']}/{r['model']}".strip("/") or "inherit active model"
                lines.append(f"- **{r['label']}** (`{r['id']}`): `{target}` · toolset `{r['toolset_preset']}`")
            lines.append("\nConfigure in **Settings → Plugins → Swarm**.")
            return "\n".join(lines)
        if cmd == "models":
            m = eng.get_models()
            lines = [f"**Active Hermes model:** `{m.get('current_provider') or 'default'}/{m.get('current_model') or 'default'}`"]
            for p in m.get("providers", []):
                if p.get("authenticated") or p.get("is_current"):
                    cnt = len(p.get("models") or [])
                    lines.append(f"- **{p['name']}** (`{p['slug']}`): {cnt} model(s)")
            return "\n".join(lines)
        if cmd == "new":
            if not rest:
                return "Usage: `/swarm new <goal title>`"
            snap = eng.create_swarm(title=rest)
            return (
                f"Created swarm `{snap['id']}`: **{snap['title']}**.\n"
                "Open **Swarm** in the Desktop sidebar to watch bots & board live, or ask the agent to split and dispatch work."
            )
        if cmd == "post":
            if not rest:
                return "Usage: `/swarm post <message with optional @worker>`"
            sid = eng.resolve_active_swarm_id()
            msg = eng.post_board_message(sid, author="user", body=rest)
            extra = f" (steered {msg['steered_count']} live bot(s))" if msg.get("steered_count") else ""
            return f"Posted `#{msg['seq']}` to `{sid}`{extra}."
        # Treat any other free-form text after `/swarm <goal>` as creating a swarm + guidance
        snap = eng.create_swarm(title=text[:120], goal_line=text[:160])
        return (
            f"Created swarm `{snap['id']}`: **{snap['title']}**.\n"
            "Now ask your Hermes coordinator to load the `hermes-swarm:swarm` skill and assign workers for this goal."
        )
    except Exception as exc:
        return f"Swarm error: {exc}"


def _format_status(eng, swarm_id: str | None) -> str:
    try:
        sid = eng.resolve_active_swarm_id(swarm_id)
    except ValueError:
        return "No active swarm yet. Run `/swarm new <goal>` or open **Swarm** in the Desktop sidebar."
    snap = eng.get_swarm_snapshot(sid, include_messages=True, msg_limit=6)
    wc = snap["worker_counts"]
    lines = [
        f"**Swarm `{snap['id']}`** [{snap['status']}] — **{snap['goal']['title']}**",
    ]
    if snap["goal"].get("line"):
        lines.append(snap["goal"]["line"])
    lines.append(
        f"Bots: {wc['working']} working · {wc['waiting']} waiting · {wc['done']} done · {wc['failed']} failed"
    )
    if snap["workers"]:
        lines.append("\n**Roster:**")
        for w in snap["workers"]:
            model_lbl = w.get("target_label") or f"{w['provider']}/{w['model']}".strip("/") or "inherit"
            lines.append(f"- `@{w['name']}` ({w['role_id']}) [{w['status']}] `{model_lbl}` — {w['piece']}")
    if snap["messages"]:
        lines.append("\n**Latest board posts:**")
        for m in snap["messages"][-5:]:
            preview = m["body"].replace("\n", " ")[:110]
            lines.append(f"- `#{m['seq']}` **{m['author']}** (#{m['channel']}): {preview}")
    return "\n".join(lines)


def setup_cli(parser) -> None:
    sub = parser.add_subparsers(dest="swarm_cmd")
    sub.add_parser("list", help="List swarms")
    p_st = sub.add_parser("status", help="Show swarm status")
    p_st.add_argument("swarm_id", nargs="?", default=None)
    p_new = sub.add_parser("new", help="Create a new swarm")
    p_new.add_argument("title", nargs="+", help="Swarm goal title")
    sub.add_parser("roles", help="Show configured roles and model mappings")
    sub.add_parser("models", help="List discovered Hermes providers and models")
    p_board = sub.add_parser("board", help="Print board messages")
    p_board.add_argument("swarm_id", nargs="?", default=None)
    p_board.add_argument("--since", type=int, default=0)


def main_cli(args) -> int:
    eng = get_engine()
    cmd = getattr(args, "swarm_cmd", None) or "status"
    try:
        if cmd == "list":
            print(json.dumps(eng.list_swarms(), indent=2))
            return 0
        if cmd == "status":
            print(_format_status(eng, getattr(args, "swarm_id", None)))
            return 0
        if cmd == "new":
            title = " ".join(getattr(args, "title", []) or []).strip()
            snap = eng.create_swarm(title=title)
            print(f"Created swarm {snap['id']}: {snap['title']}")
            return 0
        if cmd == "roles":
            print(json.dumps(eng.get_settings(), indent=2))
            return 0
        if cmd == "models":
            print(json.dumps(eng.get_models(), indent=2))
            return 0
        if cmd == "board":
            sid = eng.resolve_active_swarm_id(getattr(args, "swarm_id", None))
            res = eng.read_board(sid, since=int(getattr(args, "since", 0) or 0))
            for m in res["messages"]:
                print(f"#{m['seq']} [{m['channel']}] {m['author']}: {m['body']}")
            return 0
        print("Unknown swarm subcommand.")
        return 1
    except Exception as exc:
        print(f"Error: {exc}")
        return 1
