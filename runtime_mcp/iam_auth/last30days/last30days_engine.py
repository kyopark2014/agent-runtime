"""Subprocess wrapper around the vendored last30days Python engine.

Mirrors the official Go MCP ``internal/engine.Run`` behavior: invoke
``engine/last30days.py`` with a timeout, MCP-safe env defaults, and
captured stdout/stderr.
"""

from __future__ import annotations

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


def build_child_env(extra: dict[str, str] | None = None) -> dict[str, str]:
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
        env.update(extra)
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
        return _run_with_stdin(args, plan_json, timeout=timeout)
    return run_engine(args, timeout=timeout).stdout


def _run_with_stdin(
    args: Sequence[str],
    stdin_text: str,
    *,
    timeout: float | None = None,
) -> str:
    if not ENGINE_SCRIPT.is_file():
        raise FileNotFoundError(f"engine script missing: {ENGINE_SCRIPT}")
    timeout_sec = resolve_timeout(timeout)
    cmd = [sys.executable, str(ENGINE_SCRIPT), *args]
    env = build_child_env()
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
    return completed.stdout or ""


def run_doctor(*, cached: bool = False, as_json: bool = True) -> str:
    args = ["doctor"]
    if cached:
        args.append("--cached")
    if as_json:
        args.append("--json")
    return run_engine(args, timeout=120).stdout


def run_diagnose(*, as_json: bool = True) -> str:
    args = ["--diagnose"]
    if as_json:
        args.append("--emit=json")
    return run_engine(args, timeout=120).stdout


def run_preflight(*, fmt: str = "text") -> str:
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
    return run_engine(args, timeout=60).stdout
