#!/usr/bin/env python3
"""
korea-weather MCP smoke test.

Modes:
  (default)  AgentCore Runtime over streamable-http + SigV4 (config.json ARN)
  --local    Call in-process tool functions (no AWS / no HTTP server)
  --http     Connect to a local MCP server at http://127.0.0.1:8000/mcp

Examples:
  python test_weather.py
  python test_weather.py --local
  python test_weather.py --http
  python test_weather.py --location "부산 해운대" --region 제주
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("test-weather")

script_dir = os.path.dirname(os.path.abspath(__file__))
config_path = os.path.join(script_dir, "config.json")

EXPECTED_TOOLS = {
    "get_weather",
    "get_short_term_forecast",
    "get_metropolitan_weather",
    "recall_home_location",
}


def load_config() -> dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _preview(text: str, limit: int = 500) -> str:
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n… ({len(text)} chars)"


def _tool_text(result: Any) -> str:
    if hasattr(result, "content") and result.content:
        parts: list[str] = []
        for content in result.content:
            if hasattr(content, "text") and content.text is not None:
                parts.append(content.text)
        if parts:
            return "\n".join(parts)
    return str(result)


def _summarize_payload(text: str) -> str:
    try:
        data = json.loads(text)
    except Exception:
        return _preview(text, 300)

    if not isinstance(data, dict):
        return _preview(text, 300)

    bits = [
        f"ok={data.get('ok', True)}",
        f"kind={data.get('kind')}",
    ]
    region = data.get("region") or {}
    if isinstance(region, dict) and region.get("name"):
        bits.append(f"region={region.get('name')}")
    loc = data.get("location") or {}
    if isinstance(loc, dict) and loc.get("name"):
        bits.append(f"location={loc.get('name')}")
    if data.get("error"):
        bits.append(f"error={data.get('error')}")
    bits.append(f"hourly={len(data.get('hourly') or [])}")
    bits.append(f"daily={len(data.get('daily') or [])}")
    if data.get("summary_lines") is not None:
        bits.append(f"summary_lines={len(data.get('summary_lines') or [])}")
    summary = data.get("summary")
    if isinstance(summary, str) and summary.strip():
        first = summary.strip().splitlines()[0]
        bits.append(f"summary[0]={first[:80]}")
    return " · ".join(str(b) for b in bits if b and not str(b).endswith("=None"))


# ---------------------------------------------------------------------------
# Local (in-process) tests
# ---------------------------------------------------------------------------


def run_local(location: str, region: str) -> int:
    """Exercise tool functions without MCP transport."""
    os.chdir(script_dir)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)

    print("\n" + "=" * 60)
    print("korea-weather — LOCAL (in-process tools)")
    print("=" * 60)

    import mcp_server_weather as srv

    failures = 0

    print("\n=== get_weather(location=…) ===")
    try:
        out = srv.get_weather(location=location)
        print(_summarize_payload(out))
        data = json.loads(out)
        if not data.get("ok", True) and data.get("error"):
            print(f"  note: {data.get('error')}")
            if data.get("code") not in {"LOCATION_NEEDED", "LOCATION_NOT_FOUND"}:
                failures += 1
        elif not (data.get("hourly") or data.get("daily") or data.get("summary")):
            print("  FAIL: empty weather payload")
            failures += 1
        else:
            print("  PASS")
    except Exception as e:
        print(f"  FAIL: {e}")
        failures += 1

    print("\n=== get_short_term_forecast(region=…) ===")
    try:
        out = srv.get_short_term_forecast(region=region)
        print(_summarize_payload(out))
        data = json.loads(out)
        if data.get("region") and (data.get("hourly") or data.get("summary_lines") or data.get("summary")):
            print("  PASS")
        else:
            print("  FAIL: unexpected short-term payload")
            failures += 1
    except Exception as e:
        print(f"  FAIL: {e}")
        failures += 1

    print("\n=== get_metropolitan_weather ===")
    try:
        out = srv.get_metropolitan_weather()
        print(_summarize_payload(out))
        data = json.loads(out)
        if (data.get("region") or {}).get("stn_id") in {"109", 109}:
            print("  PASS")
        elif data.get("hourly") or data.get("summary"):
            print("  PASS (payload ok, stn_id check soft)")
        else:
            print("  FAIL")
            failures += 1
    except Exception as e:
        print(f"  FAIL: {e}")
        failures += 1

    print("\n=== recall_home_location ===")
    try:
        out = srv.recall_home_location(as_json=True)
        print(_preview(out, 400))
        data = json.loads(out)
        if data.get("status") in {"ok", "not_found", "error"}:
            print("  PASS (status received)")
        else:
            print("  FAIL: unexpected status")
            failures += 1
    except Exception as e:
        print(f"  FAIL: {e}")
        failures += 1

    print("\n=== Apps UI resource constants ===")
    try:
        from weather_ui import VIEW_URI, WEATHER_HTML

        assert VIEW_URI.startswith("ui://")
        assert "hourly" in WEATHER_HTML or "Korea Weather" in WEATHER_HTML
        print(f"  VIEW_URI={VIEW_URI} html={len(WEATHER_HTML)} chars — PASS")
    except Exception as e:
        print(f"  FAIL: {e}")
        failures += 1

    print("\n=== Skill catalog ===")
    try:
        from weather_skills import skills

        entries = getattr(skills, "_entries", [])
        names = [e.name for e in entries]
        print(f"  skills={names}")
        if "my-korea-weather" in names:
            print("  PASS")
        else:
            print("  FAIL: my-korea-weather skill not loaded")
            failures += 1
    except Exception as e:
        print(f"  FAIL: {e}")
        failures += 1

    print("\n" + "=" * 60)
    if failures:
        print(f"LOCAL TEST FAILED ({failures} failure(s))")
        return 1
    print("LOCAL TEST PASSED")
    return 0


# ---------------------------------------------------------------------------
# MCP client (remote AgentCore or local HTTP)
# ---------------------------------------------------------------------------


def get_sigv4_headers(
    method: str, url: str, body: bytes | None = None, region: str | None = None
) -> dict:
    import boto3
    from botocore.auth import SigV4Auth as BotocoreSigV4Auth
    from botocore.awsrequest import AWSRequest

    config = load_config()
    if region is None:
        region = config["region"]

    boto_session = boto3.Session()
    credentials = boto_session.get_credentials().get_frozen_credentials()

    parsed_url = urlparse(url)
    host = parsed_url.netloc
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    headers = {
        "host": host,
        "x-amz-date": timestamp,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if body:
        headers["Content-Length"] = str(len(body))

    request = AWSRequest(method=method, url=url, headers=headers, data=body)
    auth = BotocoreSigV4Auth(credentials, "bedrock-agentcore", region)
    auth.add_auth(request)

    signed = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "X-Amz-Date": timestamp,
        "Authorization": request.headers["Authorization"],
    }
    if credentials.token:
        signed["X-Amz-Security-Token"] = credentials.token
    return signed


def make_sign_request(region: str):
    import boto3
    import httpx
    from botocore.auth import SigV4Auth as BotocoreSigV4Auth
    from botocore.awsrequest import AWSRequest

    async def sign_request(request: httpx.Request) -> None:
        boto_session = boto3.Session()
        credentials = boto_session.get_credentials().get_frozen_credentials()
        parsed_url = urlparse(str(request.url))
        host = parsed_url.netloc
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

        body = None
        if request.content:
            if isinstance(request.content, bytes):
                body = request.content
            else:
                try:
                    body = await request.aread()
                    if hasattr(request, "_content"):
                        request._content = body
                except Exception:
                    pass

        aws_headers = {
            "host": host,
            "x-amz-date": timestamp,
            "Content-Type": request.headers.get("Content-Type", "application/json"),
            "Accept": request.headers.get(
                "Accept", "application/json, text/event-stream"
            ),
        }
        if body:
            aws_headers["Content-Length"] = str(len(body))

        aws_request = AWSRequest(
            method=request.method,
            url=str(request.url),
            headers=aws_headers,
            data=body,
        )
        auth = BotocoreSigV4Auth(credentials, "bedrock-agentcore", region)
        auth.add_auth(aws_request)

        request.headers["X-Amz-Date"] = timestamp
        request.headers["Authorization"] = aws_request.headers["Authorization"]
        if credentials.token:
            request.headers["X-Amz-Security-Token"] = credentials.token

    return sign_request


async def _call_and_report(session, name: str, arguments: dict, timeout: float = 90) -> bool:
    print(f"\n=== {name}({arguments}) ===")
    try:
        result = await asyncio.wait_for(
            session.call_tool(name, arguments), timeout=timeout
        )
        text = _tool_text(result)
        print(_summarize_payload(text))
        print(_preview(text, 400))
        print("  PASS (call succeeded)")
        return True
    except asyncio.TimeoutError:
        print(f"  FAIL: timeout ({timeout}s)")
        return False
    except Exception as e:
        print(f"  FAIL: {e}")
        return False


async def run_mcp_session(
    mcp_url: str,
    *,
    sign: bool,
    region: str,
    location: str,
    region_query: str,
) -> int:
    import httpx
    import requests
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    print("\n" + "=" * 60)
    print("korea-weather — MCP client test")
    print("=" * 60)
    print(f"URL: {mcp_url}")

    if sign:
        init_body = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": "1",
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "test-weather", "version": "1.0.0"},
                },
            }
        ).encode("utf-8")
        headers = get_sigv4_headers("POST", mcp_url, init_body, region)
        try:
            resp = requests.post(mcp_url, headers=headers, data=init_body, timeout=30)
            if resp.status_code != 200:
                print(f"Probe failed: HTTP {resp.status_code}")
                print(resp.text[:500])
                return 1
            print("Probe OK (initialize HTTP 200)")
        except Exception as e:
            print(f"Probe connection failed: {e}")
            return 1

        http_client = httpx.AsyncClient(
            timeout=120.0,
            event_hooks={"request": [make_sign_request(region)]},
        )
    else:
        http_client = httpx.AsyncClient(timeout=120.0)

    failures = 0
    try:
        async with streamable_http_client(
            mcp_url, http_client=http_client, terminate_on_close=False
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await asyncio.wait_for(session.initialize(), timeout=60)
                print("session.initialize() OK")

                tool_result = await asyncio.wait_for(session.list_tools(), timeout=60)
                names = {t.name for t in tool_result.tools}
                print(f"\nAvailable tools ({len(names)}):")
                for tool in tool_result.tools:
                    desc = (tool.description or "").replace("\n", " ")
                    print(f"  - {tool.name}: {desc[:100]}…")

                missing = EXPECTED_TOOLS - names
                if missing:
                    print(f"  FAIL: missing tools {sorted(missing)}")
                    failures += 1
                else:
                    print("  PASS: expected tools present")

                # Optional: UI / skill resources
                try:
                    resources = await asyncio.wait_for(
                        session.list_resources(), timeout=30
                    )
                    uris = [str(r.uri) for r in (resources.resources or [])]
                    print(f"\nResources ({len(uris)}):")
                    for uri in uris[:20]:
                        print(f"  - {uri}")
                    if any(u.startswith("ui://korea-weather/") for u in uris):
                        print("  PASS: Apps UI resource listed")
                    else:
                        print("  WARN: ui://korea-weather/… not in list_resources")
                    if any("skill://my-korea-weather/" in u for u in uris):
                        print("  PASS: skill resource listed")
                except Exception as e:
                    print(f"\nlist_resources skipped/failed: {e}")

                ok = await _call_and_report(
                    session,
                    "get_weather",
                    {"location": location},
                )
                if not ok:
                    failures += 1

                ok = await _call_and_report(
                    session,
                    "get_short_term_forecast",
                    {"region": region_query},
                )
                if not ok:
                    failures += 1

                ok = await _call_and_report(
                    session,
                    "get_metropolitan_weather",
                    {},
                )
                if not ok:
                    failures += 1

                ok = await _call_and_report(
                    session,
                    "recall_home_location",
                    {"as_json": True},
                    timeout=60,
                )
                if not ok:
                    failures += 1

    except Exception as e:
        print(f"MCP session failed: {e}")
        import traceback

        traceback.print_exc()
        return 1
    finally:
        await http_client.aclose()

    print("\n" + "=" * 60)
    if failures:
        print(f"MCP TEST FAILED ({failures} failure(s))")
        return 1
    print("MCP TEST PASSED")
    return 0


async def run_remote(location: str, region_query: str) -> int:
    config = load_config()
    agent_arn = config.get("agent_runtime_arn")
    region = config.get("region")
    if not agent_arn or not region:
        print("Error: agent_runtime_arn / region missing in config.json")
        print("Deploy with installer.py first, or use --local / --http")
        return 1

    encoded_arn = agent_arn.replace(":", "%3A").replace("/", "%2F")
    mcp_url = (
        f"https://bedrock-agentcore.{region}.amazonaws.com/"
        f"runtimes/{encoded_arn}/invocations?qualifier=DEFAULT"
    )
    print(f"Runtime: {config.get('agent_runtime_name')}")
    print(f"ARN: {agent_arn}")
    return await run_mcp_session(
        mcp_url,
        sign=True,
        region=region,
        location=location,
        region_query=region_query,
    )


async def run_http(location: str, region_query: str, url: str) -> int:
    return await run_mcp_session(
        url,
        sign=False,
        region="",
        location=location,
        region_query=region_query,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Test korea-weather MCP")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--local",
        action="store_true",
        help="In-process tool smoke test (no AWS / no HTTP)",
    )
    mode.add_argument(
        "--http",
        action="store_true",
        help="Connect to local MCP at --url (default http://127.0.0.1:8000/mcp)",
    )
    mode.add_argument(
        "--remote",
        action="store_true",
        help="AgentCore Runtime via SigV4 (default if neither --local nor --http)",
    )
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8000/mcp",
        help="Local MCP URL for --http",
    )
    parser.add_argument(
        "--location",
        default="서울 서초구",
        help="Dong-level location for get_weather",
    )
    parser.add_argument(
        "--region",
        default="제주",
        help="Short-term forecast region",
    )
    args = parser.parse_args()

    if args.local:
        return run_local(args.location, args.region)
    if args.http:
        return asyncio.run(run_http(args.location, args.region, args.url))
    # default: remote
    return asyncio.run(run_remote(args.location, args.region))


if __name__ == "__main__":
    raise SystemExit(main())
