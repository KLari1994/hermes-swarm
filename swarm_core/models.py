"""Discover available Hermes providers & models using ONLY public plugin APIs.

Combines:
1. Live catalog synced from Hermes Desktop (`host.request('model.options')`), when present.
2. Active Hermes profile config (`hermes_cli.config.load_config`) + `providers.list_providers()` +
   `hermes_cli.auth.get_provider_auth_state` + cached provider model lists under `$HERMES_HOME`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .storage import SwarmStore


def _read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _hermes_home() -> Path:
    try:
        from hermes_constants import get_hermes_home

        return Path(get_hermes_home())
    except Exception:
        return Path.home() / ".hermes"


def _load_hermes_config() -> dict[str, Any]:
    try:
        from hermes_cli.config import load_config

        cfg = load_config()
        return cfg if isinstance(cfg, dict) else {}
    except Exception:
        return {}


def _provider_auth_authenticated(slug: str) -> bool:
    try:
        from hermes_cli.auth import get_provider_auth_state

        state = get_provider_auth_state(slug)
        if isinstance(state, dict):
            return bool(state.get("authenticated") or state.get("logged_in") or state.get("has_credentials"))
        return bool(state)
    except Exception:
        return False


def _models_from_disk_cache(home: Path) -> dict[str, list[str]]:
    """Read credential-free model IDs from Hermes's provider_models_cache.json if present."""
    raw = _read_json(home / "provider_models_cache.json")
    result: dict[str, list[str]] = {}
    if not isinstance(raw, dict):
        return result
    for key, val in raw.items():
        models: list[str] = []
        items = val.get("models") if isinstance(val, dict) else val
        if isinstance(items, list):
            for entry in items:
                if isinstance(entry, str) and entry.strip():
                    models.append(entry.strip())
                elif isinstance(entry, dict):
                    mid = str(entry.get("id") or entry.get("model") or "").strip()
                    if mid:
                        models.append(mid)
        if models:
            result[str(key).strip().lower()] = models
    return result


def get_available_models(store: SwarmStore) -> dict[str, Any]:
    """Return a merged, credential-free inventory of Hermes providers & models."""
    cfg = _load_hermes_config()
    model_cfg = cfg.get("model") if isinstance(cfg.get("model"), dict) else {}
    current_provider = str(model_cfg.get("provider") or "").strip()
    current_model = str(
        model_cfg.get("default")
        if isinstance(model_cfg, dict)
        else (cfg.get("model") or "")
    ).strip()

    cached = store.load_cached_models()
    providers_by_slug: dict[str, dict[str, Any]] = {}

    # Seed from synced Desktop model.options if available (most authoritative & freshest).
    if cached and isinstance(cached.get("providers"), list):
        if not current_provider:
            current_provider = str(cached.get("current_provider") or "").strip()
        if not current_model:
            current_model = str(cached.get("current_model") or "").strip()
        for row in cached["providers"]:
            slug = str(row.get("slug") or "").strip()
            if slug:
                providers_by_slug[slug] = {
                    "slug": slug,
                    "name": str(row.get("name") or slug),
                    "authenticated": bool(row.get("authenticated", True)),
                    "is_current": bool(row.get("is_current", slug == current_provider)),
                    "models": list(row.get("models") or []),
                }

    # Supplement from Hermes public providers registry + config + disk cache.
    disk_models = _models_from_disk_cache(_hermes_home())
    try:
        from providers import list_providers

        for prof in list_providers():
            slug = str(getattr(prof, "name", "") or "").strip()
            if not slug:
                continue
            label = str(getattr(prof, "label", "") or slug).strip()
            auth = _provider_auth_authenticated(slug) or (slug == current_provider)
            existing = providers_by_slug.get(slug)
            if existing is None:
                m_list = [{"id": m, "label": m, "featured": False} for m in disk_models.get(slug.lower(), [])]
                providers_by_slug[slug] = {
                    "slug": slug,
                    "name": label,
                    "authenticated": auth,
                    "is_current": slug == current_provider,
                    "models": m_list,
                }
            else:
                if auth:
                    existing["authenticated"] = True
                if not existing["models"] and disk_models.get(slug.lower()):
                    existing["models"] = [
                        {"id": m, "label": m, "featured": False}
                        for m in disk_models[slug.lower()]
                    ]
    except Exception:
        pass

    # Include custom_providers declared in config.yaml
    custom_providers = cfg.get("custom_providers")
    if isinstance(custom_providers, list):
        for cp in custom_providers:
            if not isinstance(cp, dict):
                continue
            name = str(cp.get("name") or "").strip()
            if not name:
                continue
            slug = f"custom:{name}" if not name.startswith("custom:") else name
            if slug not in providers_by_slug:
                m_id = str(cp.get("model") or "").strip()
                providers_by_slug[slug] = {
                    "slug": slug,
                    "name": name,
                    "authenticated": True,
                    "is_current": slug == current_provider,
                    "models": [{"id": m_id, "label": m_id, "featured": True}] if m_id else [],
                }

    # Ensure current provider/model always appears in the inventory
    if current_provider:
        row = providers_by_slug.setdefault(
            current_provider,
            {
                "slug": current_provider,
                "name": current_provider,
                "authenticated": True,
                "is_current": True,
                "models": [],
            },
        )
        row["is_current"] = True
        row["authenticated"] = True
        if current_model and not any(m.get("id") == current_model for m in row["models"]):
            row["models"].insert(0, {"id": current_model, "label": current_model, "featured": True})

    # Sort: current first, then authenticated, then alphabetical
    providers_list = sorted(
        providers_by_slug.values(),
        key=lambda p: (not p.get("is_current"), not p.get("authenticated"), p.get("name", "").lower()),
    )

    return {
        "current_provider": current_provider,
        "current_model": current_model,
        "providers": providers_list,
        "synced_at": cached.get("synced_at") if cached else None,
    }
