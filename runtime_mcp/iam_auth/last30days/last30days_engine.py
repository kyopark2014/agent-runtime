"""Subprocess wrapper around the vendored last30days Python engine.

Mirrors the official Go MCP ``internal/engine.Run`` behavior: invoke
``engine/last30days.py`` with a timeout, MCP-safe env defaults, and
captured stdout/stderr.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

logger = logging.getLogger("last30days-mcp.engine")

ENGINE_ROOT = Path(__file__).resolve().parent / "engine"
ENGINE_SCRIPT = ENGINE_ROOT / "last30days.py"
DEFAULT_TIMEOUT_SEC = 300  # 5 minutes (same as upstream Go MCP)
TIMEOUT_ENV = "LAST30DAYS_MCP_TIMEOUT"
SAVE_DIR_ENV = "LAST30DAYS_MEMORY_DIR"
DEFAULT_SAVE_DIR = "/tmp/Last30Days"

# MCP-facing runs never read browser cookies and skip Jobs/Patent digests
# the model cannot act on without the full skill contract files.
MCP_DEFAULT_ENV = {
    "LAST30DAYS_NO_JOBS_DIGEST": "1",
    "LAST30DAYS_NO_PATENT_DIGEST": "1",
    "LAST30DAYS_NO_REPORT_CHECKLIST": "1",
}
MONID_SECRET_NAME = "monidapikey"
SCRAPECREATORS_SECRET_NAME = "scrapecreatorsapikey"
# Host last30days skill enables these comment lanes when the SC key is present.
SC_INCLUDE_SOURCES = (
    "tiktok,instagram,youtube_comments,tiktok_comments,instagram_comments"
)
# AgentCore egress IPs are blocked/rate-limited on public Reddit; SC is the
# working path once the key is loaded. Do not override an explicit pin.
MCP_REDDIT_BACKEND = "scrapecreators"
# Hosts load the key into process env, then forward it on this AgentCore header.
HOST_SCRAPECREATORS_HEADER = (
    "X-Amzn-Bedrock-AgentCore-Runtime-Custom-Scrapecreators-Api-Key"
)


def _aws_region() -> str:
    return (
        os.environ.get("AWS_REGION")
        or os.environ.get("AWS_DEFAULT_REGION")
        or "us-west-2"
    )


def _load_secret_api_key(
    *,
    env_name: str,
    secret_name: str,
    json_keys: Sequence[str],
) -> str:
    """Load an API key from process env or a Secrets Manager JSON secret.

    Process env wins so local overrides work. Never logs the key value.
    """
    existing = (os.environ.get(env_name) or "").strip()
    if existing:
        return existing

    try:
        import boto3

        client = boto3.client("secretsmanager", region_name=_aws_region())
        response = client.get_secret_value(SecretId=secret_name)
        secret_data = json.loads(response.get("SecretString") or "{}")
        key = ""
        for json_key in json_keys:
            key = (secret_data.get(json_key) or "").strip()
            if key:
                break
        if key:
            os.environ[env_name] = key
            logger.info("%s loaded from Secrets Manager: %s", env_name, secret_name)
            return key
    except Exception as exc:
        logger.info(
            "%s not loaded from Secrets Manager %s: %s",
            env_name,
            secret_name,
            type(exc).__name__,
        )
    return ""


def load_monid_api_key() -> str:
    """Load MONID_API_KEY from process env or the shared Secrets Manager secret.

    Process env wins so local overrides work. The secret JSON uses
    ``monid_api_key`` (installer convention) and also accepts ``MONID_API_KEY``.
    Never logs the key value.
    """
    return _load_secret_api_key(
        env_name="MONID_API_KEY",
        secret_name=MONID_SECRET_NAME,
        json_keys=("monid_api_key", "MONID_API_KEY"),
    )


def load_scrapecreators_api_key() -> str:
    """Load SCRAPECREATORS_API_KEY from process env or Secrets Manager.

    Matches the agentic-work host loader: secret ``scrapecreatorsapikey`` with
    JSON field ``scrapecreators_api_key``. Also accepts ``SCRAPECREATORS_API_KEY``.
    Never logs the key value.
    """
    return _load_secret_api_key(
        env_name="SCRAPECREATORS_API_KEY",
        secret_name=SCRAPECREATORS_SECRET_NAME,
        json_keys=("scrapecreators_api_key", "SCRAPECREATORS_API_KEY"),
    )


def apply_mcp_source_defaults(env: dict[str, str] | None = None) -> None:
    """Activate host-equivalent source lanes for the MCP container.

    TikTok/Instagram activate on the ScrapeCreators key alone; comments need
    INCLUDE_SOURCES. Public Reddit is unreliable from datacenter IPs, so the
    MCP path pins Reddit to ScrapeCreators when the key is present.
    """
    target = os.environ if env is None else env
    if (target.get("SCRAPECREATORS_API_KEY") or "").strip():
        if not (target.get("INCLUDE_SOURCES") or "").strip():
            target["INCLUDE_SOURCES"] = SC_INCLUDE_SOURCES
        if not (target.get("LAST30DAYS_REDDIT_BACKEND") or "").strip():
            target["LAST30DAYS_REDDIT_BACKEND"] = MCP_REDDIT_BACKEND


def host_scrapecreators_env(headers: object | None) -> dict[str, str]:
    """Map the host-forwarded ScrapeCreators header into engine env."""
    if not headers:
        return {}
    getter = getattr(headers, "get", None)
    raw = ""
    if callable(getter):
        raw = getter(HOST_SCRAPECREATORS_HEADER) or getter(
            HOST_SCRAPECREATORS_HEADER.lower()
        ) or ""
    if not raw and hasattr(headers, "items"):
        want = HOST_SCRAPECREATORS_HEADER.lower()
        for name, value in headers.items():
            if str(name).lower() == want:
                raw = value or ""
                break
    key = str(raw).strip()
    if not key:
        return {}
    logger.info("SCRAPECREATORS_API_KEY provided by host header")
    return {"SCRAPECREATORS_API_KEY": key}


def load_runtime_secrets() -> None:
    """Load optional engine keys and apply MCP source defaults."""
    load_monid_api_key()
    load_scrapecreators_api_key()
    apply_mcp_source_defaults()
    logger.info(
        "runtime keys: monid=%s scrapecreators=%s include_sources=%s reddit_backend=%s",
        "yes" if (os.environ.get("MONID_API_KEY") or "").strip() else "no",
        "yes" if (os.environ.get("SCRAPECREATORS_API_KEY") or "").strip() else "no",
        (os.environ.get("INCLUDE_SOURCES") or "").strip() or "-",
        (os.environ.get("LAST30DAYS_REDDIT_BACKEND") or "").strip() or "auto",
    )


@dataclass
class RunResult:
    stdout: str
    stderr: str
    exit_code: int
    timed_out: bool


def resolve_timeout(explicit: float | None = None) -> float:
    if explicit is not None and explicit > 0:
        return float(explicit)
    raw = (os.environ.get(TIMEOUT_ENV) or "").strip()
    if raw:
        try:
            if raw.endswith(("s", "m", "h")):
                # simple duration: Ns / Nm / Nh
                unit = raw[-1]
                value = float(raw[:-1])
                mult = {"s": 1.0, "m": 60.0, "h": 3600.0}[unit]
                if value > 0:
                    return value * mult
            secs = float(raw)
            if secs > 0:
                return secs
        except ValueError:
            pass
    return float(DEFAULT_TIMEOUT_SEC)


def mcp_save_dir() -> str:
    return (os.environ.get(SAVE_DIR_ENV) or "").strip() or DEFAULT_SAVE_DIR


def _log_engine_coverage(stderr: str) -> None:
    """Surface Partial Coverage / source failures that success used to hide."""
    text = (stderr or "").strip()
    if not text:
        return
    needles = (
        "partial coverage",
        "rate-limit",
        "rate limited",
        "blocked",
        "unreachable",
        "failed",
        "timeout",
        "bot",
        "429",
        "scrapecreators",
        "reddit",
        "youtube",
        "web ",
        "keyless",
        "throttl",
    )
    interesting = [
        line for line in text.splitlines()
        if any(token in line.lower() for token in needles)
    ]
    if interesting:
        logger.info("engine coverage:\n%s", "\n".join(interesting[-80:]))


def build_child_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    load_runtime_secrets()
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    # Engine imports ``from lib import ...`` relative to engine/
    env["PYTHONPATH"] = str(ENGINE_ROOT)
    env.update(MCP_DEFAULT_ENV)
    # Writable dirs inside the container
    env.setdefault(SAVE_DIR_ENV, DEFAULT_SAVE_DIR)
    env.setdefault("HOME", "/tmp")
    env.setdefault("XDG_CONFIG_HOME", "/tmp/.config")
    env.setdefault("XDG_CACHE_HOME", "/tmp/.cache")
    if extra:
        env.update({k: v for k, v in extra.items() if str(v).strip()})
    apply_mcp_source_defaults(env)
    return env


def run_engine(
    args: Sequence[str],
    *,
    timeout: float | None = None,
    extra_env: dict[str, str] | None = None,
) -> RunResult:
    if not ENGINE_SCRIPT.is_file():
        raise FileNotFoundError(f"engine script missing: {ENGINE_SCRIPT}")

    timeout_sec = resolve_timeout(timeout)
    cmd = [sys.executable, str(ENGINE_SCRIPT), *args]
    env = build_child_env(extra_env)

    logger.info(
        "engine run timeout=%ss args=%s",
        int(timeout_sec),
        " ".join(args[:8]) + ("…" if len(args) > 8 else ""),
    )

    # New session so we can SIGTERM the whole process group on timeout
    # (mirrors upstream MCP SIGTERM handling for yt-dlp / bird-search children).
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        cwd=str(ENGINE_ROOT),
        start_new_session=True,
    )
    timed_out = False
    try:
        stdout, stderr = proc.communicate(timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        deadline = time.monotonic() + 5.0
        while proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        stdout, stderr = proc.communicate()
        raise TimeoutError(
            f"engine: subprocess exceeded {int(timeout_sec)}s timeout"
        ) from None
    finally:
        if timed_out and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    code = int(proc.returncode or 0)
    result = RunResult(
        stdout=stdout or "",
        stderr=stderr or "",
        exit_code=code,
        timed_out=False,
    )
    if code == 0:
        _log_engine_coverage(result.stderr)
    if code != 0:
        detail = (stderr or stdout or "").strip()
        msg = f"engine: subprocess exited with code {code}"
        if detail:
            msg = f"{msg}\nengine stderr:\n{detail[-4000:]}"
        raise RuntimeError(msg)
    return result


def research_args(
    topic: str,
    *,
    emit: str = "compact",
    save: bool = False,
    plan_json: str | None = None,
    extra_flags: Sequence[str] | None = None,
) -> list[str]:
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("topic is required")
    emit = (emit or "compact").strip() or "compact"
    if emit not in {"compact", "html", "json"}:
        raise ValueError("emit must be 'compact', 'html', or 'json'")

    args: list[str] = [topic, f"--emit={emit}", "--no-browser-cookies", "--auto-resolve"]
    if save:
        args.extend(["--save-dir", mcp_save_dir()])
    if plan_json and plan_json.strip():
        # Engine accepts --plan - for stdin; for MCP we write a temp plan via --plan file
        # Prefer inline path: caller may pass already-validated JSON via env.
        args.extend(["--plan", "-"])
    if extra_flags:
        args.extend(extra_flags)
    return args


def run_research(
    topic: str,
    *,
    emit: str = "compact",
    save: bool = False,
    plan_json: str | None = None,
    extra_flags: Sequence[str] | None = None,
    timeout: float | None = None,
    extra_env: dict[str, str] | None = None,
) -> str:
    args = research_args(
        topic,
        emit=emit,
        save=save,
        plan_json=plan_json,
        extra_flags=extra_flags,
    )
    if plan_json and plan_json.strip():
        # Feed plan on stdin
        return _run_with_stdin(args, plan_json, timeout=timeout, extra_env=extra_env)
    return run_engine(args, timeout=timeout, extra_env=extra_env).stdout


def _run_with_stdin(
    args: Sequence[str],
    stdin_text: str,
    *,
    timeout: float | None = None,
    extra_env: dict[str, str] | None = None,
) -> str:
    if not ENGINE_SCRIPT.is_file():
        raise FileNotFoundError(f"engine script missing: {ENGINE_SCRIPT}")
    timeout_sec = resolve_timeout(timeout)
    cmd = [sys.executable, str(ENGINE_SCRIPT), *args]
    env = build_child_env(extra_env)
    try:
        completed = subprocess.run(
            cmd,
            input=stdin_text,
            capture_output=True,
            text=True,
            env=env,
            cwd=str(ENGINE_ROOT),
            timeout=timeout_sec,
            start_new_session=True,
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(
            f"engine: subprocess exceeded {int(timeout_sec)}s timeout"
        ) from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        msg = f"engine: subprocess exited with code {completed.returncode}"
        if detail:
            msg = f"{msg}\nengine stderr:\n{detail[-4000:]}"
        raise RuntimeError(msg)
    _log_engine_coverage(completed.stderr or "")
    return completed.stdout or ""


def run_doctor(
    *,
    cached: bool = False,
    as_json: bool = True,
    extra_env: dict[str, str] | None = None,
) -> str:
    args = ["doctor"]
    if cached:
        args.append("--cached")
    if as_json:
        args.append("--json")
    return run_engine(args, timeout=120, extra_env=extra_env).stdout


def run_diagnose(
    *,
    as_json: bool = True,
    extra_env: dict[str, str] | None = None,
) -> str:
    args = ["--diagnose"]
    if as_json:
        args.append("--emit=json")
    return run_engine(args, timeout=120, extra_env=extra_env).stdout


def run_preflight(
    *,
    fmt: str = "text",
    extra_env: dict[str, str] | None = None,
) -> str:
    fmt = (fmt or "text").strip() or "text"
    if fmt not in {"text", "json"}:
        raise ValueError("format must be 'text' or 'json'")
    args = [
        "--preflight",
        "--preflight-report-on-save-dir",
        mcp_save_dir(),
    ]
    if fmt == "json":
        args.append("--emit=json")
    return run_engine(args, timeout=60, extra_env=extra_env).stdout
