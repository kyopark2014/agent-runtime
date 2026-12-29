"""
Tavily Search MCP server (AgentCore Runtime, IAM SigV4).

Tools: tavily_web_search, tavily_answer_search, tavily_news_search.
API key: TAVILY_API_KEY env, else Secrets Manager 'tavilyapikey'.
"""
from __future__ import annotations

import logging
import sys
from typing import List, Literal, Optional

import tavily_engine as engine
from mcp.server.mcpserver import MCPServer

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("tavily-search")

INSTRUCTIONS = """\
Tavily 웹 검색 도구입니다.
- tavily_web_search: 일반 웹 검색
- tavily_answer_search: 검색 + 요약 답변
- tavily_news_search: 최근 뉴스 검색
검색 결과에 없는 내용은 지어내지 말고, 출처 URL을 함께 제시하세요.
"""

mcp = MCPServer(name="tavily_tools", instructions=INSTRUCTIONS)

_client = None
_client_loaded = False


def _get_client():
    """Lazy client so a missing key at start-up does not crash the runtime."""
    global _client, _client_loaded
    if _client is not None:
        return _client
    key = engine.load_api_key()
    if not key:
        return None
    from tavily import TavilyClient

    _client = TavilyClient(api_key=key)
    _client_loaded = True
    logger.info("Tavily client initialized")
    return _client


NO_KEY = "Error: Tavily API key is not configured (Secrets Manager 'tavilyapikey' or TAVILY_API_KEY)."


def _run(name: str, **kwargs) -> str:
    client = _get_client()
    if client is None:
        return NO_KEY
    inc = engine.parse_domains(kwargs.pop("include_domains", None))
    exc = engine.parse_domains(kwargs.pop("exclude_domains", None))
    try:
        response = client.search(include_domains=inc, exclude_domains=exc, **kwargs)
        if inc:
            response["included_domains"] = inc
        if exc:
            response["excluded_domains"] = exc
        return engine.format_results(response)
    except Exception as e:  # noqa: BLE001
        logger.error("%s error: %s", name, type(e).__name__)
        return f"{name} error: {e}"


@mcp.tool()
def tavily_web_search(
    query: str,
    max_results: int = 5,
    search_depth: Literal["basic", "advanced"] = "basic",
    include_domains: Optional[List[str]] = None,
    exclude_domains: Optional[List[str]] = None,
) -> str:
    """Tavily AI 검색으로 웹을 검색합니다. 리서치·사실 확인·상세 정보 수집에 적합합니다.

    Args:
        query: 검색어
        max_results: 반환할 최대 결과 수 (1-19, 기본 5)
        search_depth: 'basic' 또는 'advanced'
        include_domains: 포함할 도메인 목록 (선택)
        exclude_domains: 제외할 도메인 목록 (선택)
    """
    logger.info("tavily_web_search query_len=%d depth=%s", len(query), search_depth)
    return _run("tavily_web_search", query=query, max_results=_clamp(max_results),
                search_depth=search_depth, include_domains=include_domains,
                exclude_domains=exclude_domains)


@mcp.tool()
def tavily_answer_search(
    query: str,
    max_results: int = 5,
    search_depth: Literal["basic", "advanced"] = "advanced",
    include_domains: Optional[List[str]] = None,
    exclude_domains: Optional[List[str]] = None,
) -> str:
    """Tavily 검색 결과와 함께 질문에 대한 직접 답변을 생성합니다.

    Args:
        query: 검색어
        max_results: 반환할 최대 결과 수 (1-19, 기본 5)
        search_depth: 'basic' 또는 'advanced'
        include_domains: 포함할 도메인 목록 (선택)
        exclude_domains: 제외할 도메인 목록 (선택)
    """
    logger.info("tavily_answer_search query_len=%d depth=%s", len(query), search_depth)
    return _run("tavily_answer_search", query=query, max_results=_clamp(max_results),
                search_depth=search_depth, include_answer=True,
                include_domains=include_domains, exclude_domains=exclude_domains)


@mcp.tool()
def tavily_news_search(
    query: str,
    max_results: int = 5,
    days: Optional[int] = 3,
    include_domains: Optional[List[str]] = None,
    exclude_domains: Optional[List[str]] = None,
) -> str:
    """Tavily 뉴스 검색으로 최근 기사를 검색합니다.

    Args:
        query: 검색어
        max_results: 반환할 최대 결과 수 (1-19, 기본 5)
        days: 최근 N일 (기본 3)
        include_domains: 포함할 도메인 목록 (선택)
        exclude_domains: 제외할 도메인 목록 (선택)
    """
    logger.info("tavily_news_search query_len=%d days=%s", len(query), days)
    return _run("tavily_news_search", query=query, max_results=_clamp(max_results),
                topic="news", days=days,
                include_domains=include_domains, exclude_domains=exclude_domains)


def _clamp(n: int) -> int:
    try:
        return max(1, min(int(n), 19))
    except (TypeError, ValueError):
        return 5


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="0.0.0.0", stateless_http=True)
