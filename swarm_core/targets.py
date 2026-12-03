"""Hybrid execution targets: discover named Hermes Profiles & external CLI agents (Claude Code, Codex, Devin, etc.).

Uses ONLY public Hermes APIs (`hermes_constants`, `hermes_yaml`, `hermes_cli.chat_launch`) and Python stdlib.
Never invokes a shell (`shell=False` always).
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .roles import EXTERNAL_ADAPTERS


def _hermes_root() -> Path:
    try:
        from hermes_constants import get_hermes_home

        home = Path(get_hermes_home())
        # If running inside a named profile (`~/.hermes/profiles/<name>`), climb to root `~/.hermes`
        if home.parent.name == "profiles":
            return home.parent.parent
        return home
    except Exception:
        return Path.home() / ".hermes"


def _read_profile_model(profile_dir: Path) -> tuple[str, str]:
    cfg_path = profile_dir / "config.yaml"
    if not cfg_path.is_file():
        return "", ""
    try:
        from hermes_yaml import safe_load

        data = safe_load(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return "", ""
        model_cfg = data.get("model")
        if isinstance(model_cfg, dict):
            return str(model_cfg.get("provider") or "").strip(), str(model_cfg.get("default") or model_cfg.get("model") or "").strip()
        if isinstance(model_cfg, str):
            return "", model_cfg.strip()
    except Exception:
        pass
    return "", ""


def list_hermes_profiles() -> list[dict[str, Any]]:
    """Return credential-free summaries of named Hermes profiles under `~/.hermes/profiles/`."""
    root = _hermes_root()
    profiles_dir = root / "profiles"
    out: list[dict[str, Any]] = []
    if not profiles_dir.is_dir():
        return out
    for child in sorted(profiles_dir.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        provider, model = _read_profile_model(child)
        has_soul = (child / "SOUL.md").is_file()
        out.append({
            "name": child.name,
            "provider": provider,
            "model": model,
            "has_soul": has_soul,
        })
    return out


def list_external_adapters() -> list[dict[str, Any]]:
    """Return supported external CLI/ACP adapters with live host availability."""
    out: list[dict[str, Any]] = []
    for key, spec in EXTERNAL_ADAPTERS.items():
        binary = spec.get("binary") or ""
        resolved = shutil.which(binary) if binary else None
        out.append({
            "id": key,
            "label": spec["label"],
            "binary": binary,
            "available": bool(resolved) if binary else True,
            "path": resolved or "",
            "description": spec["description"],
        })
    return out


def get_available_targets() -> dict[str, Any]:
    return {
        "profiles": list_hermes_profiles(),
        "external_adapters": list_external_adapters(),
    }


def _hermes_cli_argv() -> list[str]:
    try:
        from hermes_cli.chat_launch import hermes_command

        cmd = hermes_command()
        if isinstance(cmd, (list, tuple)) and cmd:
            return [str(x) for x in cmd]
        if isinstance(cmd, str) and cmd.strip():
            return [cmd.strip()]
    except Exception:
        pass
    found = shutil.which("hermes")
    if found:
        return [found]
    local = Path.home() / ".local" / "bin" / "hermes"
    if local.is_file():
        return [str(local)]
    raise FileNotFoundError("Could not locate the `hermes` executable on PATH.")


def build_profile_argv(
    profile_name: str,
    *,
    cwd: str = "",
    provider: str = "",
    model: str = "",
    reasoning_effort: str = "",
) -> list[str]:
    clean_profile = (profile_name or "").strip()
    if not clean_profile or any(ch in clean_profile for ch in ("/", "\\", "..", "\x00")):
        raise ValueError(f"Invalid Hermes profile name: {profile_name!r}")
    argv = [*_hermes_cli_argv(), "-p", clean_profile, "chat", "--query-file", "-", "--oneshot", "-Q", "--source", "tool"]
    if cwd and Path(cwd).is_dir():
        argv.extend(["--in", cwd])
    if provider:
        argv.extend(["--provider", provider])
    if model:
        argv.extend(["-m", model])
    if reasoning_effort:
        argv.extend(["--reasoning", reasoning_effort])
    return argv


def build_external_argv(
    adapter_id: str,
    prompt: str,
    *,
    custom_command: str = "",
) -> tuple[list[str], str | None]:
    """Return (argv, stdin_text) for an external CLI agent. Never uses a shell."""
    aid = (adapter_id or "").strip().lower()
    if aid == "custom" or (not aid and custom_command.strip()):
        tpl = (custom_command or "").strip()
        if not tpl:
            raise ValueError("Custom external command template is empty.")
        tokens = shlex.split(tpl)
        if not tokens:
            raise ValueError("Custom external command template is empty.")
        binary = shutil.which(tokens[0]) or (tokens[0] if Path(tokens[0]).is_file() else None)
        if not binary:
            raise FileNotFoundError(f"External CLI binary {tokens[0]!r} not found on PATH.")
        replaced = False
        argv: list[str] = [binary]
        for tok in tokens[1:]:
            if "{prompt}" in tok:
                argv.append(tok.replace("{prompt}", prompt))
                replaced = True
            else:
                argv.append(tok)
        return argv, (None if replaced else prompt)

    spec = EXTERNAL_ADAPTERS.get(aid)
    if not spec or not spec.get("argv"):
        raise ValueError(f"Unknown external adapter: {adapter_id!r}")
    binary = shutil.which(spec["binary"])
    if not binary:
        raise FileNotFoundError(
            f"{spec['label']} (`{spec['binary']}`) is not installed on this host."
        )
    argv = [binary] + [tok.replace("{prompt}", prompt) for tok in spec["argv"][1:]]
    return argv, None


def spawn_cli_process(
    argv: list[str],
    *,
    cwd: str = "",
) -> subprocess.Popen[str]:
    run_cwd = cwd if (cwd and Path(cwd).is_dir()) else None
    env = dict(os.environ)
    env.setdefault("NO_COLOR", "1")
    return subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=run_cwd,
        env=env,
        shell=False,
    )
