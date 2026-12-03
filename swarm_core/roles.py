"""Default and customizable swarm role definitions ('Who handles what'), external adapters, and templates."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

TOOLSET_PRESETS: dict[str, dict[str, Any]] = {
    "inherit": {
        "label": "Inherit parent toolsets",
        "description": "Worker can use all toolsets available to the coordinator.",
        "toolsets": [],
    },
    "code": {
        "label": "Code & terminal",
        "description": "File editing, search, and terminal execution plus swarm board.",
        "toolsets": ["file", "terminal", "hermes-swarm"],
    },
    "research": {
        "label": "Read-only research",
        "description": "File reading, search, web research, and swarm board (no shell edits).",
        "toolsets": ["file", "web", "hermes-swarm"],
    },
    "board_only": {
        "label": "Board only",
        "description": "Only swarm board & plan tools (ideal for narrator/monitor roles).",
        "toolsets": ["hermes-swarm"],
    },
}

VALID_TARGET_TYPES = frozenset({"model", "profile", "external"})

VALID_ACCESSORIES: dict[str, str] = {
    "crown": "Crown (Coordinator)",
    "compass": "Compass (Architect)",
    "wrench": "Wrench (Builder)",
    "magnifier": "Magnifying Glass (Researcher)",
    "shield": "Emerald Shield (Verifier)",
    "book": "Open Book (Narrator)",
    "terminal": "Terminal Pip (External / CLI)",
    "none": "None",
}

EXTERNAL_ADAPTERS: dict[str, dict[str, Any]] = {
    "claude": {
        "id": "claude",
        "label": "Claude Code CLI",
        "binary": "claude",
        "argv": ["claude", "-p", "{prompt}", "--output-format", "text"],
        "description": "Anthropic Claude Code CLI headless run.",
    },
    "codex": {
        "id": "codex",
        "label": "OpenAI Codex CLI",
        "binary": "codex",
        "argv": ["codex", "exec", "{prompt}"],
        "description": "OpenAI Codex CLI headless execution.",
    },
    "devin": {
        "id": "devin",
        "label": "Devin CLI",
        "binary": "devin",
        "argv": ["devin", "-p", "{prompt}"],
        "description": "Cognition Devin CLI task dispatch.",
    },
    "grok": {
        "id": "grok",
        "label": "Grok Build CLI",
        "binary": "grok",
        "argv": ["grok", "-p", "{prompt}"],
        "description": "xAI Grok CLI prompt execution.",
    },
    "opencode": {
        "id": "opencode",
        "label": "OpenCode CLI",
        "binary": "opencode",
        "argv": ["opencode", "run", "{prompt}"],
        "description": "OpenCode CLI agent run.",
    },
    "custom": {
        "id": "custom",
        "label": "Custom CLI Command",
        "binary": "",
        "argv": [],
        "description": "Run a custom CLI template containing {prompt} (tokenized safely without a shell).",
    },
}

DEFAULT_ROLES: list[dict[str, Any]] = [
    {
        "id": "coordinator",
        "label": "Coordinator",
        "icon": "organization",
        "hue": 38,
        "accessory": "crown",
        "builtin": True,
        "description": "Plans the swarm, splits work into non-colliding pieces, reviews board results, and answers the user.",
        "target_type": "model",
        "target_profile": "",
        "external_adapter": "",
        "external_command": "",
        "provider": "",
        "model": "",
        "reasoning_effort": "",
        "toolset_preset": "inherit",
        "instructions": (
            "Split the goal into independent pieces, assign clear ownership, avoid two builders editing the same file, "
            "add a verifier for code changes, and synthesize the final answer for the user."
        ),
    },
    {
        "id": "architect",
        "label": "Architect / Planner",
        "icon": "compass",
        "hue": 262,
        "accessory": "compass",
        "builtin": True,
        "description": "Maps the codebase, designs interfaces, and writes implementation plans before builders start.",
        "target_type": "model",
        "target_profile": "",
        "external_adapter": "",
        "external_command": "",
        "provider": "",
        "model": "",
        "reasoning_effort": "high",
        "toolset_preset": "research",
        "instructions": (
            "Inspect the codebase and design clean interfaces, file ownership boundaries, and verification criteria. "
            "Post concrete file paths and contracts to the board so builders can execute without colliding."
        ),
    },
    {
        "id": "builder",
        "label": "Builder / Coder",
        "icon": "code",
        "hue": 217,
        "accessory": "wrench",
        "builtin": True,
        "description": "Implements code changes, fixes bugs, and runs local tests inside its assigned piece.",
        "target_type": "model",
        "target_profile": "",
        "external_adapter": "",
        "external_command": "",
        "provider": "",
        "model": "",
        "reasoning_effort": "",
        "toolset_preset": "inherit",
        "instructions": (
            "Own only your assigned files/piece. Implement cleanly, run relevant tests, and post @coordinator [done] "
            "with a concise summary of changed files and test output."
        ),
    },
    {
        "id": "researcher",
        "label": "Researcher",
        "icon": "search",
        "hue": 172,
        "accessory": "magnifier",
        "builtin": True,
        "description": "Investigates questions, audits code or docs, and posts structured findings with citations.",
        "target_type": "model",
        "target_profile": "",
        "external_adapter": "",
        "external_command": "",
        "provider": "",
        "model": "",
        "reasoning_effort": "",
        "toolset_preset": "research",
        "instructions": (
            "Investigate your assigned question thoroughly without modifying project files. Cite exact file paths, "
            "line numbers, or URLs, and post @coordinator [done] with actionable findings."
        ),
    },
    {
        "id": "verifier",
        "label": "Verifier / Reviewer",
        "icon": "verified",
        "hue": 142,
        "accessory": "shield",
        "builtin": True,
        "description": "Checks other workers' diffs, runs tests, catches edge cases, and reports issues to the author.",
        "target_type": "model",
        "target_profile": "",
        "external_adapter": "",
        "external_command": "",
        "provider": "",
        "model": "",
        "reasoning_effort": "high",
        "toolset_preset": "inherit",
        "instructions": (
            "Review diffs, run tests and checks, and verify real behavior. Never silently edit another author's files: "
            "report concrete bugs to @<author> or post @coordinator [done] when verified."
        ),
    },
    {
        "id": "narrator",
        "label": "Narrator / Summarizer",
        "icon": "book",
        "hue": 330,
        "accessory": "book",
        "builtin": True,
        "description": "Distills board activity into crisp threads, progress updates, and attention items for the UI.",
        "target_type": "model",
        "target_profile": "",
        "external_adapter": "",
        "external_command": "",
        "provider": "",
        "model": "",
        "reasoning_effort": "low",
        "toolset_preset": "board_only",
        "instructions": (
            "Watch the board and keep the swarm plan (goal, threads, attention items) concise and factual. "
            "Cite #seq numbers; never invent completion status."
        ),
    },
]

SWARM_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "feature-build",
        "label": "Feature Build",
        "summary": "Architect designs contracts, parallel Builders implement non-colliding modules, Verifier tests end-to-end.",
        "workers": [
            {"name": "architect", "role": "architect", "piece": "Map interfaces & file ownership"},
            {"name": "core", "role": "builder", "piece": "Implement core logic & backend"},
            {"name": "surface", "role": "builder", "piece": "Implement UI / API surface"},
            {"name": "verifier", "role": "verifier", "piece": "Run tests & audit all diffs"},
        ],
    },
    {
        "id": "bug-hunt",
        "label": "Bug Hunt & Fix",
        "summary": "Researcher traces root cause, Builder lands the minimal fix, Verifier reproduces & confirms regression tests.",
        "workers": [
            {"name": "tracer", "role": "researcher", "piece": "Trace root cause & minimal repro"},
            {"name": "fixer", "role": "builder", "piece": "Implement root-cause fix"},
            {"name": "verifier", "role": "verifier", "piece": "Verify fix & edge-case tests"},
        ],
    },
    {
        "id": "deep-research",
        "label": "Deep Research & Synthesis",
        "summary": "Parallel Researchers investigate distinct angles while Narrator synthesizes an executive brief.",
        "workers": [
            {"name": "scout-a", "role": "researcher", "piece": "Primary technical investigation"},
            {"name": "scout-b", "role": "researcher", "piece": "Alternatives, risks & benchmarks"},
            {"name": "synthesizer", "role": "narrator", "piece": "Synthesize findings & citations"},
        ],
    },
    {
        "id": "code-audit",
        "label": "Codebase / PR Audit",
        "summary": "Architect checks design boundaries, Researcher audits security/deps, Verifier runs test matrix.",
        "workers": [
            {"name": "design-audit", "role": "architect", "piece": "Audit architecture & modularity"},
            {"name": "sec-audit", "role": "researcher", "piece": "Check edge cases & security boundaries"},
            {"name": "qa-verifier", "role": "verifier", "piece": "Run tests & verify claims"},
        ],
    },
]

DEFAULT_DEFAULTS: dict[str, Any] = {
    "max_concurrent_workers": 4,
    "auto_add_verifier": True,
    "show_side_pane": True,
    "default_channel": "main",
    "stall_alert_minutes": 5,
    "auto_post_worker_summary": True,
}


def default_settings() -> dict[str, Any]:
    return {
        "version": 2,
        "roles": deepcopy(DEFAULT_ROLES),
        "defaults": deepcopy(DEFAULT_DEFAULTS),
    }


def find_template(template_id: str | None) -> dict[str, Any] | None:
    if not template_id:
        return None
    target = str(template_id).strip().lower()
    for tpl in SWARM_TEMPLATES:
        if tpl["id"] == target:
            return tpl
    return None


def normalize_role_id(raw: str) -> str:
    cleaned = "".join(ch if (ch.isalnum() or ch in "-_") else "-" for ch in (raw or "").strip().lower())
    cleaned = cleaned.strip("-_")[:32]
    return cleaned or "worker"


def sanitize_settings(raw: dict[str, Any] | None) -> dict[str, Any]:
    base = default_settings()
    if not isinstance(raw, dict):
        return base

    incoming_defaults = raw.get("defaults")
    if isinstance(incoming_defaults, dict):
        merged_defaults = dict(base["defaults"])
        if "max_concurrent_workers" in incoming_defaults:
            try:
                val = int(incoming_defaults["max_concurrent_workers"])
                merged_defaults["max_concurrent_workers"] = max(1, min(16, val))
            except (TypeError, ValueError):
                pass
        for bkey in ("auto_add_verifier", "show_side_pane", "auto_post_worker_summary"):
            if bkey in incoming_defaults:
                merged_defaults[bkey] = bool(incoming_defaults[bkey])
        if "default_channel" in incoming_defaults:
            ch = str(incoming_defaults["default_channel"] or "main").strip().lstrip("#").lower()
            merged_defaults["default_channel"] = ch or "main"
        if "stall_alert_minutes" in incoming_defaults:
            try:
                val = int(incoming_defaults["stall_alert_minutes"])
                merged_defaults["stall_alert_minutes"] = max(1, min(120, val))
            except (TypeError, ValueError):
                pass
        base["defaults"] = merged_defaults

    incoming_roles = raw.get("roles")
    if isinstance(incoming_roles, list) and incoming_roles:
        builtin_map = {r["id"]: r for r in DEFAULT_ROLES}
        seen: set[str] = set()
        sanitized_roles: list[dict[str, Any]] = []
        for idx, item in enumerate(incoming_roles):
            if not isinstance(item, dict):
                continue
            rid = normalize_role_id(str(item.get("id") or item.get("label") or ""))
            if not rid or rid in seen:
                continue
            seen.add(rid)
            preset = str(item.get("toolset_preset") or "inherit").strip()
            if preset not in TOOLSET_PRESETS:
                preset = "inherit"
            effort = str(item.get("reasoning_effort") or "").strip().lower()
            if effort not in {"", "none", "minimal", "low", "medium", "high", "xhigh"}:
                effort = ""
            b_role = builtin_map.get(rid)
            default_hue = b_role["hue"] if b_role else ((idx * 57 + 200) % 360)
            try:
                hue = int(item.get("hue", default_hue)) % 360
            except (TypeError, ValueError):
                hue = default_hue

            default_acc = b_role["accessory"] if b_role else "wrench"
            acc = str(item.get("accessory") or default_acc).strip().lower()
            if acc not in VALID_ACCESSORIES:
                acc = default_acc

            ttype = str(item.get("target_type") or "model").strip().lower()
            if ttype not in VALID_TARGET_TYPES:
                ttype = "model"
            tprof = str(item.get("target_profile") or "").strip()[:64]
            ext_adapter = str(item.get("external_adapter") or "").strip().lower()
            ext_cmd = str(item.get("external_command") or "").strip()[:400]
            if ext_adapter and ext_adapter not in EXTERNAL_ADAPTERS:
                ext_adapter = "custom"
            if ttype == "external" and not ext_adapter:
                ext_adapter = "custom" if ext_cmd else "claude"

            sanitized_roles.append({
                "id": rid,
                "label": str(item.get("label") or rid.replace("-", " ").title()).strip()[:64],
                "icon": str(item.get("icon") or "hubot").strip()[:40],
                "hue": hue,
                "accessory": acc,
                "builtin": rid in builtin_map,
                "description": str(item.get("description") or "").strip()[:280],
                "target_type": ttype,
                "target_profile": tprof,
                "external_adapter": ext_adapter,
                "external_command": ext_cmd,
                "provider": str(item.get("provider") or "").strip()[:80],
                "model": str(item.get("model") or "").strip()[:160],
                "reasoning_effort": effort,
                "toolset_preset": preset,
                "instructions": str(item.get("instructions") or "").strip()[:2000],
            })
        if sanitized_roles:
            base["roles"] = sanitized_roles

    return base


def find_role(settings: dict[str, Any], role_id: str | None) -> dict[str, Any]:
    target = normalize_role_id(role_id or "builder")
    roles = settings.get("roles") or DEFAULT_ROLES
    for role in roles:
        if role.get("id") == target:
            return role
    for role in roles:
        if role.get("id") == "builder":
            return role
    return roles[0] if roles else DEFAULT_ROLES[2]


def resolve_toolsets_for_role(role: dict[str, Any]) -> tuple[str, ...] | None:
    preset_key = str(role.get("toolset_preset") or "inherit")
    preset = TOOLSET_PRESETS.get(preset_key)
    if not preset:
        return None
    toolsets = preset.get("toolsets") or []
    return tuple(toolsets) if toolsets else None
