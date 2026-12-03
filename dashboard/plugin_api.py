"""FastAPI routes for Hermes Swarm, mounted under /api/plugins/hermes-swarm/."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from swarm_core.engine import get_engine  # noqa: E402

router = APIRouter()


async def _json_body(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


@router.get("/health")
async def health() -> dict[str, Any]:
    eng = get_engine()
    return {"ok": True, "plugin": "hermes-swarm", "rev": await asyncio.to_thread(eng.store.global_rev)}


@router.get("/rev")
async def rev() -> dict[str, Any]:
    eng = get_engine()
    return {"rev": await asyncio.to_thread(eng.store.global_rev)}


@router.get("/state")
async def state(swarm_id: str | None = Query(None)) -> dict[str, Any]:
    eng = get_engine()

    def _load() -> dict[str, Any]:
        swarms = eng.list_swarms(include_archived=True)
        selected_id = swarm_id
        if not selected_id and swarms:
            selected_id = swarms[0]["id"]
        active = None
        if selected_id:
            try:
                active = eng.get_swarm_snapshot(selected_id, include_messages=True, msg_limit=200)
            except ValueError:
                active = None
        return {
            "rev": eng.store.global_rev(),
            "swarms": swarms,
            "active": active,
            "settings": eng.get_settings(),
            "models": eng.get_models(),
            "targets": eng.get_targets(),
        }

    return await asyncio.to_thread(_load)


@router.get("/swarms")
async def list_swarms(include_archived: bool = Query(True)) -> dict[str, Any]:
    eng = get_engine()
    rows = await asyncio.to_thread(eng.list_swarms, include_archived=include_archived)
    return {"swarms": rows}


@router.post("/swarms")
async def create_swarm(request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    try:
        snap = await asyncio.to_thread(
            eng.create_swarm,
            title=str(body.get("title") or ""),
            goal_line=str(body.get("goal_line") or ""),
            cwd=str(body.get("cwd") or ""),
            coordinator_provider=str(body.get("coordinator_provider") or ""),
            coordinator_model=str(body.get("coordinator_model") or ""),
            template_id=str(body.get("template_id") or ""),
            starter_workers=body.get("starter_workers"),
        )
        return {"ok": True, "swarm": snap}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/swarms/{swarm_id}/export")
async def export_swarm(swarm_id: str) -> dict[str, Any]:
    eng = get_engine()
    try:
        md = await asyncio.to_thread(eng.export_swarm_markdown, swarm_id)
        return {"ok": True, "swarm_id": swarm_id, "markdown": md}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/swarms/{swarm_id}")
async def get_swarm(swarm_id: str, msg_limit: int = Query(200)) -> dict[str, Any]:
    eng = get_engine()
    try:
        snap = await asyncio.to_thread(eng.get_swarm_snapshot, swarm_id, include_messages=True, msg_limit=msg_limit)
        return {"ok": True, "swarm": snap}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.patch("/swarms/{swarm_id}")
async def patch_swarm(swarm_id: str, request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    try:
        snap = None
        if any(k in body for k in ("goal_title", "goal_line", "threads", "attention", "milestones", "tasks")):
            snap = await asyncio.to_thread(
                eng.update_plan,
                swarm_id,
                goal_title=body.get("goal_title"),
                goal_line=body.get("goal_line"),
                tasks=body.get("tasks"),
                threads=body.get("threads"),
                attention=body.get("attention"),
                milestones=body.get("milestones"),
            )
        if body.get("title"):
            snap = await asyncio.to_thread(eng.update_swarm_title, swarm_id, str(body["title"]), body.get("goal_line"))
        if body.get("coordinator_session_id"):
            snap = await asyncio.to_thread(
                eng.attach_coordinator_session, swarm_id, str(body["coordinator_session_id"])
            )
        if body.get("status"):
            snap = await asyncio.to_thread(
                eng.set_swarm_status, swarm_id, str(body["status"]), str(body.get("done_summary") or "")
            )
        if snap is None:
            snap = await asyncio.to_thread(eng.get_swarm_snapshot, swarm_id)
        return {"ok": True, "swarm": snap}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/swarms/{swarm_id}")
async def delete_swarm(swarm_id: str) -> dict[str, Any]:
    eng = get_engine()
    return await asyncio.to_thread(eng.delete_swarm, swarm_id)


@router.post("/swarms/{swarm_id}/channels")
async def create_channel(swarm_id: str, request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    try:
        ch = await asyncio.to_thread(eng.create_channel, swarm_id, str(body.get("name") or ""), str(body.get("topic") or ""))
        return {"ok": True, "channel": ch}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/swarms/{swarm_id}/workers")
async def add_worker(swarm_id: str, request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    try:
        res = await asyncio.to_thread(
            eng.add_worker,
            swarm_id,
            name=str(body.get("name") or ""),
            brief=str(body.get("brief") or ""),
            role=str(body.get("role") or "builder"),
            piece=str(body.get("piece") or ""),
            provider=str(body.get("provider") or ""),
            model=str(body.get("model") or ""),
            reasoning_effort=str(body.get("reasoning_effort") or ""),
            channel=str(body.get("channel") or "main"),
            launch=bool(body.get("launch", True)),
            target_type=str(body.get("target_type") or ""),
            target_profile=str(body.get("target_profile") or ""),
            external_adapter=str(body.get("external_adapter") or ""),
            external_command=str(body.get("external_command") or ""),
        )
        return {"ok": True, **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/swarms/{swarm_id}/workers/{worker_name}/model")
async def switch_worker_model(swarm_id: str, worker_name: str, request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    try:
        res = await asyncio.to_thread(
            eng.switch_worker_model,
            swarm_id,
            worker_name,
            provider=str(body.get("provider") or ""),
            model=str(body.get("model") or ""),
            reasoning_effort=body.get("reasoning_effort"),
            relaunch=bool(body.get("relaunch", False)),
            reason=str(body.get("reason") or "Switched from Swarm UI"),
        )
        return {"ok": True, **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/swarms/{swarm_id}/workers/{worker_name}/run")
async def run_worker_turn(swarm_id: str, worker_name: str, request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    try:
        res = await asyncio.to_thread(
            eng.run_worker_turn,
            swarm_id,
            worker_name,
            str(body.get("instruction") or ""),
            provider=body.get("provider"),
            model=body.get("model"),
        )
        return {"ok": True, **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/swarms/{swarm_id}/workers/{worker_name}/steer")
async def steer_worker(swarm_id: str, worker_name: str, request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    try:
        res = await asyncio.to_thread(
            eng.steer_worker,
            swarm_id,
            worker_name,
            str(body.get("text") or ""),
            author=str(body.get("author") or "user"),
        )
        return {"ok": True, **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/swarms/{swarm_id}/workers/{worker_name}/kill")
async def kill_worker(swarm_id: str, worker_name: str, request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    try:
        res = await asyncio.to_thread(
            eng.kill_worker,
            swarm_id,
            worker_name,
            reason=str(body.get("reason") or "Stopped from Swarm UI"),
        )
        return {"ok": True, **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/swarms/{swarm_id}/board")
async def post_board(swarm_id: str, request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    try:
        msg = await asyncio.to_thread(
            eng.post_board_message,
            swarm_id,
            author=str(body.get("author") or "user"),
            body=str(body.get("text") or body.get("body") or ""),
            channel=str(body.get("channel") or "main"),
        )
        return {"ok": True, "message": msg}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/settings")
async def get_settings() -> dict[str, Any]:
    eng = get_engine()
    return await asyncio.to_thread(eng.get_settings)


@router.put("/settings")
@router.post("/settings")
async def put_settings(request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    saved = await asyncio.to_thread(eng.update_settings, body)
    return {"ok": True, "settings": saved}


@router.get("/models")
async def get_models() -> dict[str, Any]:
    eng = get_engine()
    return await asyncio.to_thread(eng.get_models)


@router.post("/models/sync")
async def sync_models(request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    saved = await asyncio.to_thread(eng.sync_models, body)
    return {"ok": True, "synced": saved}


@router.get("/targets")
async def get_targets() -> dict[str, Any]:
    eng = get_engine()
    return await asyncio.to_thread(eng.get_targets)


@router.get("/swarms/{swarm_id}/reel")
async def get_reel(swarm_id: str) -> dict[str, Any]:
    eng = get_engine()
    frames = await asyncio.to_thread(eng.get_reel_frames, swarm_id, include_data_urls=True)
    return {"ok": True, "swarm_id": swarm_id, "frames": frames}


@router.post("/swarms/{swarm_id}/reel")
async def add_reel(swarm_id: str, request: Request) -> dict[str, Any]:
    body = await _json_body(request)
    eng = get_engine()
    try:
        frame = await asyncio.to_thread(
            eng.add_reel_frame,
            swarm_id,
            path=str(body.get("path") or ""),
            caption=str(body.get("caption") or ""),
            author=str(body.get("author") or "user"),
            seq=int(body.get("seq", 0) or 0),
        )
        return {"ok": True, "frame": frame}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
