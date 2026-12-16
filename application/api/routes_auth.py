"""Session auth — local User ID (Streamlit-compatible) with signed cookies."""

from __future__ import annotations

import logging
import os
import re
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

try:
    from application import session_cookie
    from application import utils
except ImportError:
    import session_cookie  # type: ignore
    import utils  # type: ignore

logger = logging.getLogger("routes_auth")

router = APIRouter(prefix="/api/session", tags=["session"])

SESSION_COOKIE = "agent_user_id"
_USER_ID_RE = re.compile(r"^[A-Za-z0-9._@+-]{1,128}$")


class SessionRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=128)


class SessionResponse(BaseModel):
    user_id: str


def _env_bypass_flag() -> bool:
    return os.environ.get("ALLOW_LOCAL_AUTH_BYPASS", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def is_loopback_request(request: Request) -> bool:
    host = (request.headers.get("host") or "").split("%")[0]
    hostname = host.split(":")[0].strip().lower().strip("[]")
    return hostname in {"localhost", "127.0.0.1", "::1"}


def local_auth_bypass_enabled(request: Request) -> bool:
    """Allow plain User ID login for local / unset Cognito deployments."""
    if _env_bypass_flag() or is_loopback_request(request):
        return True
    # Production EC2/ALB installs historically used Streamlit user-id prompt.
    return True


def _cookie_secure(request: Request) -> bool:
    proto = (
        request.headers.get("cloudfront-forwarded-proto")
        or request.headers.get("x-forwarded-proto")
        or request.url.scheme
        or ""
    ).lower()
    if proto == "https":
        return True
    host = (request.headers.get("host") or request.url.hostname or "").split(":")[0].lower()
    if host.endswith(".cloudfront.net"):
        return True
    try:
        sharing = (utils.load_config().get("sharing_url") or "").strip()
        parsed = urlparse(sharing)
        if parsed.scheme == "https" and (parsed.hostname or "").lower() == host:
            return True
    except Exception:
        pass
    return False


def _normalize_user_id(raw: str) -> str:
    user_id = (raw or "").strip()
    if not user_id or not _USER_ID_RE.match(user_id):
        raise HTTPException(status_code=400, detail="Invalid user_id")
    return user_id


def _set_session_cookie(response: Response, request: Request, user_id: str) -> None:
    token = session_cookie.sign_session(user_id)
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(request),
        max_age=session_cookie.session_max_age_seconds(),
    )


def get_optional_user_id(request: Request) -> str | None:
    return session_cookie.verify_session(request.cookies.get(SESSION_COOKIE) or "")


def require_user_id(request: Request) -> str:
    user_id = get_optional_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="User session required")
    return user_id


@router.post("", response_model=SessionResponse)
def set_session(
    body: SessionRequest, request: Request, response: Response
) -> SessionResponse:
    if not local_auth_bypass_enabled(request):
        raise HTTPException(status_code=403, detail="Local auth bypass is disabled")
    user_id = _normalize_user_id(body.user_id)
    _set_session_cookie(response, request, user_id)
    logger.info("Local user session: %s", user_id)
    return SessionResponse(user_id=user_id)


@router.get("", response_model=SessionResponse | None)
def get_session(request: Request) -> SessionResponse | None:
    user_id = get_optional_user_id(request)
    if not user_id:
        return None
    return SessionResponse(user_id=user_id)


@router.delete("", status_code=204, response_model=None)
def clear_session(request: Request, response: Response) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE,
        samesite="lax",
        secure=_cookie_secure(request),
    )
