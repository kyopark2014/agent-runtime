#!/usr/bin/env python3
"""Deploy the ob-note MCP as an IAM (SigV4) AgentCore Runtime.

  KMS signing key → dedicated IAM role → trust entry in ob-note/config.json
  → Docker/ECR → AgentCore Runtime → caller-restricted resource policy

Usage:
  python installer.py [--ob-note-root PATH] [--register-cursor [mcp.json]]
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
WORKSPACE = ROOT.parents[3]

RUNTIME_NAME = "ob_note"
ECR_REPOSITORY = "agent-runtime_ob-note"
KMS_ALIAS = "alias/agent-runtime-ob-note-mcp"
DESCRIPTION = "ob-note vault MCP (IAM SigV4, single vault owner)"
DEFAULTS = {
    "region": "us-west-2",
    "projectName": "agent-runtime",
    "vault_api_url": "https://vault.my-agentic-ai.click",
    "vault_user_id": "kyopark2014@gmail.com",
}
INVOKE_ACTIONS = [
    f"bedrock-agentcore:{a}"
    for a in (
        "InvokeAgentRuntime",
        "InvokeAgentRuntimeForUser",
        "InvokeAgentRuntimeCommand",
        "InvokeAgentRuntimeCommandShell",
        "InvokeAgentRuntimeWithWebSocketStream",
        "InvokeAgentRuntimeWithWebSocketStreamForUser",
        "StopRuntimeSession",
        "GetAgentCard",
    )
]


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def save_config(config: dict[str, Any], path: Path = CONFIG_PATH) -> None:
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def role_name(region: str) -> str:
    return f"role-ob-note-iam-mcp-{region}"


def caller_principal(arn: str) -> str:
    """Map an assumed-role session ARN to its role ARN."""
    m = re.match(r"arn:aws:sts::(\d{12}):assumed-role/([^/]+)/", arn)
    if m:
        return boto3.client("iam").get_role(RoleName=m.group(2))["Role"]["Arn"]
    if re.match(r"arn:aws:iam::\d{12}:user/", arn):
        return arn
    raise RuntimeError(f"Set allowed_principals in config.json (cannot derive from {arn})")


# ------------------------------------------------------------------ KMS + IAM
def key_policy(account: str, role_arn: str) -> dict[str, Any]:
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "AccountAdministration",
                "Effect": "Allow",
                "Principal": {"AWS": f"arn:aws:iam::{account}:root"},
                "Action": "kms:*",
                "Resource": "*",
            },
            {
                "Sid": "OnlyRuntimeRoleSigns",
                "Effect": "Deny",
                "Principal": {"AWS": "*"},
                "Action": "kms:Sign",
                "Resource": "*",
                "Condition": {"ArnNotEquals": {"aws:PrincipalArn": role_arn}},
            },
        ],
    }


def ensure_kms_key(config: dict[str, Any], role_arn: str) -> str:
    kms = boto3.client("kms", region_name=config["region"])
    policy = json.dumps(key_policy(config["accountId"], role_arn))
    try:
        key_arn = kms.describe_key(KeyId=KMS_ALIAS)["KeyMetadata"]["Arn"]
        kms.put_key_policy(KeyId=key_arn, PolicyName="default", Policy=policy)
        print(f"✓ Reusing KMS key {key_arn}")
        return key_arn
    except ClientError as e:
        if e.response["Error"]["Code"] != "NotFoundException":
            raise
    key_arn = kms.create_key(
        KeySpec="ECC_NIST_P256",
        KeyUsage="SIGN_VERIFY",
        Description="Signs ob-note IAM MCP → ob-note API tokens",
        Policy=policy,
    )["KeyMetadata"]["Arn"]
    kms.create_alias(AliasName=KMS_ALIAS, TargetKeyId=key_arn)
    print(f"✓ Created KMS key {key_arn}")
    return key_arn


def ensure_role(config: dict[str, Any]) -> str:
    iam = boto3.client("iam")
    region, account = config["region"], config["accountId"]
    name = role_name(region)
    # Dedicated role, assumable only by this runtime.
    trust = json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "bedrock-agentcore.amazonaws.com"},
            "Action": "sts:AssumeRole",
            "Condition": {
                "StringEquals": {"aws:SourceAccount": account},
                "ArnLike": {"aws:SourceArn": f"arn:aws:bedrock-agentcore:{region}:{account}:runtime/{RUNTIME_NAME}-*"},
            },
        }],
    })
    try:
        iam.update_assume_role_policy(RoleName=name, PolicyDocument=trust)
        return iam.get_role(RoleName=name)["Role"]["Arn"]
    except iam.exceptions.NoSuchEntityException:
        arn = iam.create_role(RoleName=name, AssumeRolePolicyDocument=trust, Description=DESCRIPTION)["Role"]["Arn"]
        print(f"✓ Created role {arn}")
        return arn


def put_role_policy(config: dict[str, Any], key_arn: str) -> None:
    region, account = config["region"], config["accountId"]
    logs = f"arn:aws:logs:{region}:{account}:log-group:/aws/bedrock-agentcore/*"
    statements = [
        {"Effect": "Allow", "Action": "kms:Sign", "Resource": key_arn},
        {"Effect": "Allow", "Action": "ecr:GetAuthorizationToken", "Resource": "*"},
        {
            "Effect": "Allow",
            "Action": ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"],
            "Resource": f"arn:aws:ecr:{region}:{account}:repository/{ECR_REPOSITORY}",
        },
        {
            "Effect": "Allow",
            "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"],
            "Resource": [logs, f"{logs}:log-stream:*"],
        },
        {"Effect": "Allow", "Action": "logs:DescribeLogGroups", "Resource": f"arn:aws:logs:{region}:{account}:log-group:*"},
        {
            "Effect": "Allow",
            "Action": ["cloudwatch:PutMetricData", "xray:PutTraceSegments", "xray:PutTelemetryRecords",
                       "xray:GetSamplingRules", "xray:GetSamplingTargets"],
            "Resource": "*",
        },
    ]
    boto3.client("iam").put_role_policy(
        RoleName=role_name(region),
        PolicyName="ob-note-iam-mcp",
        PolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": statements}),
    )


def sync_ob_note_trust(config: dict[str, Any], ob_note_root: Path) -> None:
    """Register the public key + bound user in ob-note's config (applied on redeploy)."""
    kms = boto3.client("kms", region_name=config["region"])
    der = kms.get_public_key(KeyId=config["signing_key_arn"])["PublicKey"]
    trust = {"user_id": config["vault_user_id"].lower(), "public_key": base64.b64encode(der).decode()}
    path = ob_note_root / "config.json"
    if not path.is_file():
        raise RuntimeError(f"{path} not found; pass --ob-note-root")
    target = load_config(path)
    if target.get("mcp_service_auth") != trust:
        target["mcp_service_auth"] = trust
        save_config(target, path)
        print(f"! Updated mcp_service_auth in {path}. Redeploy ob-note: python installer.py --skip-use-vault")


# ------------------------------------------------------------------ Image
def build_and_push(config: dict[str, Any]) -> str:
    region, account = config["region"], config["accountId"]
    ecr = boto3.client("ecr", region_name=region)
    try:
        ecr.create_repository(repositoryName=ECR_REPOSITORY)
    except ecr.exceptions.RepositoryAlreadyExistsException:
        pass
    registry = f"{account}.dkr.ecr.{region}.amazonaws.com"
    auth = ecr.get_authorization_token()["authorizationData"][0]["authorizationToken"]
    user, password = base64.b64decode(auth).decode().split(":", 1)
    subprocess.run(["docker", "login", "--username", user, "--password-stdin", registry],
                   input=password, text=True, check=True)
    tag = datetime.now().strftime("%Y%m%d%H%M%S")
    image = f"{registry}/{ECR_REPOSITORY}:{tag}"
    subprocess.run(["docker", "build", "--platform", "linux/arm64", "--provenance=false", "--sbom=false",
                    "-t", image, str(ROOT)], check=True)
    subprocess.run(["docker", "push", image], check=True)
    return tag


# ------------------------------------------------------------------ Runtime
def find_runtime(control) -> dict[str, Any] | None:
    kwargs: dict[str, Any] = {}
    while True:
        page = control.list_agent_runtimes(**kwargs)
        for item in page.get("agentRuntimes", []):
            if item["agentRuntimeName"] == RUNTIME_NAME:
                return item
        if not page.get("nextToken"):
            return None
        kwargs["nextToken"] = page["nextToken"]


def wait_ready(control, runtime_id: str) -> dict[str, Any]:
    for _ in range(180):
        info = control.get_agent_runtime(agentRuntimeId=runtime_id)
        if info["status"] == "READY":
            return info
        if info["status"].endswith("FAILED"):
            raise RuntimeError(f"{info['status']}: {info.get('failureReason', '')}")
        time.sleep(5)
    raise RuntimeError("Timed out waiting for runtime READY")


def resource_policy(arn: str, principals: list[str]) -> dict[str, Any]:
    return {
        "Version": "2012-10-17",
        "Statement": [
            {"Sid": "AllowOwners", "Effect": "Allow", "Principal": {"AWS": principals},
             "Action": "bedrock-agentcore:InvokeAgentRuntime", "Resource": arn},
            {"Sid": "DenyEveryoneElse", "Effect": "Deny", "Principal": "*", "Action": INVOKE_ACTIONS,
             "Resource": arn, "Condition": {"ArnNotEquals": {"aws:PrincipalArn": principals}}},
        ],
    }


def deploy_runtime(config: dict[str, Any]) -> str:
    region = config["region"]
    control = boto3.client("bedrock-agentcore-control", region_name=region)
    image = f"{config['accountId']}.dkr.ecr.{region}.amazonaws.com/{ECR_REPOSITORY}:{config['latest_image_tag']}"
    params = {
        "description": DESCRIPTION,
        "agentRuntimeArtifact": {"containerConfiguration": {"containerUri": image}},
        "networkConfiguration": {"networkMode": "PUBLIC"},
        "roleArn": config["agent_runtime_role"],
        "protocolConfiguration": {"serverProtocol": "MCP"},
        "platformVersion": "V2",
        # No authorizerConfiguration → IAM SigV4.
        "environmentVariables": {
            "AWS_REGION": region,
            "AWS_DEFAULT_REGION": region,
            "VAULT_API_URL": config["vault_api_url"],
            "VAULT_USER_ID": config["vault_user_id"],
            "VAULT_SIGNING_KEY_ID": config["signing_key_arn"],
        },
    }
    existing = find_runtime(control)
    for attempt in range(6):
        try:
            if existing:
                resp = control.update_agent_runtime(agentRuntimeId=existing["agentRuntimeId"], **params)
            else:
                resp = control.create_agent_runtime(agentRuntimeName=RUNTIME_NAME, **params)
            break
        except ClientError as e:
            if attempt == 5 or "role" not in str(e).lower():
                raise
            time.sleep(10)  # IAM propagation
    arn = resp["agentRuntimeArn"]
    config["agent_runtime_arn"] = arn
    save_config(config)
    print(f"Waiting for {arn} …", flush=True)
    wait_ready(control, resp["agentRuntimeId"])
    try:
        control.put_resource_policy(resourceArn=arn, policy=json.dumps(resource_policy(arn, config["allowed_principals"])))
    except ClientError:
        if not existing:  # never leave a new runtime open to the whole account
            control.delete_agent_runtime(agentRuntimeId=resp["agentRuntimeId"])
        raise
    print(f"✓ Runtime READY; invocation limited to {', '.join(config['allowed_principals'])}")
    return arn


def mcp_url(arn: str, region: str) -> str:
    encoded = arn.replace(":", "%3A").replace("/", "%2F")
    return f"https://bedrock-agentcore.{region}.amazonaws.com/runtimes/{encoded}/invocations?qualifier=DEFAULT"


def register_cursor(config: dict[str, Any], path: Path) -> None:
    region = config["region"]
    data = load_config(path)
    data.setdefault("mcpServers", {})["ob-note"] = {
        "type": "stdio",
        "command": shutil.which("uvx") or "uvx",
        "args": ["mcp-proxy-for-aws@latest", config["mcp_url"], "--service", "bedrock-agentcore",
                 "--region", region, "--profile", "default"],
        "env": {"AWS_PROFILE": "default", "AWS_REGION": region, "AWS_DEFAULT_REGION": region},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    save_config(data, path)
    print(f"✓ Registered ob-note in {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ob-note-root", type=Path, default=WORKSPACE / "ob-note")
    parser.add_argument("--register-cursor", type=Path, nargs="?", const=WORKSPACE / ".cursor" / "mcp.json",
                        help="Add the server to a Cursor mcp.json")
    args = parser.parse_args()

    config = {**DEFAULTS, **load_config()}
    ident = boto3.client("sts", region_name=config["region"]).get_caller_identity()
    config["accountId"] = ident["Account"]
    config.setdefault("allowed_principals", [caller_principal(ident["Arn"])])

    config["agent_runtime_role"] = ensure_role(config)
    config["signing_key_arn"] = ensure_kms_key(config, config["agent_runtime_role"])
    put_role_policy(config, config["signing_key_arn"])
    save_config(config)
    sync_ob_note_trust(config, args.ob_note_root)

    config["latest_image_tag"] = build_and_push(config)
    config["ecr_repository"] = ECR_REPOSITORY
    arn = deploy_runtime(config)
    config["agent_runtime_name"] = RUNTIME_NAME
    config["mcp_url"] = config["ob_note_mcp_url"] = mcp_url(arn, config["region"])
    save_config(config)
    print(f"MCP URL: {config['mcp_url']}")
    if args.register_cursor:
        register_cursor(config, args.register_cursor)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    raise SystemExit(main())
