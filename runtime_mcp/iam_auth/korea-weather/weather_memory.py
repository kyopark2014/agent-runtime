"""
Recall home / residence location from AgentCore memory.

Used by korea-weather when the user does not name a place.
Optional dependency: mcp_memory (AGENTCORE_USER_ID optional).
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(__import__("sys").stderr)],
)
logger = logging.getLogger("korea-weather.memory")

DEFAULT_QUERY = "집 주소 자택 거주 지역 동네 홈 주소 home address residence"
LOCATION_NOT_FOUND = "LOCATION_NOT_FOUND"


def memory_contents_to_text(contents) -> str:
    """Flatten recall_memory contents into searchable text."""
    chunks: list[str] = []
    if not contents:
        return ""
    if isinstance(contents, dict):
        contents = contents.get("text") or contents.get("content") or [contents]
    if not isinstance(contents, list):
        contents = [contents]
    for item in contents:
        if isinstance(item, dict):
            if "text" in item and isinstance(item["text"], str):
                chunks.append(item["text"])
            else:
                for k, v in item.items():
                    if isinstance(v, str) and v.strip():
                        chunks.append(f"{k}: {v}")
                    elif isinstance(v, (list, dict)):
                        chunks.append(str(v))
        elif isinstance(item, str):
            chunks.append(item)
        else:
            chunks.append(str(item))
    return "\n".join(chunks)


def extract_address_candidates(text: str) -> list[str]:
    """Pull Korean address-like phrases from memory text."""
    if not text:
        return []
    candidates: list[str] = []

    for m in re.finditer(
        r"((?:서울|부산|대구|인천|광주|대전|울산|세종|제주)[^\n,]{0,4}"
        r"(?:특별시|광역시|특별자치시|특별자치도|시)?\s*"
        r"[가-힣0-9]+(?:시|군|구)\s*[가-힣0-9]+(?:동|읍|면|로|길)?)",
        text,
    ):
        candidates.append(re.sub(r"\s+", " ", m.group(1)).strip())

    for m in re.finditer(r"([가-힣]+구\s*[가-힣0-9]+동)", text):
        candidates.append(re.sub(r"\s+", " ", m.group(1)).strip())

    for m in re.finditer(
        r"(?:집|자택|거주|주소|home|address)\s*[:：]?\s*([가-힣A-Za-z0-9\s]+)",
        text,
        re.I,
    ):
        val = re.sub(r"\s+", " ", m.group(1)).strip(" .")
        if 2 <= len(val) <= 40:
            candidates.append(val)

    seen: set[str] = set()
    out: list[str] = []
    for c in candidates:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def _place_like_lines(text: str) -> list[str]:
    lines: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if any(k in line for k in ("시", "구", "동", "군")) and 2 <= len(line) <= 40:
            lines.append(line)
    return lines


def recall_home_location(query: str = DEFAULT_QUERY, max_results: int = 10) -> dict[str, Any]:
    """
    Look up home/residence address text from AgentCore memory.

    Returns:
      {
        "status": "ok" | "not_found" | "error",
        "location": str | None,
        "candidates": list[str],
        "error": str | None,
      }
    """
    try:
        import mcp_memory
    except Exception as e:
        logger.warning("mcp_memory import failed: %s", e)
        return {
            "status": "error",
            "location": None,
            "candidates": [],
            "error": f"mcp_memory import failed: {e}",
        }

    try:
        result = mcp_memory.recall_memory(
            action="retrieve",
            query=query,
            max_results=max_results,
        )
    except Exception as e:
        logger.warning("memory recall failed: %s", e)
        return {
            "status": "error",
            "location": None,
            "candidates": [],
            "error": f"memory recall failed: {e}",
        }

    text = memory_contents_to_text(result)
    if not text.strip():
        logger.info("memory recall returned no usable text")
        return {
            "status": "not_found",
            "location": None,
            "candidates": [],
            "error": None,
        }

    logger.info("memory text for location (truncated): %s", text[:300])
    candidates = extract_address_candidates(text)
    if not candidates:
        candidates = _place_like_lines(text)

    if not candidates:
        return {
            "status": "not_found",
            "location": None,
            "candidates": [],
            "error": None,
        }

    return {
        "status": "ok",
        "location": candidates[0],
        "candidates": candidates,
        "error": None,
    }


def format_recall_text(result: dict[str, Any]) -> str:
    """Plain-text tool output (CLI / agent summary)."""
    if result.get("status") == "ok" and result.get("location"):
        return str(result["location"])
    if result.get("error"):
        return f"{LOCATION_NOT_FOUND}\n{result['error']}"
    return LOCATION_NOT_FOUND


def format_recall_json(result: dict[str, Any]) -> str:
    return json.dumps(result, ensure_ascii=False, indent=2)
