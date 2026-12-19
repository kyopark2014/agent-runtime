"""Streamable-HTTP MCP server for last30days research.

Exposes research / doctor / diagnose / preflight tools and Skills over MCP
(``skills/last30days/SKILL.md``). The Python engine under ``engine/`` replaces
local Bash ``scripts/last30days.py`` invocations for AgentCore hosts.
"""

from __future__ import annotations

import json
import logging
import sys

import last30days_engine as engine
from last30days_skills import skills
from mcp.server.mcpserver import Context, MCPServer

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("last30days-mcp")

engine.load_runtime_secrets()

INSTRUCTIONS = """\
You research what people actually say about a topic in the last ~30 days.
Use the last30days MCP tools — never invent a local scripts/last30days.py path
or Bash one-liner to run the engine.
Hosts load SCRAPECREATORS_API_KEY and forward it as env on the MCP request.
The server also loads Monid from Secrets Manager when process env is empty.

Workflow:
1. Load skill instructions for last30days when the user wants multi-source
   community research (Reddit/X/YouTube/HN/Polymarket/GitHub/web).
2. Optionally call diagnose or doctor before a deep run if sources look broken.
3. Call research(topic=...) for the main probe. Prefer emit='compact'.
4. When the host has tavily_web_search or websearch, search the general web
   for official announcements and primary sources before synthesis.
5. Synthesize the compact engine output into the report shape from the skill
   (badge line, What I learned:, key patterns, footer pass-through, invitation).
6. Do not claim a source was quiet on auth/timeout/error outcomes — qualify them.
"""

try:
    mcp = MCPServer(
        name="last30days",
        instructions=INSTRUCTIONS,
        extensions=[skills],
    )
    logger.info("MCP server initialized successfully (skills extension)")
except Exception as e:
    logger.info("Error: %s", e)
    raise


def _ok_text(text: str) -> str:
    return text if text is not None else ""


def _err(exc: Exception) -> str:
    logger.error("%s", exc)
    return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)


def _host_engine_env(ctx: Context | None) -> dict[str, str]:
    headers = None
    if ctx is not None:
        try:
            headers = ctx.headers
        except Exception:
            headers = None
    return engine.host_scrapecreators_env(headers)


@mcp.tool()
def research(
    topic: str,
    emit: str = "compact",
    save: bool = False,
    plan_json: str = "",
    ctx: Context | None = None,
) -> str:
    """
    Research what people are saying about a topic in the last ~30 days.

    Aggregates Reddit, X, YouTube, Hacker News, Polymarket, GitHub, and the web
    (availability depends on configured keys). Returns the engine's compact
    (or html/json) output for the model to synthesize — do not treat this as the
    final user-facing prose by itself; follow the last30days skill contract.

    topic: Subject to research (person, company, product, event, or theme).
    emit: Output shape — 'compact' (default), 'html', or 'json'.
    save: Persist a markdown brief under LAST30DAYS_MEMORY_DIR (container /tmp).
    plan_json: Optional Step 0.75 planner JSON. When non-empty, passed to the
               engine via --plan - (named-entity local research).
    """
    try:
        topic = (topic or "").strip()
        if not topic:
            raise ValueError("topic is required")
        logger.info("research topic=%r emit=%s save=%s", topic, emit, save)
        return _ok_text(
            engine.run_research(
                topic,
                emit=emit or "compact",
                save=bool(save),
                plan_json=plan_json or None,
                extra_env=_host_engine_env(ctx),
            )
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
def doctor(
    cached: bool = False,
    as_json: bool = True,
    ctx: Context | None = None,
) -> str:
    """
    Diagnose last30days source health (configured backends, failures, repairs).

    Use when the user asks for a health check / doctor run, or before research
    if prior runs showed auth/rate-limit issues. Prefer as_json=True for
    structured repair guidance.

    cached: If True, read the last-run cache postmortem instead of live probes.
    as_json: Return JSON (default True).
    """
    try:
        logger.info("doctor cached=%s as_json=%s", cached, as_json)
        return _ok_text(
            engine.run_doctor(
                cached=bool(cached),
                as_json=bool(as_json),
                extra_env=_host_engine_env(ctx),
            )
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
def diagnose(as_json: bool = True, ctx: Context | None = None) -> str:
    """
    Print provider and source availability (--diagnose).

    Lighter than doctor: lists which sources are available without a full
    health-check narrative. Use for quick source announcements before research.

    as_json: Prefer JSON emit (default True).
    """
    try:
        logger.info("diagnose as_json=%s", as_json)
        return _ok_text(
            engine.run_diagnose(
                as_json=bool(as_json),
                extra_env=_host_engine_env(ctx),
            )
        )
    except Exception as e:
        return _err(e)


@mcp.tool()
def preflight(format: str = "text", ctx: Context | None = None) -> str:
    """
    Safely summarize what last30days would read, write, execute, and contact
    without running research, saving files, or reading browser cookies.

    format: 'text' (default) or 'json'.
    """
    try:
        logger.info("preflight format=%s", format)
        return _ok_text(
            engine.run_preflight(
                fmt=format or "text",
                extra_env=_host_engine_env(ctx),
            )
        )
    except Exception as e:
        return _err(e)


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        stateless_http=True,
    )
