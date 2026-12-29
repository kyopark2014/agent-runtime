"""MCP Apps (interactive UI) for the ob-note MCP server.

Six read tools carry ``_meta.ui.resourceUri`` -> ``ui://vault/viewer.html``. Each returns
JSON text (what the model reads) and ``structuredContent`` the UI draws from — both carry
``{"ok": true, "kind": "search|note|list|tree|graph|backlinks", ...payload}`` with a deep
link ``url`` on every note (content text keeps ok/kind so UI fallback works if a host
drops structuredContent).

The viewer supports Preview / Edit / Save (calls ``vault_write`` via the host proxy).
HTML is built from ``ui/`` (``python3 ui/build.py``).
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Any
from urllib.parse import quote_plus

import vault_client as vault
from mcp.server.apps import Apps, ResourceCsp, client_supports_apps
from mcp.server.mcpserver import Context
from mcp.types import CallToolResult, TextContent

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("ob-note-apps")

VIEW_URI = "ui://vault/viewer.html"
_HTML_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "dist", "vault-viewer.html")

apps = Apps()


def _load_html() -> str:
    if not os.path.isfile(_HTML_PATH):
        raise FileNotFoundError(
            f"{_HTML_PATH} is missing; run `python3 ui/build.py` and commit the output"
        )
    with open(_HTML_PATH, "r", encoding="utf-8") as f:
        return f.read()


def note_url(path: str) -> str:
    """Login-gated deep link to a note in ob-note (same shape the skills return)."""
    cleaned = (path or "").replace("\\", "/").lstrip("/").strip()
    return f"{vault.vault_base_url().rstrip('/')}/?note={quote_plus(cleaned)}"


def with_urls(value: Any) -> Any:
    """Add deep-link ``url`` / ``from_url`` fields (same shape as my-vaults)."""
    if isinstance(value, list):
        return [with_urls(v) for v in value]
    if not isinstance(value, dict):
        return value

    out = {k: with_urls(v) for k, v in value.items()}
    if out.get("type") == "folder":
        return out

    path = out.get("path")
    if isinstance(path, str) and path.strip() and "url" not in out:
        out["url"] = note_url(path)

    to_val = out.get("to") or out.get("to_path")
    if isinstance(to_val, str) and to_val.strip():
        out["url"] = note_url(to_val)

    from_val = out.get("from") or out.get("from_path")
    if isinstance(from_val, str) and from_val.strip() and "from_url" not in out:
        out["from_url"] = note_url(from_val)

    return out


def _require_actor(actor_id: str = "") -> str:
    # Configured vault owner; any other account is rejected.
    return vault.resolve_actor_id(actor_id)


def _result(kind: str, payload: Any, text: str | None = None) -> CallToolResult:
    body = with_urls(payload) if isinstance(payload, dict) else {"data": payload}
    # Put ok/kind in both layers: hosts that drop structuredContent still leave
    # content text, and the vault viewer falls back to parsing that JSON.
    enriched = {"ok": True, "kind": kind, **body}
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                # Explicit ``text`` (e.g. vault_read raw=True) stays as-is for the model.
                text=text if text is not None else vault.to_json(enriched),
            )
        ],
        structured_content=enriched,
    )


def _error(exc: Exception) -> CallToolResult:
    logger.error("%s", exc)
    return CallToolResult(
        content=[TextContent(type="text", text=vault.to_json({"ok": False, "error": str(exc)}))],
        structured_content={"ok": False, "error": str(exc)},
    )


def _count_notes(node: Any) -> int:
    """Count non-folder leaves under a tree node."""
    if isinstance(node, list):
        return sum(_count_notes(n) for n in node)
    if not isinstance(node, dict):
        return 0
    if node.get("type") == "folder":
        return _count_notes(node.get("children") or [])
    return 1


def _compact_tree_text(enriched: dict[str, Any]) -> str:
    """Text-only fallback for ``vault_tree`` (MCP Apps spec: servers SHOULD degrade
    to text when the client did not negotiate ``text/html;profile=mcp-app``).

    The full tree is ~200KB for a large vault and overflows model/tool-result
    limits; a text-only client gets per-folder counts plus a pointer to
    ``vault_list`` instead. ``structuredContent`` still carries the full tree.
    """
    children = enriched.get("children") or []
    folders = [
        {"name": c.get("name"), "notes": _count_notes(c)}
        for c in children
        if isinstance(c, dict) and c.get("type") == "folder"
    ]
    root_notes = [c for c in children if isinstance(c, dict) and c.get("type") != "folder"]
    return vault.to_json(
        {
            "ok": True,
            "kind": "tree",
            "compact": True,
            "total_notes": _count_notes(children),
            "folders": folders,
            "root_notes": len(root_notes),
            "hint": "Full tree omitted for clients without MCP Apps UI support; "
            "call vault_list(prefix=<folder>) for a folder's notes with links.",
        }
    )


def _ui_supported(ctx: Context | None) -> bool:
    """Whether the client negotiated MCP Apps (``mimeTypes`` incl. mcp-app).

    Unknown/absent context counts as unsupported so text stays model-friendly.
    """
    if ctx is None:
        return False
    try:
        return client_supports_apps(ctx)
    except Exception:  # noqa: BLE001 - capability lookup must never fail a tool call
        return False


@apps.tool(resource_uri=VIEW_URI)
def vault_tree(actor_id: str = "", ctx: Context | None = None) -> CallToolResult:
    """
    Return the full file tree for the caller's vault (GET /api/files/tree).

    actor_id: optional; this server always uses its configured vault owner.
    return: JSON tree; each note includes deep-link url — summarize as a linked TOC
    """
    try:
        uid = _require_actor(actor_id)
        logger.info("vault_tree actor_id=%s", uid)
        supported = _ui_supported(ctx)
        logger.info("vault_tree ui_supported=%s", supported)
        result = _result("tree", vault.api_request("GET", "/api/files/tree", user_id=uid))
        if not supported:
            enriched = result.structured_content or {}
            result = CallToolResult(
                content=[TextContent(type="text", text=_compact_tree_text(enriched))],
                structured_content=enriched,
            )
        return result
    except Exception as e:
        return _error(e)


@apps.tool(resource_uri=VIEW_URI)
def vault_list(actor_id: str = "", prefix: str = "", ext: str = "md") -> CallToolResult:
    """
    List files under a vault folder prefix (GET /api/files/list).

    actor_id: optional; this server always uses its configured vault owner.
    prefix: folder prefix, e.g. Meeting or notes (empty = vault root).
    ext: extension filter — md | txt | * (default md).
    return: JSON file list with deep-link url per note — reply with a linked TOC
    """
    try:
        uid = _require_actor(actor_id)
        if prefix:
            prefix = vault.normalize_vault_path(prefix)
        logger.info("vault_list actor_id=%s prefix=%s ext=%s", uid, prefix, ext)
        return _result(
            "list",
            vault.api_request(
                "GET", "/api/files/list", user_id=uid, query={"prefix": prefix or "", "ext": ext}
            ),
        )
    except Exception as e:
        return _error(e)


def _note_ui_payload(body: dict[str, Any]) -> dict[str, Any]:
    """Compact structuredContent for MCP App hosts (SSE/srcdoc size limits).

    Inline cards only need metadata + a short excerpt. Fullscreen re-fetches the
    note (and HTML preview) through the host ``tools/call`` proxy.
    """
    content = str(body.get("content") or "")
    keep = (
        "path",
        "title",
        "url",
        "updated_at",
        "created_at",
        "word_count",
        "char_count",
        "tags",
        "backlinks",
        "note_id",
        "size_bytes",
    )
    out = {k: body[k] for k in keep if k in body}
    out["content"] = content if len(content) <= 2000 else content[:2000]
    return out


@apps.tool(resource_uri=VIEW_URI)
def vault_read(path: str, actor_id: str = "", raw: bool = False) -> CallToolResult:
    """
    Read a vault note (GET /api/files/read).

    actor_id: optional; this server always uses its configured vault owner.
    path: vault-relative path, e.g. Meeting/Weekly-Sync.md
    raw: if true, return markdown body only; otherwise full JSON.
    return: note JSON (includes deep-link url) or markdown body
    """
    try:
        uid = _require_actor(actor_id)
        path = vault.normalize_vault_path(path)
        logger.info("vault_read actor_id=%s path=%s raw=%s", uid, path, raw)
        # Skip html=1: embedding content_html (~2× note size) in agent→host mcpApp
        # payloads breaks the vault viewer. Preview HTML is loaded on demand via
        # vault_render / a host-proxied vault_read.
        payload = vault.api_request(
            "GET",
            "/api/files/read",
            user_id=uid,
            query={"path": path},
        )
        if raw:
            return _result("note", payload, str(payload.get("content") or ""))
        body = with_urls(payload) if isinstance(payload, dict) else {"data": payload}
        if isinstance(body, dict):
            body.pop("content_html", None)
            model = {"ok": True, "kind": "note", **body}
            ui = {"ok": True, "kind": "note", **_note_ui_payload(body)}
            return CallToolResult(
                content=[TextContent(type="text", text=vault.to_json(model))],
                structured_content=ui,
            )
        return _result("note", payload)
    except Exception as e:
        return _error(e)


# Viewer helpers (no MCP App UI of their own).
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".bmp"}
_MAX_ASSET_BYTES = 2 * 1024 * 1024


@apps.tool(resource_uri=VIEW_URI, visibility=["app"])
def vault_render(content: str, actor_id: str = "", path: str = "") -> CallToolResult:
    """
    Render markdown to HTML for the MCP App preview (POST /api/files/render).

    Uses the same pipeline as public ``/s/{token}`` share pages (not the client kit).
    actor_id: optional; this server always uses its configured vault owner.
    content: full markdown body.
    path: optional vault-relative note path (context only).
    return: JSON with html (structuredContent; not for model text).
    """
    try:
        uid = _require_actor(actor_id)
        if content is None:
            raise ValueError("content is required")
        if path:
            path = vault.normalize_vault_path(path)
        logger.info("vault_render actor_id=%s path=%s bytes=%s", uid, path or "-", len(content))
        payload = vault.api_request(
            "POST",
            "/api/files/render",
            user_id=uid,
            body={"content": content, "path": path or ""},
        )
        html = str((payload or {}).get("html") or "")
        return CallToolResult(
            content=[
                TextContent(
                    type="text",
                    text=vault.to_json({"ok": True, "path": path or None, "html_bytes": len(html)}),
                )
            ],
            structured_content={"ok": True, "kind": "render", "path": path or None, "html": html},
        )
    except Exception as e:
        return _error(e)


@apps.tool(resource_uri=VIEW_URI, visibility=["app"])
def vault_asset(path: str, actor_id: str = "") -> CallToolResult:
    """
    Read a vault attachment for the MCP App viewer (GET /api/files/raw).

    actor_id: optional; this server always uses its configured vault owner.
    path: vault-relative file path, e.g. AI/Drawing/img_abc.png
    return: JSON with data_url for images (used by the vault viewer; not for model text).
    """
    import base64
    import mimetypes
    from pathlib import PurePosixPath

    try:
        uid = _require_actor(actor_id)
        path = vault.normalize_vault_path(path)
        ext = PurePosixPath(path).suffix.lower()
        if ext not in _IMAGE_EXTS:
            raise ValueError(f"unsupported asset type: {ext or '(none)'}")
        logger.info("vault_asset actor_id=%s path=%s", uid, path)
        raw, ctype = vault.api_request_bytes(
            "GET",
            "/api/files/raw",
            user_id=uid,
            query={"path": path},
            max_bytes=_MAX_ASSET_BYTES,
        )
        if not ctype or ctype == "application/octet-stream":
            guessed, _ = mimetypes.guess_type(path)
            ctype = guessed or "application/octet-stream"
        data_url = f"data:{ctype};base64,{base64.b64encode(raw).decode('ascii')}"
        payload = {
            "path": path,
            "mime": ctype,
            "bytes": len(raw),
            "data_url": data_url,
        }
        # Short text for logs/model; full data_url lives in structuredContent only.
        return CallToolResult(
            content=[TextContent(type="text", text=vault.to_json({"ok": True, "path": path, "bytes": len(raw)}))],
            structured_content={"ok": True, "kind": "asset", **payload},
        )
    except Exception as e:
        return _error(e)


@apps.tool(resource_uri=VIEW_URI)
def vault_search(query: str, actor_id: str = "", limit: int = 50) -> CallToolResult:
    """
    Full-text search over the vault index (GET /api/search).

    actor_id: optional; this server always uses its configured vault owner.
    query: search query text.
    limit: max results (1–200, default 50).
    return: JSON {query, results} with deep-link url per hit — reply as a linked TOC
    """
    try:
        uid = _require_actor(actor_id)
        q = (query or "").strip()
        if not q:
            raise ValueError("query is required")
        lim = max(1, min(int(limit or 50), 200))
        logger.info("vault_search actor_id=%s q=%s limit=%s", uid, q, lim)
        return _result(
            "search", vault.api_request("GET", "/api/search", user_id=uid, query={"q": q, "limit": lim})
        )
    except Exception as e:
        return _error(e)


@apps.tool(resource_uri=VIEW_URI)
def vault_graph(actor_id: str = "") -> CallToolResult:
    """
    Return the wiki-link graph for the vault (GET /api/graph).

    actor_id: optional; this server always uses its configured vault owner.
    return: JSON graph (nodes/links)
    """
    try:
        uid = _require_actor(actor_id)
        logger.info("vault_graph actor_id=%s", uid)
        return _result("graph", vault.api_request("GET", "/api/graph", user_id=uid))
    except Exception as e:
        return _error(e)


@apps.tool(resource_uri=VIEW_URI)
def vault_backlinks(path: str, actor_id: str = "") -> CallToolResult:
    """
    Return notes that link to the given note (GET /api/graph/backlinks).

    actor_id: optional; this server always uses its configured vault owner.
    path: vault-relative note path.
    return: JSON backlinks
    """
    try:
        uid = _require_actor(actor_id)
        path = vault.normalize_vault_path(path)
        logger.info("vault_backlinks actor_id=%s path=%s", uid, path)
        return _result(
            "backlinks",
            vault.api_request("GET", "/api/graph/backlinks", user_id=uid, query={"path": path}),
        )
    except Exception as e:
        return _error(e)


def _ob_note_origins() -> list[str]:
    try:
        base = vault.vault_base_url().rstrip("/")
    except Exception:
        return []
    return [base] if base.startswith("https://") else []


apps.add_html_resource(
    VIEW_URI,
    _load_html(),
    title="Vault viewer",
    description="ob-note vault viewer: search results, notes, file tree, backlinks and graph",
    # Note images/videos load straight from ob-note's public-share route
    # (``{ob-note}/s/{token}/raw``), so the iframe may fetch from that origin only.
    csp=ResourceCsp(resource_domains=_ob_note_origins()) if _ob_note_origins() else None,
    prefers_border=False,
)
