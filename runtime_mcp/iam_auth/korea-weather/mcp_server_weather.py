"""
Korea Weather MCP server (AgentCore Runtime) — MCP Apps + Skills.

- Skill guide: skills/my-korea-weather/SKILL.md
- Tools (former skill scripts): get_weather, recall_home_location
- Short-term aliases: get_short_term_forecast, get_metropolitan_weather
- MCP Apps UI: ui://korea-weather/weather.html (일별 그리드 + 시간별 차트)
"""
from __future__ import annotations

import json
import logging
import sys

import weather_core
import weather_dong
import weather_memory
from mcp.server.apps import Apps, ResourceCsp
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.context import Context
from weather_skills import skills
from weather_ui import LEGACY_VIEW_URIS, VIEW_URI, WEATHER_HTML

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("korea-weather")

INSTRUCTIONS = """\
한국 날씨(기상청 날씨누리 동네예보·단기예보 종합·에어코리아)를 조회합니다.
skill://my-korea-weather/SKILL.md 가이드를 따르고, Bash scripts/*.py 를 실행하지 마세요.

Workflow:
1. 지역명 없음 → recall_home_location → get_weather(location=…) 또는 현재위치
2. 동·구·시 → get_weather(location=…)
3. 권역 단기예보 종합/차트 → get_weather(region=…) 또는 get_short_term_forecast
MCP Apps가 시간별 기온 차트를 렌더하므로 같은 수치를 길게 반복하지 마세요.
"""

apps = Apps()


def _short_term_result(region: str | None) -> str:
    return weather_core._tool_result(region)


def _dong_result(location: str = "", stnid: int | None = None) -> str:
    payload = weather_dong.collect_dong_weather(location=location, stnid=stnid)
    if not payload.get("ok"):
        return json.dumps(
            {
                "ok": False,
                "error": payload.get("error"),
                "code": payload.get("code"),
                "summary": payload.get("error"),
            },
            ensure_ascii=False,
        )
    return json.dumps(payload, ensure_ascii=False)


def _looks_like_region_query(text: str) -> bool:
    """True when the string exactly matches short-term region aliases / stnId."""
    raw = (text or "").strip()
    if not raw:
        return False
    if raw in weather_core.REGIONS:
        return True
    needle = weather_core._norm(raw)
    for meta in weather_core.REGIONS.values():
        names = [weather_core._norm(meta["ko"]), *[weather_core._norm(a) for a in meta["aliases"]]]
        if needle in names:
            return True
    return False


@apps.tool(
    resource_uri=VIEW_URI,
    name="get_weather",
    title="한국 날씨 조회",
    description=(
        "기상청 날씨누리 동네예보·현재날씨·대기질 또는 단기예보 종합을 조회합니다. "
        "location(동/구/시, 예: 서초구 반포3동) 우선. "
        "region(전국/서울/부산/제주…) 또는 stnid(109/159/184…)로 권역 단기예보+시간별 차트. "
        "지역 미지정/현재위치면 memory→IP 폴백. MCP Apps 차트 UI 포함."
    ),
)
def get_weather(
    location: str = "",
    region: str = "",
    city: str = "",
    stnid: int | None = None,
    ctx: Context = None,  # type: ignore[assignment]
) -> str:
    """한국 날씨 조회 (동네예보 또는 단기예보 종합). MCP Apps 차트 포함."""
    loc = (location or "").strip()
    reg = (region or city or "").strip()
    logger.info("get_weather location=%r region=%r stnid=%r", loc, reg, stnid)

    # Explicit dong / place name wins
    if loc and not weather_dong._is_current_location_request(loc):
        # If caller passed a pure region alias as location, prefer short-term chart
        if not reg and _looks_like_region_query(loc) and "동" not in loc and "구" not in loc:
            return _short_term_result(loc)
        return _dong_result(location=loc)

    if stnid is not None:
        # stnid → dong representative city (skill behavior) with Apps payload
        return _dong_result(stnid=int(stnid))

    if reg:
        return _short_term_result(reg)

    # Empty / current-location aliases → dong auto-resolve
    return _dong_result(location=loc or "현재위치")


@apps.tool(
    resource_uri=VIEW_URI,
    name="get_short_term_forecast",
    title="단기예보 종합",
    description=(
        "기상청 예보 종합 단기예보와 권역 대표지점 시간별 예보(3시간)를 조회합니다. "
        "region 예: 전국, 서울, 부산, 제주, 강원, 또는 stnId(108/109/159/…)."
    ),
)
def get_short_term_forecast(
    region: str = "전국",
    city: str = "",
    ctx: Context = None,  # type: ignore[assignment]
) -> str:
    """단기예보 종합 조회 (차트 UI)."""
    query = region or city or "전국"
    logger.info("get_short_term_forecast region=%r", query)
    return _short_term_result(query)


@apps.tool(
    resource_uri=VIEW_URI,
    name="get_metropolitan_weather",
    title="수도권 단기예보",
    description=(
        "수도권(서울·인천·경기) 단기예보 종합과 시간별 예보를 조회합니다. "
        "호환용 도구이며 short-term.do?stnId=109 를 사용합니다."
    ),
)
def get_metropolitan_weather(
    city: str = "",
    ctx: Context = None,  # type: ignore[assignment]
) -> str:
    """수도권 단기예보 종합 (호환 별칭)."""
    query = city.strip() if city and city.strip() else "서울·인천·경기"
    logger.info("get_metropolitan_weather city=%r -> region=%r", city, query)
    return _short_term_result(query)


_UI_CSP = ResourceCsp(
    resource_domains=["https://www.weather.go.kr", "https://www.airkorea.or.kr"],
)
for _uri in (VIEW_URI, *LEGACY_VIEW_URIS):
    apps.add_html_resource(
        _uri,
        WEATHER_HTML,
        title="Korea Weather",
        description="기상청 동네예보·단기예보 종합·시간별 기온 차트 UI",
        csp=_UI_CSP,
    )

try:
    mcp = MCPServer(
        name="korea-weather",
        instructions=INSTRUCTIONS,
        extensions=[apps, skills],
    )
    logger.info("Korea Weather MCP Apps server initialized (skills + charts)")
except Exception as e:
    logger.error("Error initializing korea-weather MCP server: %s", e)
    raise


@mcp.tool()
def recall_home_location(
    query: str = "",
    max_results: int = 10,
    as_json: bool = True,
) -> str:
    """
    AgentCore memory에서 집/거주 주소를 조회합니다.
    지역명 없이 날씨를 물을 때 get_weather 전에 호출하세요.
    없으면 LOCATION_NOT_FOUND — get_weather(location='현재위치')로 IP 폴백.
    """
    q = (query or "").strip() or weather_memory.DEFAULT_QUERY
    logger.info("recall_home_location query=%r max_results=%s", q, max_results)
    result = weather_memory.recall_home_location(query=q, max_results=max_results)
    if as_json:
        return weather_memory.format_recall_json(result)
    return weather_memory.format_recall_text(result)


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        stateless_http=True,
    )
