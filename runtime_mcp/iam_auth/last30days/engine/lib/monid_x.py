"""Monid X search backend (free tier) for last30days.

Calls Monid's REST gateway (https://api.monid.ai/v1/run) against the free
``sft`` provider endpoint ``/free/x/search``. Requires MONID_API_KEY.

Limits (Monid free tier, per workspace): 50 calls/hour and 200/day shared by
the instagram/youtube/tiktok/x/reddit/linkedin free tools. Each call returns
at most 10 posts, so this backend issues a single call per run regardless of
depth. The endpoint searches X through Google, so date filtering uses
``after:``/``before:`` (X's ``since:``/``until:`` are not understood). A query
with no hit answers 404, which is treated as "no results", not an error.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any, Dict, List

from . import http, log
from .relevance import token_overlap_relevance as _compute_relevance

_RUN_URL = "https://api.monid.ai/v1/run"
_PROVIDER = "sft"
_ENDPOINT = "/free/x/search"
_MAX_LIMIT = 10  # endpoint maximum


def _log(msg: str):
    log.source_log("MonidX", msg)


def search_x(
    topic: str,
    from_date: str,
    to_date: str,
    token: str = "",
    deadline: float | None = None,
    cancel: Any = None,
) -> Dict[str, Any]:
    """Search X via Monid free tier. Returns {"items": [...], "error"?: str}."""
    if not token:
        return {"items": [], "error": "No MONID_API_KEY configured"}

    if cancel is not None and cancel.is_set():
        return {"items": [], "error": "Monid research cancelled"}
    timeout = 90
    if deadline is not None:
        left = deadline - time.monotonic()
        if left <= 1:
            return {"items": [], "error": "Monid research timed out"}
        timeout = max(5, min(timeout, int(left)))

    query = f"{topic.strip()} after:{from_date} before:{to_date}"[:300]
    payload = {
        "provider": _PROVIDER,
        "endpoint": _ENDPOINT,
        "input": {"body": {"query": query, "limit": _MAX_LIMIT}},
    }
    _log(f"Searching: {query}")
    try:
        response = http.post(
            _RUN_URL,
            payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
            retries=1,
        )
    except http.HTTPError as exc:
        status = getattr(exc, "status_code", None)
        if status in (401, 403):
            return {"items": [], "error": f"Monid auth failed ({status})"}
        if status == 402:
            return {"items": [], "error": "Monid balance insufficient (402)"}
        if status == 429:
            return {"items": [], "error": "Monid free-tier rate limit reached (429)"}
        if status == 404:
            return {"items": []}  # no match for this query
        _log(f"HTTP error: {exc}")
        return {"items": [], "error": f"Monid HTTP error ({status})"}
    except Exception as exc:  # network/timeouts: fail over, don't crash
        _log(f"Error: {exc}")
        return {"items": [], "error": f"Monid request failed: {exc}"}

    status = response.get("status")
    if status == "BLOCKED":
        return {"items": [], "error": "Monid run blocked (budget or run cap)"}
    if status not in (None, "COMPLETED"):
        return {"items": [], "error": f"Monid run status {status}"}
    http_status = (response.get("providerResponse") or {}).get("httpStatus")
    if http_status == 404:
        return {"items": []}

    posts = (response.get("output") or {}).get("posts") or []
    items: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for post in posts:
        if not isinstance(post, dict):
            continue
        item = _parse_post(post, len(items), topic)
        if item and item["url"] not in seen:
            seen.add(item["url"])
            items.append(item)
    return {"items": items}


def parse_response(response: Dict[str, Any]) -> List[Dict[str, Any]]:
    return response.get("items", [])


def _parse_post(post: Dict[str, Any], index: int, query: str) -> Dict[str, Any] | None:
    author = post.get("author") or {}
    handle = str(author.get("handle", "")).lstrip("@")
    post_id = str(post.get("id", ""))
    url = post.get("url") or (f"https://x.com/{handle}/status/{post_id}" if handle and post_id else "")
    if not url:
        return None

    date = None
    posted_at = post.get("postedAt") or ""
    if posted_at:
        try:
            date = datetime.fromisoformat(posted_at.replace("Z", "+00:00")).strftime("%Y-%m-%d")
        except (ValueError, TypeError):
            pass

    text = str(post.get("text") or "").strip()[:500]
    from .query import leading_mentions

    return {
        "id": f"MX{index + 1}",
        "text": text,
        "url": url,
        "author_handle": handle,
        "date": date,
        "engagement": {
            "likes": _safe_int(post.get("likes")),
            "reposts": _safe_int(post.get("reposts")),
            "replies": _safe_int(post.get("comments")),
            "views": _safe_int(post.get("views")),
        },
        "mentioned_handles": leading_mentions(text),
        "relevance": _compute_relevance(query, text) if query else 0.7,
        "why_relevant": "",
    }


def _safe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None
