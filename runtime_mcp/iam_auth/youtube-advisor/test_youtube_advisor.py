#!/usr/bin/env python3
"""youtube-advisor MCP smoke test.

Modes:
  (default)  AgentCore Runtime over streamable-http + SigV4 (config.json ARN)
  --local    Call in-process engine/tools (no AWS / no HTTP server)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from typing import Any

script_dir = os.path.dirname(os.path.abspath(__file__))
config_path = os.path.join(script_dir, "config.json")
sys.path.insert(0, script_dir)

EXPECTED_TOOLS = {
    "get_transcript",
    "show_translation_blocks",
    "render_transcript",
}


def load_config() -> dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _preview(text: str, limit: int = 400) -> str:
    text = text or ""
    return text if len(text) <= limit else text[:limit] + f"\n… ({len(text)} chars)"


def run_local(url: str) -> int:
    import youtube_advisor_engine as engine
    from youtube_advisor_skills import load_skill_catalog
    from youtube_advisor_ui import TRANSCRIPT_HTML, VIEW_URI

    catalog = load_skill_catalog()
    names = [e.name for e in catalog]
    print("skills:", names)
    if "my-youtube-advisor" not in names:
        print("FAIL: skill my-youtube-advisor missing")
        return 1
    if "ui://youtube-advisor/" not in VIEW_URI or "YouTube Advisor" not in TRANSCRIPT_HTML:
        print("FAIL: UI resource missing")
        return 1

    payload = engine.collect_transcript(url)
    print(json.dumps({k: payload.get(k) for k in (
        "ok", "video_id", "title", "channel", "mode", "route", "block_count",
        "pending_translation", "missing_langs", "markdown_filename", "error", "code",
    )}, ensure_ascii=False, indent=2))
    if payload.get("ok"):
        md = payload.get("markdown") or ""
        if not payload.get("pending_translation"):
            if "**EN" not in md or "**KO" not in md or "영어 + 한국어" not in md:
                print("FAIL: markdown missing English+Korean script")
                return 1
            print("markdown bilingual: yes", len(md), "chars")
        shown = engine.show_blocks(url, "0-2")
        print("show_blocks:", _preview(json.dumps(shown.get("blocks"), ensure_ascii=False)))
        return 0
    print("WARN: transcript fetch failed (cloud IP block is expected without proxy/Supadata)")
    print(_preview(payload.get("summary") or payload.get("error") or ""))
    return 0 if payload.get("code") in {"TRANSCRIPT_UNAVAILABLE", "INVALID_URL"} else 1


async def run_remote(url: str) -> int:
    import boto3
    import httpx2
    import mcp
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest
    from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

    cfg = load_config()
    mcp_url = (cfg.get("youtube_advisor_mcp_url") or cfg.get("mcp_url") or "").strip()
    region = cfg.get("region") or "us-west-2"
    if not mcp_url:
        print("youtube_advisor_mcp_url missing; run installer.py first")
        return 1

    class _Auth(httpx2.Auth):
        def auth_flow(self, request):
            credentials = boto3.Session().get_credentials().get_frozen_credentials()
            aws_req = AWSRequest(
                method=request.method,
                url=str(request.url),
                data=request.content,
                headers=dict(request.headers),
            )
            SigV4Auth(credentials, "bedrock-agentcore", region).add_auth(aws_req)
            prepared = aws_req.prepare()
            for key, value in prepared.headers.items():
                request.headers[key] = value
            yield request

    http = create_mcp_http_client(auth=_Auth(), timeout=None)
    async with http:
        async with streamable_http_client(mcp_url, http_client=http) as streams:
            async with mcp.ClientSession(streams[0], streams[1]) as client:
                await client.initialize()
                tools = await client.list_tools()
                names = {t.name for t in tools.tools}
                print("tools:", sorted(names))
                missing = EXPECTED_TOOLS - names
                if missing:
                    print("FAIL missing tools:", missing)
                    return 1
                resources = await client.list_resources()
                uris = [getattr(r, "uri", "") for r in (resources.resources or [])]
                skill_uris = [u for u in uris if str(u).startswith(("ui://", "skill://"))]
                print("resources:", skill_uris)
                if "skill://my-youtube-advisor/SKILL.md" not in skill_uris:
                    print("FAIL: skill://my-youtube-advisor/SKILL.md missing")
                    return 1
                result = await client.call_tool("get_transcript", {"url": url})
                text = ""
                for item in result.content or []:
                    if getattr(item, "text", None):
                        text += item.text
                print(_preview(text))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--url", default="https://www.youtube.com/watch?v=aircAruvnKk")
    args = parser.parse_args()
    if args.local:
        return run_local(args.url)
    return asyncio.run(run_remote(args.url))


if __name__ == "__main__":
    raise SystemExit(main())
