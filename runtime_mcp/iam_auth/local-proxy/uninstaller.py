#!/usr/bin/env python3
"""Remove the local-proxy MCP: runtime → ECR → IAM role. The Mac side is local-proxy/uninstall.sh."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

import installer as inst


def _ignore_missing(fn, **kwargs):
    try:
        fn(**kwargs)
    except ClientError as e:
        if e.response["Error"]["Code"] not in (
            "ResourceNotFoundException", "RepositoryNotFoundException", "NoSuchEntity", "NotFoundException",
        ):
            raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--cursor-config", type=Path, default=inst.WORKSPACE / ".cursor" / "mcp.json")
    args = parser.parse_args()
    if not args.yes and input("Delete the local-proxy MCP runtime? [y/N] ").strip().lower() != "y":
        return 1

    config = {**inst.DEFAULTS, **inst.load_config()}
    region = config["region"]
    control = boto3.client("bedrock-agentcore-control", region_name=region)
    runtime = inst.find_runtime(control)
    if runtime:
        control.delete_agent_runtime(agentRuntimeId=runtime["agentRuntimeId"])
        for _ in range(120):
            if not inst.find_runtime(control):
                break
            time.sleep(5)

    _ignore_missing(boto3.client("ecr", region_name=region).delete_repository,
                    repositoryName=inst.ECR_REPOSITORY, force=True)
    iam = boto3.client("iam")
    _ignore_missing(iam.delete_role_policy, RoleName=inst.role_name(region), PolicyName="local-proxy-mcp")
    _ignore_missing(iam.delete_role, RoleName=inst.role_name(region))

    cursor = inst.load_config(args.cursor_config)
    if cursor.get("mcpServers", {}).pop("local-proxy", None) is not None:
        inst.save_config(cursor, args.cursor_config)

    inst.save_config({k: config[k] for k in (*inst.DEFAULTS, "allowed_principals") if k in config})
    print("✓ Uninstalled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
