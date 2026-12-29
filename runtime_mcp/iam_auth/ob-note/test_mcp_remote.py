#!/usr/bin/env python3
"""Read-only smoke test of the deployed ob-note MCP (streamable-http + SigV4)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import boto3
import httpx2
import mcp
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

EXPECTED_TOOLS = {
    f"vault_{n}"
    for n in "health tree list read search graph backlinks write append str_replace upload mkdir rename delete rebuild".split()
}


async def main() -> None:
    cfg = json.loads((Path(__file__).parent / "config.json").read_text())
    creds = boto3.Session().get_credentials().get_frozen_credentials()

    class SigV4(httpx2.Auth):
        def auth_flow(self, request):
            req = AWSRequest(method=request.method, url=str(request.url), data=request.content,
                             headers=dict(request.headers))
            SigV4Auth(creds, "bedrock-agentcore", cfg["region"]).add_auth(req)
            for k, v in req.prepare().headers.items():
                request.headers[k] = v
            yield request

    http = create_mcp_http_client(auth=SigV4(), timeout=None)
    async with http, streamable_http_client(cfg["mcp_url"], http_client=http) as streams:
        async with mcp.ClientSession(streams[0], streams[1]) as client:
            await client.initialize()
            names = {t.name for t in (await client.list_tools()).tools}
            assert EXPECTED_TOOLS <= names, EXPECTED_TOOLS - names
            print("tools:", len(names))

            async def call(tool, **args):
                result = await client.call_tool(tool, args)
                return json.loads(result.content[0].text)

            print("health:", await call("vault_health"))
            tree = await call("vault_tree")
            assert tree.get("ok"), tree
            print("tree folders:", tree.get("folders"))
            found = await call("vault_search", query="AWS", limit=1)
            assert found.get("ok"), found
            denied = await call("vault_tree", actor_id="someone-else@example.com")
            assert denied.get("ok") is False, denied
            print("OK")


if __name__ == "__main__":
    asyncio.run(main())
