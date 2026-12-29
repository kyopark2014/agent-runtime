"""Tavily search helpers: API-key loading and result formatting (no MCP deps)."""
from __future__ import annotations

import json
import logging
import os
from typing import Any, List, Optional

logger = logging.getLogger("tavily-search")

SECRET_NAME = "tavilyapikey"


def load_api_key() -> str:
    """TAVILY_API_KEY env first, else Secrets Manager 'tavilyapikey'. Never logs the key."""
    key = (os.environ.get("TAVILY_API_KEY") or "").strip()
    if key:
        return key
    try:
        import boto3

        region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "us-west-2"
        resp = boto3.client("secretsmanager", region_name=region).get_secret_value(SecretId=SECRET_NAME)
        secret = resp.get("SecretString") or ""
        try:
            data = json.loads(secret)
            key = (data.get("tavily_api_key") or "").strip() if isinstance(data, dict) else secret.strip()
        except json.JSONDecodeError:
            key = secret.strip()
        if key:
            logger.info("tavily key loaded from Secrets Manager: %s", SECRET_NAME)
    except Exception as e:  # noqa: BLE001
        logger.warning("could not load Tavily key from Secrets Manager: %s", type(e).__name__)
    return key


def parse_domains(value: Any) -> List[str]:
    """Accept list, JSON-list string, comma-separated string or single domain."""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(d).strip() for d in value if str(d).strip()]
    if isinstance(value, str):
        v = value.strip()
        if not v:
            return []
        try:
            parsed = json.loads(v)
            if isinstance(parsed, list):
                return [str(d).strip() for d in parsed if str(d).strip()]
            return [str(parsed).strip()]
        except json.JSONDecodeError:
            if "," in v:
                return [d.strip() for d in v.split(",") if d.strip()]
            return [v]
    return []


def format_results(response: dict) -> str:
    out: List[str] = []
    if response.get("included_domains") or response.get("excluded_domains"):
        out.append("Search Filters:")
        if response.get("included_domains"):
            out.append(f"Including domains: {', '.join(response['included_domains'])}")
        if response.get("excluded_domains"):
            out.append(f"Excluding domains: {', '.join(response['excluded_domains'])}")
        out.append("")
    results = response.get("results") or []
    if response.get("answer"):
        out.append(f"Answer: {response['answer']}")
        out.append("\nSources:")
        for r in results:
            out.append(f"- {r.get('title', '')}: {r.get('url', '')}")
        out.append("")
    out.append("Detailed Results:")
    for r in results:
        out.append(f"\nTitle: {r.get('title', '')}")
        out.append(f"URL: {r.get('url', '')}")
        out.append(f"Content: {r.get('content', '')}")
        if r.get("published_date"):
            out.append(f"Published: {r['published_date']}")
    return "\n".join(out)
