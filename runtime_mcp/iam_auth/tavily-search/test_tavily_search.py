#!/usr/bin/env python3
"""tavily-search MCP smoke test (AgentCore Runtime over streamable-http + SigV4)."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

script_dir = os.path.dirname(os.path.abspath(__file__))
config_path = os.path.join(script_dir, "config.json")

EXPECTED_TOOLS = {"tavily_web_search", "tavily_answer_search", "tavily_news_search"}


async def run_remote(query: str) -> int:
    import boto3
    import httpx2
    import mcp
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest
    from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    mcp_url = (cfg.get("tavily_search_mcp_url") or cfg.get("mcp_url") or "").strip()
    region = cfg.get("region") or "us-west-2"
    if not mcp_url:
        print("tavily_search_mcp_url missing; run installer.py first")
        return 1

    class _Auth(httpx2.Auth):
        def auth_flow(self, request):
            credentials = boto3.Session().get_credentials().get_frozen_credentials()
            aws_req = AWSRequest(method=request.method, url=str(request.url),
                                 data=request.content, headers=dict(request.headers))
            SigV4Auth(credentials, "bedrock-agentcore", region).add_auth(aws_req)
            for key, value in aws_req.prepare().headers.items():
                request.headers[key] = value
            yield request

    http = create_mcp_http_client(auth=_Auth(), timeout=None)
    async with http:
        async with streamable_http_client(mcp_url, http_client=http) as streams:
            async with mcp.ClientSession(streams[0], streams[1]) as client:
                await client.initialize()
                names = {t.name for t in (await client.list_tools()).tools}
                print("tools:", sorted(names))
                if EXPECTED_TOOLS - names:
                    print("FAIL missing tools:", EXPECTED_TOOLS - names)
                    return 1
                for tool, args in (
                    ("tavily_web_search", {"query": query, "max_results": 2}),
                    ("tavily_news_search", {"query": query, "max_results": 2, "days": 7}),
                ):
                    result = await client.call_tool(tool, args)
                    text = "".join(getattr(i, "text", "") or "" for i in (result.content or []))
                    print(f"\n--- {tool} ({len(text)} chars)\n{text[:400]}")
                    if not text or text.startswith("Error:") or "error:" in text[:80]:
                        print(f"FAIL: {tool} returned an error")
                        return 1
    print("\nOK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", default="Amazon Bedrock AgentCore")
    args = parser.parse_args()
    return asyncio.run(run_remote(args.query))


if __name__ == "__main__":
    raise SystemExit(main())
