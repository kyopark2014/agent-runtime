from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from application.api.routes_auth import require_user_id
from application import task_store, utils

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class TaskCreate(BaseModel):
    model_name: str | None = None
    mcp_servers: list[str] | None = None
    platform: str | None = None
    agent_type: str | None = None
    history_mode: str | None = None
    title: str = "New task"


class TaskPatch(BaseModel):
    title: str | None = None
    model_name: str | None = None
    mcp_servers: list[str] | None = None
    platform: str | None = None
    agent_type: str | None = None
    history_mode: str | None = None
    pinned: bool | None = None


def _resolve_defaults(
    user_id: str,
    *,
    mcp_servers: list[str] | None,
    platform: str | None,
    agent_type: str | None,
    history_mode: str | None,
    model_name: str | None,
) -> dict:
    settings = utils.load_user_settings(user_id)
    _, default_mcp = utils.get_user_tool_defaults(user_id)
    resolved_mcp = (
        list(mcp_servers) if mcp_servers is not None else list(default_mcp)
    )
    resolved_mcp = [m for m in resolved_mcp if m in utils.MCP_OPTIONS]

    resolved_platform = platform or settings.get("platform") or utils.DEFAULT_PLATFORM
    if resolved_platform not in utils.PLATFORMS:
        resolved_platform = utils.DEFAULT_PLATFORM

    resolved_agent_type = (
        agent_type or settings.get("agent_type") or utils.DEFAULT_AGENT_TYPE
    )
    if resolved_agent_type not in utils.AGENT_TYPES:
        resolved_agent_type = utils.DEFAULT_AGENT_TYPE

    resolved_history = (
        history_mode or settings.get("history_mode") or utils.DEFAULT_HISTORY_MODE
    )
    if resolved_history not in {"Enable", "Disable"}:
        resolved_history = utils.DEFAULT_HISTORY_MODE

    resolved_model = model_name or settings.get("model_name") or utils.DEFAULT_MODEL
    if resolved_model not in utils.MODELS:
        resolved_model = utils.DEFAULT_MODEL

    return {
        "mcp_servers": resolved_mcp,
        "platform": resolved_platform,
        "agent_type": resolved_agent_type,
        "history_mode": resolved_history,
        "model_name": resolved_model,
    }


@router.get("")
def list_tasks(request: Request, limit: int = 100):
    user_id = require_user_id(request)
    return {"tasks": task_store.list_tasks(user_id, limit=limit)}


@router.get("/search")
def search_tasks(request: Request, q: str = "", limit: int = 50):
    user_id = require_user_id(request)
    query = (q or "").strip()
    if not query:
        return {"tasks": []}
    return {"tasks": task_store.search_tasks(user_id, query, limit=limit)}


@router.post("")
def create_task(body: TaskCreate, request: Request):
    user_id = require_user_id(request)
    resolved = _resolve_defaults(
        user_id,
        mcp_servers=body.mcp_servers,
        platform=body.platform,
        agent_type=body.agent_type,
        history_mode=body.history_mode,
        model_name=body.model_name,
    )
    utils.save_user_tool_defaults(
        user_id,
        mcp_servers=resolved["mcp_servers"],
        platform=resolved["platform"],
        agent_type=resolved["agent_type"],
        history_mode=resolved["history_mode"],
        model_name=resolved["model_name"],
    )
    task = task_store.create_task(
        user_id,
        model_name=resolved["model_name"],
        mcp_servers=resolved["mcp_servers"],
        platform=resolved["platform"],
        agent_type=resolved["agent_type"],
        history_mode=resolved["history_mode"],
        title=body.title,
    )
    return task


@router.get("/{task_id}")
def get_task(task_id: str, request: Request):
    user_id = require_user_id(request)
    task = task_store.get_task(task_id, user_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.patch("/{task_id}")
def patch_task(task_id: str, body: TaskPatch, request: Request):
    user_id = require_user_id(request)
    task = task_store.get_task(task_id, user_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    patch = body.model_dump(exclude_unset=True)
    if "mcp_servers" in patch:
        patch["mcp_servers"] = [
            m for m in (patch["mcp_servers"] or []) if m in utils.MCP_OPTIONS
        ]
    if "platform" in patch and patch["platform"] not in utils.PLATFORMS:
        patch["platform"] = utils.DEFAULT_PLATFORM
    if "agent_type" in patch and patch["agent_type"] not in utils.AGENT_TYPES:
        patch["agent_type"] = utils.DEFAULT_AGENT_TYPE
    if "history_mode" in patch and patch["history_mode"] not in {"Enable", "Disable"}:
        patch["history_mode"] = utils.DEFAULT_HISTORY_MODE
    if "model_name" in patch and patch["model_name"] not in utils.MODELS:
        patch["model_name"] = utils.DEFAULT_MODEL

    updated = task_store.update_task(task_id, user_id, **patch)
    if updated and any(
        key in patch
        for key in ("mcp_servers", "platform", "agent_type", "history_mode", "model_name")
    ):
        utils.save_user_tool_defaults(
            user_id,
            mcp_servers=patch.get("mcp_servers"),
            platform=patch.get("platform"),
            agent_type=patch.get("agent_type"),
            history_mode=patch.get("history_mode"),
            model_name=patch.get("model_name"),
        )
    return updated


@router.delete("/{task_id}")
def remove_task(task_id: str, request: Request):
    user_id = require_user_id(request)
    if not task_store.delete_task(task_id, user_id):
        raise HTTPException(status_code=404, detail="Task not found")
    return {"ok": True}


@router.get("/{task_id}/messages")
def get_messages(task_id: str, request: Request):
    user_id = require_user_id(request)
    task = task_store.get_task_refreshing(task_id, user_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"messages": task_store.list_messages(task_id, user_id)}
