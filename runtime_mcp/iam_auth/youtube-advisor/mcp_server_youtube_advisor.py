"""
YouTube Advisor MCP server (AgentCore Runtime) — MCP Apps + Skills.

- Skill guide: skills/my-youtube-advisor/SKILL.md
- Tools (former skill scripts): get_transcript, show_translation_blocks, render_transcript
- MCP Apps UI: ui://youtube-advisor/transcript.html (get_transcript 첫 결과에만 표시)
"""
from __future__ import annotations

import json
import logging
import sys

import youtube_advisor_engine as engine
from mcp.server.apps import Apps, ResourceCsp
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.context import Context
from youtube_advisor_skills import skills
from youtube_advisor_ui import TRANSCRIPT_HTML, VIEW_URI

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("youtube-advisor")

engine.load_runtime_secrets()

INSTRUCTIONS = """\
YouTube 영상의 자막을 가져와 스크립트·요약용 입력을 만듭니다.
skill://my-youtube-advisor/SKILL.md 가이드를 따르고, Bash scripts/*.py 를 실행하지 마세요.

Workflow (스크립트 파일 첨부 필수 — 생략 금지):
1. YouTube URL → get_transcript(url=…)
2. pending_translation 이면 show_translation_blocks 로 구간을 읽고 missing_langs 언어로 번역한 뒤
   render_transcript 로 영어·한국어 스크립트를 완성합니다.
3. 완성된 markdown(비어 있으면 안 됨)을 write_file 로 ARTIFACTS_DIR/<markdown_filename>에
   명시적으로 저장하고 upload_file_to_s3 한 뒤 View/Download URL을 답변의 `스크립트:` 링크에 넣습니다.
   .md View URL은 Markdown viewer로 열립니다. MCP Apps 뷰어만으로 첨부를 대체하지 마세요.
4. MCP Apps 뷰어는 get_transcript 첫 결과만 표시합니다. 이후 도구 호출로 뷰어를 다시 띄우지 마세요.
5. 채팅에 스크립트 전문을 붙이지 마세요. 요약만 하고 .md 저장·업로드를 생략하지 마세요.
자막이 없으면 내용을 지어내지 마세요.
"""

apps = Apps()


def _json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


@apps.tool(
    resource_uri=VIEW_URI,
    name="get_transcript",
    title="YouTube 자막 가져오기",
    description=(
        "YouTube URL 또는 11자 video id의 자막을 가져와 메타데이터·블록·스크립트를 반환합니다. "
        "한국어와 영어 스크립트를 항상 준비합니다. 한쪽이 없으면 pending_translation 과 markdown 재료를 반환합니다. "
        "둘 다 있으면 markdown 필드에 영어+한국어 스크립트가 들어 있습니다."
    ),
)
def get_transcript(
    url: str,
    lang: str = "ko,en",
    block_sec: int = 30,
    ctx: Context = None,  # type: ignore[assignment]
) -> str:
    """YouTube 자막 조회. MCP Apps 스크립트 뷰어는 이 첫 조회에만 붙습니다."""
    logger.info("get_transcript url=%r lang=%r block_sec=%s", url, lang, block_sec)
    return _json(engine.collect_transcript(url, lang=lang, block_sec=block_sec))


_UI_CSP = ResourceCsp(
    resource_domains=[
        "https://i.ytimg.com",
        "https://img.youtube.com",
        "https://www.youtube.com",
    ],
    frame_domains=["https://www.youtube.com", "https://www.youtube-nocookie.com"],
)
apps.add_html_resource(
    VIEW_URI,
    TRANSCRIPT_HTML,
    title="YouTube Advisor",
    description="YouTube 자막 스크립트 뷰어",
    csp=_UI_CSP,
)

try:
    mcp = MCPServer(
        name="youtube-advisor",
        instructions=INSTRUCTIONS,
        extensions=[apps, skills],
    )
    logger.info("YouTube Advisor MCP Apps server initialized (skills + transcript UI)")
except Exception as e:
    logger.error("Error initializing youtube-advisor MCP server: %s", e)
    raise


@mcp.tool()
def show_translation_blocks(
    url: str,
    range: str = "0-39",
    block_sec: int = 30,
) -> str:
    """빠진 영어 또는 한국어를 채울 원문 블록을 구간으로 반환합니다. range 예: 0-39."""
    logger.info("show_translation_blocks url=%r range=%r", url, range)
    return _json(engine.show_blocks(url, range_text=range, block_sec=block_sec))


@mcp.tool()
def render_transcript(
    url: str,
    translations: list[str],
    translations_en: list[str] | None = None,
    lang: str = "ko,en",
    block_sec: int = 30,
) -> str:
    """빠진 언어의 번역을 적용해 영어+한국어 Markdown 스크립트를 완성합니다. MCP Apps 뷰어는 붙이지 않습니다."""
    logger.info(
        "render_transcript url=%r translations=%s translations_en=%s block_sec=%s",
        url,
        len(translations or []),
        len(translations_en or []),
        block_sec,
    )
    return _json(
        engine.collect_transcript(
            url,
            lang=lang,
            block_sec=block_sec,
            translations=list(translations or []),
            translations_en=list(translations_en) if translations_en is not None else None,
        )
    )


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        stateless_http=True,
    )
