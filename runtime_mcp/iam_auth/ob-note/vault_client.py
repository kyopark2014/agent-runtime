#!/usr/bin/env python3
"""HTTP client helpers for the ob-note vault API (IAM-auth MCP package).

Inbound: AgentCore Runtime verifies the caller's IAM SigV4 signature.
Outbound: this process signs a short-lived ES256 JWT with a dedicated KMS key
and sends ``Authorization: VaultService <jwt>``. The vault owner is fixed at
deploy time (``VAULT_USER_ID``); ob-note enforces the same binding.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("ob-note-mcp")

AUTH_SCHEME = "VaultService"
ISSUER = "ob-note-iam-mcp"
AUDIENCE = "ob-note"
TOKEN_TTL_SECONDS = 300
TOKEN_REFRESH_MARGIN = 60

_token_lock = threading.Lock()
_token_cache: tuple[str, int] = ("", 0)
_kms = None


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _env(name: str) -> str:
    value = (os.environ.get(name) or "").strip()
    if not value:
        raise RuntimeError(f"{name} is not configured")
    return value


def vault_base_url() -> str:
    return (os.environ.get("VAULT_API_URL") or "https://vault.my-agentic-ai.click").strip().rstrip("/")


def resolve_actor_id(actor_id: Optional[str] = None) -> str:
    """Return the configured vault owner; reject any other account."""
    owner = _env("VAULT_USER_ID").lower()
    value = (actor_id or "").strip().lower()
    if value and value != owner:
        raise PermissionError(f"This server only serves {owner}; omit actor_id.")
    return owner


resolve_user_id = resolve_actor_id


def normalize_vault_path(path: str) -> str:
    """Reject absolute paths and ``..`` segments; return vault-relative path."""
    raw = (path or "").strip().replace("\\", "/")
    if not raw:
        raise ValueError("path is required")
    if raw.startswith("/") or (len(raw) >= 2 and raw[1] == ":"):
        raise ValueError(f"absolute paths are not allowed: {path}")
    parts: list[str] = []
    for seg in raw.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            raise ValueError(f"path traversal is not allowed: {path}")
        parts.append(seg)
    if not parts:
        raise ValueError(f"invalid vault path: {path}")
    return "/".join(parts)


def _der_to_jose(der: bytes) -> bytes:
    """Convert a KMS DER ECDSA P-256 signature to the 64-byte JOSE form."""
    r_len = der[3]
    r = int.from_bytes(der[4:4 + r_len], "big")
    s_start = 6 + r_len
    s = int.from_bytes(der[s_start:s_start + der[s_start - 1]], "big")
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def _kms_client():
    global _kms
    if _kms is None:
        import boto3

        _kms = boto3.client(
            "kms", region_name=os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "us-west-2"
        )
    return _kms


def _service_token(user_id: str) -> str:
    global _token_cache
    with _token_lock:
        now = int(time.time())
        token, exp = _token_cache
        if token and now < exp - TOKEN_REFRESH_MARGIN:
            return token
        exp = now + TOKEN_TTL_SECONDS
        claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": user_id, "iat": now, "exp": exp}
        signing_input = ".".join(
            _b64encode(json.dumps(part, separators=(",", ":")).encode())
            for part in ({"alg": "ES256", "typ": "JWT"}, claims)
        )
        signed = _kms_client().sign(
            KeyId=_env("VAULT_SIGNING_KEY_ID"),
            Message=signing_input.encode("ascii"),
            MessageType="RAW",
            SigningAlgorithm="ECDSA_SHA_256",
        )
        token = f"{signing_input}.{_b64encode(_der_to_jose(signed['Signature']))}"
        _token_cache = (token, exp)
        return token


def _auth_headers(user_id: str, *, require_auth: bool = True) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if require_auth:
        headers["Authorization"] = f"{AUTH_SCHEME} {_service_token(resolve_actor_id(user_id))}"
    return headers


def api_request(
    method: str,
    path: str,
    *,
    user_id: Optional[str] = None,
    query: Optional[dict[str, Any]] = None,
    body: Optional[dict[str, Any]] = None,
    timeout: float = 60.0,
) -> Any:
    uid = resolve_user_id(user_id)
    base = vault_base_url()
    url = f"{base}{path}"
    if query:
        filtered = {k: v for k, v in query.items() if v is not None and v != ""}
        if filtered:
            url = f"{url}?{urllib.parse.urlencode(filtered)}"

    require_auth = path.rstrip("/") != "/api/health"
    data = None
    headers = _auth_headers(uid, require_auth=require_auth)
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as resp:
            raw = resp.read()
            if not raw:
                return {"ok": True, "status": resp.status}
            return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(detail)
        except Exception:
            parsed = detail
        raise RuntimeError(f"HTTP {exc.code} {method.upper()} {path}: {parsed}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Failed to reach ob-note at {base}: {exc}") from exc


def api_request_bytes(
    method: str,
    path: str,
    *,
    user_id: Optional[str] = None,
    query: Optional[dict[str, Any]] = None,
    timeout: float = 60.0,
    max_bytes: int = 2 * 1024 * 1024,
) -> tuple[bytes, str]:
    """GET binary vault content (e.g. ``/api/files/raw``). Returns ``(body, content_type)``."""
    uid = resolve_user_id(user_id)
    base = vault_base_url()
    url = f"{base}{path}"
    if query:
        filtered = {k: v for k, v in query.items() if v is not None and v != ""}
        if filtered:
            url = f"{url}?{urllib.parse.urlencode(filtered)}"

    headers = _auth_headers(uid, require_auth=True)
    headers["Accept"] = "*/*"
    req = urllib.request.Request(url, headers=headers, method=method.upper())
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as resp:
            ctype = (resp.headers.get("Content-Type") or "application/octet-stream").split(";")[0].strip()
            chunks: list[bytes] = []
            total = 0
            while True:
                block = resp.read(64 * 1024)
                if not block:
                    break
                total += len(block)
                if total > max_bytes:
                    raise RuntimeError(f"Asset too large (max {max_bytes} bytes)")
                chunks.append(block)
            return b"".join(chunks), ctype
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(detail)
        except Exception:
            parsed = detail
        raise RuntimeError(f"HTTP {exc.code} {method.upper()} {path}: {parsed}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Failed to reach ob-note at {base}: {exc}") from exc


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)


def _assert_public_host(host: str) -> None:
    """Reject hosts that resolve to loopback/private/link-local/reserved space."""
    import ipaddress
    import socket

    if not host:
        raise ValueError("source_url has no host")
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise ValueError(f"cannot resolve host: {host}") from exc
    for info in infos:
        addr = ipaddress.ip_address(info[4][0].split("%")[0])
        if not addr.is_global:
            raise ValueError("source_url must point to a public host")


def fetch_bytes(
    url: str,
    *,
    timeout: float = 60.0,
    max_bytes: int = 15 * 1024 * 1024,
) -> tuple[bytes, str]:
    """Download bytes from a public https URL. Returns ``(body, content_type)``.

    https only, public addresses only, redirects refused, remote error bodies
    never echoed (SSRF guard: the MCP runs next to cloud metadata endpoints).
    """
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValueError("source_url is required")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme != "https":
        raise ValueError(f"unsupported URL scheme: {parsed.scheme or '(none)'} (https only)")
    if parsed.username or parsed.password:
        raise ValueError("credentials in source_url are not allowed")
    host = parsed.hostname or ""
    _assert_public_host(host)

    req = urllib.request.Request(
        cleaned,
        headers={"Accept": "*/*", "User-Agent": "ob-note-mcp/1.0"},
        method="GET",
    )
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as resp:
            ctype = (
                resp.headers.get("Content-Type") or "application/octet-stream"
            ).split(";")[0].strip()
            chunks: list[bytes] = []
            total = 0
            while True:
                block = resp.read(64 * 1024)
                if not block:
                    break
                total += len(block)
                if total > max_bytes:
                    raise RuntimeError(f"Download too large (max {max_bytes} bytes)")
                chunks.append(block)
            data = b"".join(chunks)
            if not data:
                raise RuntimeError("Empty download")
            return data, ctype
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} GET {host}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Failed to fetch {host}") from exc


def api_upload(
    vault_path: str,
    data: bytes,
    *,
    filename: Optional[str] = None,
    content_type: Optional[str] = None,
    user_id: Optional[str] = None,
    timeout: float = 120.0,
) -> Any:
    """POST multipart ``/api/files/upload`` (images / binary beside a note)."""
    import mimetypes

    uid = resolve_user_id(user_id)
    cleaned = normalize_vault_path(vault_path)
    if not data:
        raise ValueError("empty file")

    name = filename or Path(cleaned).name or "upload.bin"
    ctype = (
        (content_type or "").strip()
        or mimetypes.guess_type(name)[0]
        or "application/octet-stream"
    )
    boundary = f"----VaultUpload{int(time.time() * 1000)}{os.getpid()}"
    body = (
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="path"\r\n\r\n'
            f"{cleaned}\r\n"
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode("utf-8")
        + data
        + f"\r\n--{boundary}--\r\n".encode("utf-8")
    )

    headers = _auth_headers(uid, require_auth=True)
    headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    url = f"{vault_base_url()}/api/files/upload"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as resp:
            raw = resp.read()
            return json.loads(raw.decode("utf-8")) if raw else {"ok": True, "path": cleaned}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(detail)
        except Exception:
            parsed = detail
        raise RuntimeError(f"HTTP {exc.code} POST /api/files/upload: {parsed}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Failed to reach ob-note at {vault_base_url()}: {exc}") from exc


def to_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)
