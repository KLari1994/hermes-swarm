"""Hermes Swarm agent half: tools, /swarm slash command, CLI command, and bundled coordinator skill."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from swarm_core import cli as _cli  # noqa: E402
from swarm_core import tools as _tools  # noqa: E402
from swarm_core.engine import get_engine  # noqa: E402


def register(ctx) -> None:
    engine = get_engine()
    engine.bind_context(ctx)

    for schema in _tools.SCHEMAS:
        name = schema["name"]
        ctx.register_tool(
            name=name,
            toolset=_tools.TOOLSET_NAME,
            schema=schema,
            handler=_tools.HANDLERS[name],
            description=schema.get("description", ""),
            emoji="✦",
        )

    from swarm_core.delegation import build_delegation_provider

    delegation_provider = build_delegation_provider()
    if delegation_provider is not None and hasattr(ctx, "register_delegation_provider"):
        try:
            ctx.register_delegation_provider(delegation_provider)
        except Exception:
            pass

    ctx.register_command(
        "swarm",
        handler=_cli.slash_handler,
        description="Inspect or control Hermes Swarm (/swarm [status|list|roles|models|new <goal>|post <msg>])",
        args_hint="[status|list|roles|models|new <goal>|post <msg>]",
        busy_policy="dispatch",
    )

    ctx.register_cli_command(
        name="swarm",
        help="Manage Hermes Swarm sessions, bots, board, and role-model settings",
        setup_fn=_cli.setup_cli,
        handler_fn=_cli.main_cli,
    )

    skills_dir = _ROOT / "skills"
    if skills_dir.is_dir():
        for child in sorted(skills_dir.iterdir()):
            skill_md = child / "SKILL.md"
            if child.is_dir() and skill_md.is_file():
                ctx.register_skill(child.name, skill_md)
