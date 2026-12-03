"""Hermes DelegationProvider backed by Swarm's 'Who handles what' role-to-model table.

When enabled (`delegation.backend: swarm-roles` or `/delegation swarm-roles`), Hermes's native
`delegate_task` tool gains a `swarm_role` parameter whose choices come straight from
Settings → Plugins → Swarm.
"""

from __future__ import annotations

from typing import Any

from .engine import get_engine


def build_delegation_provider():
    """Return a DelegationProvider instance when running inside Hermes, else None."""
    try:
        from agent.delegation_provider import DelegationProvider, DelegationRouteError
    except Exception:
        return None

    class SwarmRolesDelegationProvider(DelegationProvider):
        display_name = "Hermes Swarm Roles"
        summary = "Route delegate_task subagents by role using Settings → Plugins → Swarm."

        @property
        def name(self) -> str:
            return "swarm-roles"

        def _worker_roles(self) -> list[dict[str, Any]]:
            roles = get_engine().store.load_settings().get("roles") or []
            return [r for r in roles if r.get("id") != "coordinator"] or list(roles)

        def task_parameters(self, config: dict[str, Any]) -> dict[str, Any]:
            roles = self._worker_roles()
            if not roles:
                return {}
            desc = "; ".join(
                f"{r['id']}: {r.get('description') or r.get('label', r['id'])}"
                for r in roles
            )
            return {
                "swarm_role": {
                    "type": "string",
                    "enum": [r["id"] for r in roles],
                    "description": f"Swarm role routing ({desc}).",
                }
            }

        def description(self, config: dict[str, Any]) -> str:
            return (
                "Set `swarm_role` per task to route each subagent to the model configured in "
                "Settings → Plugins → Swarm."
            )

        def route_task(self, task: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
            requested = (task.get("swarm_role") or "").strip().lower()
            if not requested:
                return dict(config)
            roles = self._worker_roles()
            match = next((r for r in roles if r.get("id") == requested), None)
            if match is None:
                raise DelegationRouteError(f"Unknown swarm_role {requested!r}.")
            label = match.get("label") or requested
            if match.get("target_type") == "profile" and match.get("target_profile"):
                return {"profile": str(match["target_profile"]).strip(), "label": label}
            route: dict[str, Any] = {"label": label}
            if match.get("provider"):
                route["provider"] = match["provider"]
            if match.get("model"):
                route["model"] = match["model"]
            if match.get("reasoning_effort"):
                route["reasoning_effort"] = match["reasoning_effort"]
            return route if (route.get("provider") or route.get("model")) else {**dict(config), "label": label}

    return SwarmRolesDelegationProvider()
