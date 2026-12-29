"""Shared helpers for Agent Runtime Web UI."""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import traceback
import unicodedata
from urllib import parse

import boto3

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("utils")

script_dir = os.path.dirname(os.path.abspath(__file__))
config_path = os.path.join(script_dir, "config.json")
favorite_tools_path = os.path.join(script_dir, "favorite_tools.json")

MCP_OPTIONS = [
    "kb-retriever",
    "use-aws",
    "websearch",
    "aws document",
    "사용자 설정",
]
DEFAULT_MCP_SERVERS = ["kb-retriever", "use-aws", "websearch"]

MODELS = [
    "Claude 5.6 Opus",
    "Claude 5.6 Sonnet",
    "Claude 5.5 Sonnet",
    "Claude 5.0 Sonnet",
    "Claude 5.0 Opus",
    "Claude 4.6 Sonnet",
    "Claude Fable 5",
    "Claude Fable 5.1",
    "Claude Fable 5.2",
    "Claude 5.5 Haiku",
    "Claude 4.5 Haiku",
    "Claude 4.5 Sonnet",
    "Claude 4.5 Opus",
    "Claude 4 Opus",
    "Claude 4 Sonnet",
    "Claude 3.7 Sonnet",
    "Claude 3.5 Sonnet",
    "Claude 3.0 Sonnet",
    "Claude 3.5 Haiku",
    "OpenAI OSS 120B",
    "OpenAI OSS 20B",
    "Nova 2 Lite",
    "Nova Premier",
    "Nova Pro",
    "Nova Lite",
    "Nova Micro",
]
DEFAULT_MODEL = "Claude 5.5 Sonnet"

PLATFORMS = ["AgentCore", "Docker"]
AGENT_TYPES = ["langgraph", "strands", "claude"]
MODES = ["Agent", "Agent (Chat)"]
DEFAULT_PLATFORM = "AgentCore"
DEFAULT_AGENT_TYPE = "langgraph"
DEFAULT_HISTORY_MODE = "Enable"

_DEFAULT_USER_SETTINGS: dict[str, object] = {
    "platform": DEFAULT_PLATFORM,
    "agent_type": DEFAULT_AGENT_TYPE,
    "history_mode": DEFAULT_HISTORY_MODE,
}


def nfc_filename(filename: str | None, *, default: str = "") -> str:
    name = unicodedata.normalize("NFC", os.path.basename(filename or "").strip())
    name = name.replace("\x00", "")
    if name in {".", ".."}:
        return default
    return name or default


def _default_session_storage_dir() -> str:
    for candidate in ("/mnt/app-data", "/mnt/workspace"):
        if os.path.isdir(candidate):
            return candidate
    return os.path.join(script_dir, ".session_storage")


SESSION_STORAGE_DIR = os.environ.get("SESSION_STORAGE_DIR") or _default_session_storage_dir()


DEFAULT_PROJECT_NAME = "agent-runtime"
PLACEHOLDER_ACCOUNT_ID = "000000000000"


def _resolve_aws_identity() -> tuple[str, str]:
    session = boto3.Session()
    bedrock_region = session.region_name or os.environ.get("AWS_DEFAULT_REGION", "us-west-2")
    sts = boto3.client("sts")
    account_id = sts.get_caller_identity()["Account"]
    return bedrock_region, account_id


def load_config():
    loaded = False
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        loaded = True
    except Exception as e:
        logger.error("Error loading config: %s", e)
        config = {}

    changed = not loaded
    if not config.get("projectName"):
        config["projectName"] = DEFAULT_PROJECT_NAME
        changed = True

    needs_region = not config.get("region")
    needs_account = (not config.get("accountId")) or config.get("accountId") == PLACEHOLDER_ACCOUNT_ID
    if needs_region or needs_account:
        try:
            bedrock_region, account_id = _resolve_aws_identity()
            if needs_region:
                config["region"] = bedrock_region
            if needs_account:
                config["accountId"] = account_id
            changed = True
        except Exception as aws_err:
            logger.warning("Could not resolve AWS account/region: %s", aws_err)
            if needs_region:
                config["region"] = os.environ.get("AWS_DEFAULT_REGION", "us-west-2")
                changed = True
            if needs_account and not config.get("accountId"):
                config["accountId"] = os.environ.get("AWS_ACCOUNT_ID", PLACEHOLDER_ACCOUNT_ID)
                changed = True

    if changed:
        try:
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=2)
        except OSError:
            pass
    return config


def load_favorite_tools() -> dict[str, list[str]]:
    try:
        with open(favorite_tools_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    favorites: dict[str, list[str]] = {}
    for key in ("MCP", "SKILL"):
        values = data.get(key, [])
        if isinstance(values, list):
            favorites[key] = [v for v in values if isinstance(v, str) and v.strip()]
        else:
            favorites[key] = []
    return favorites


def save_favorite_tools(
    *, skills: list[str] | None = None, mcp_servers: list[str] | None = None
) -> dict[str, list[str]]:
    favorites = load_favorite_tools()
    if skills is not None:
        favorites["SKILL"] = [v for v in skills if isinstance(v, str) and v.strip()]
    if mcp_servers is not None:
        favorites["MCP"] = [v for v in mcp_servers if isinstance(v, str) and v.strip()]
    with open(favorite_tools_path, "w", encoding="utf-8") as f:
        json.dump(favorites, f, ensure_ascii=False, indent=2)
    return favorites


def get_initial_tool_defaults() -> tuple[list[str], list[str]]:
    favorite_tools = load_favorite_tools()
    default_skills = favorite_tools.get("SKILL") or []
    default_mcp_servers = favorite_tools.get("MCP") or list(DEFAULT_MCP_SERVERS)
    return default_skills, default_mcp_servers


def sanitize_user_path_segment(user_id: str | None) -> str | None:
    if not user_id:
        return None
    raw = str(user_id).strip()
    if raw.startswith("v1.") and raw.count(".") >= 2:
        logger.warning("Refusing signed session token as S3 path segment")
        return None
    if len(raw) > 128:
        logger.warning("Refusing oversized user_id as S3 path segment")
        return None
    segment = raw.replace("/", "_").replace("\\", "_").replace("..", "_").lower()
    return segment or None


def get_user_db_path(user_id: str | None) -> str:
    """Durable per-user tasks/messages DB path."""
    segment = sanitize_user_path_segment(user_id) or "default"
    return os.path.join(SESSION_STORAGE_DIR, segment, f"{segment}.db")


def get_user_settings_path(user_id: str | None) -> str:
    segment = sanitize_user_path_segment(user_id) or "default"
    return os.path.join(SESSION_STORAGE_DIR, segment, "settings.json")


def _normalize_string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            continue
        name = item.strip()
        if not name or name in seen:
            continue
        seen.add(name)
        out.append(name)
    return out


def load_user_settings(user_id: str | None) -> dict[str, object]:
    settings = dict(_DEFAULT_USER_SETTINGS)
    path = get_user_settings_path(user_id)
    if not os.path.isfile(path):
        return settings
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return settings
        if "mcp_servers" in raw:
            settings["mcp_servers"] = _normalize_string_list(raw.get("mcp_servers"))
        if "skills" in raw:
            settings["skills"] = _normalize_string_list(raw.get("skills"))
        if isinstance(raw.get("platform"), str) and raw["platform"] in PLATFORMS:
            settings["platform"] = raw["platform"]
        if isinstance(raw.get("agent_type"), str) and raw["agent_type"] in AGENT_TYPES:
            settings["agent_type"] = raw["agent_type"]
        if isinstance(raw.get("history_mode"), str) and raw["history_mode"] in {
            "Enable",
            "Disable",
        }:
            settings["history_mode"] = raw["history_mode"]
        if isinstance(raw.get("model_name"), str) and raw["model_name"].strip():
            settings["model_name"] = raw["model_name"].strip()
    except (OSError, json.JSONDecodeError) as e:
        logger.warning("Failed to load user settings %s: %s", path, e)
    return settings


def save_user_settings(user_id: str | None, **updates: object) -> dict[str, object]:
    segment = sanitize_user_path_segment(user_id)
    if not segment:
        raise ValueError("Invalid user_id for settings path")
    user_dir = os.path.join(SESSION_STORAGE_DIR, segment)
    os.makedirs(user_dir, exist_ok=True)
    settings = load_user_settings(user_id)
    for key, value in updates.items():
        if key in {"mcp_servers", "skills"}:
            settings[key] = _normalize_string_list(value)
        elif value is not None:
            settings[key] = value
    path = get_user_settings_path(user_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)
    return settings


def get_user_tool_defaults(user_id: str | None) -> tuple[list[str], list[str]]:
    fav_skills, fav_mcp = get_initial_tool_defaults()
    settings = load_user_settings(user_id)
    skills = settings.get("skills")
    mcp_servers = settings.get("mcp_servers")
    return (
        list(skills) if isinstance(skills, list) else fav_skills,
        list(mcp_servers) if isinstance(mcp_servers, list) else fav_mcp,
    )


def save_user_tool_defaults(
    user_id: str | None,
    *,
    skills: list[str] | None = None,
    mcp_servers: list[str] | None = None,
    platform: str | None = None,
    agent_type: str | None = None,
    history_mode: str | None = None,
    model_name: str | None = None,
) -> dict[str, object]:
    updates: dict[str, object] = {}
    if skills is not None:
        updates["skills"] = skills
    if mcp_servers is not None:
        updates["mcp_servers"] = mcp_servers
    if platform is not None:
        updates["platform"] = platform
    if agent_type is not None:
        updates["agent_type"] = agent_type
    if history_mode is not None:
        updates["history_mode"] = history_mode
    if model_name is not None:
        updates["model_name"] = model_name
    if not updates:
        return load_user_settings(user_id)
    return save_user_settings(user_id, **updates)


def get_contents_type(file_name: str) -> str:
    lower = file_name.lower()
    if lower.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if lower.endswith(".png"):
        return "image/png"
    if lower.endswith(".webp"):
        return "image/webp"
    if lower.endswith(".gif"):
        return "image/gif"
    return "application/octet-stream"


def upload_to_s3(
    file_bytes: bytes,
    file_name: str,
    user_id: str | None = None,
) -> dict | None:
    if not s3_bucket:
        logger.error("s3_bucket is not configured")
        return None

    file_name = nfc_filename(file_name, default="upload.bin")
    try:
        s3_client = boto3.client(service_name="s3", region_name=bedrock_region)
        content_type = get_contents_type(file_name)
        prefix = "images" if content_type.startswith("image/") else "docs"
        user_segment = sanitize_user_path_segment(user_id)
        if user_segment:
            s3_key = f"{prefix}/{user_segment}/{file_name}"
            relative_url_path = (
                f"{prefix}/{parse.quote(user_segment)}/{parse.quote(file_name)}"
            )
        else:
            s3_key = f"{prefix}/{file_name}"
            relative_url_path = f"{prefix}/{parse.quote(file_name)}"

        put_params = {
            "Bucket": s3_bucket,
            "Key": s3_key,
            "Metadata": {"content_type": content_type},
            "Body": file_bytes,
        }
        if content_type != "application/octet-stream":
            put_params["ContentType"] = content_type

        s3_client.put_object(**put_params)
        url = f"{sharing_url}/{relative_url_path}" if sharing_url else None
        return {
            "file_name": file_name,
            "s3_key": s3_key,
            "content_type": content_type,
            "url": url,
        }
    except Exception:
        logger.error("Error uploading to S3: %s", traceback.format_exc())
        return None


config = load_config()
bedrock_region = config["region"]
projectName = config["projectName"]
accountId = config["accountId"]
s3_bucket = config.get("s3_bucket") or (
    f"storage-for-{projectName}-{accountId}-{bedrock_region}"
)
sharing_url = (config.get("sharing_url") or "").rstrip("/")
