"""App configuration endpoints for the Agent Runtime UI."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from pydantic import BaseModel

try:
    from application import utils
    from application.api.routes_auth import get_optional_user_id
except ImportError:
    import utils  # type: ignore
    from routes_auth import get_optional_user_id  # type: ignore

logger = logging.getLogger("routes_config")

router = APIRouter(prefix="/api/config", tags=["config"])


class DefaultsPatch(BaseModel):
    default_mcp_servers: list[str] | None = None
    default_platform: str | None = None
    default_agent_type: str | None = None
    default_history_mode: str | None = None
    default_model: str | None = None


@router.get("")
def get_config(request: Request):
    user_id = get_optional_user_id(request)
    _, default_mcp = utils.get_user_tool_defaults(user_id)
    default_mcp = [m for m in default_mcp if m in utils.MCP_OPTIONS]
    settings = utils.load_user_settings(user_id) if user_id else {}
    config = utils.load_config()

    platform = settings.get("platform", utils.DEFAULT_PLATFORM)
    agent_type = settings.get("agent_type", utils.DEFAULT_AGENT_TYPE)
    history_mode = settings.get("history_mode", utils.DEFAULT_HISTORY_MODE)
    model_name = settings.get("model_name", utils.DEFAULT_MODEL)

    return {
        "projectName": config.get("projectName", "agentcore"),
        "mcp_servers": list(utils.MCP_OPTIONS),
        "models": list(utils.MODELS),
        "platforms": list(utils.PLATFORMS),
        "agent_types": list(utils.AGENT_TYPES),
        "modes": list(utils.MODES),
        "default_model": model_name if model_name in utils.MODELS else utils.DEFAULT_MODEL,
        "default_mcp_servers": default_mcp or list(utils.DEFAULT_MCP_SERVERS),
        "default_platform": platform if platform in utils.PLATFORMS else utils.DEFAULT_PLATFORM,
        "default_agent_type": (
            agent_type if agent_type in utils.AGENT_TYPES else utils.DEFAULT_AGENT_TYPE
        ),
        "default_history_mode": (
            history_mode
            if history_mode in {"Enable", "Disable"}
            else utils.DEFAULT_HISTORY_MODE
        ),
    }


@router.patch("/defaults")
def patch_defaults(body: DefaultsPatch, request: Request):
    user_id = get_optional_user_id(request)
    if user_id:
        utils.save_user_tool_defaults(
            user_id,
            mcp_servers=body.default_mcp_servers,
            platform=body.default_platform,
            agent_type=body.default_agent_type,
            history_mode=body.default_history_mode,
            model_name=body.default_model,
        )
    else:
        utils.save_favorite_tools(mcp_servers=body.default_mcp_servers)
    return {"ok": True}
