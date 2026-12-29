"""Unit tests: KMS-signed token and fixed vault owner."""

import base64
import json
import re
from pathlib import Path

import pytest

import vault_client as vault

OWNER = "owner@example.com"


class FakeKms:
    calls = 0

    def sign(self, **_):
        self.calls += 1
        r, s = b"\x00" + b"\xff" * 32, b"\x01" * 31
        body = bytes([2, len(r)]) + r + bytes([2, len(s)]) + s
        return {"Signature": bytes([0x30, len(body)]) + body}


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("VAULT_USER_ID", OWNER)
    monkeypatch.setenv("VAULT_SIGNING_KEY_ID", "alias/test")
    monkeypatch.setattr(vault, "_kms", FakeKms())
    monkeypatch.setattr(vault, "_token_cache", ("", 0))


def _dec(part):
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def test_owner_is_fixed():
    assert vault.resolve_actor_id("") == OWNER
    assert vault.resolve_actor_id("Owner@Example.com") == OWNER
    with pytest.raises(PermissionError):
        vault.resolve_actor_id("other@example.com")


def test_missing_owner_fails_closed(monkeypatch):
    monkeypatch.delenv("VAULT_USER_ID")
    with pytest.raises(RuntimeError):
        vault.resolve_actor_id(OWNER)


def test_token_shape_and_cache():
    header = vault._auth_headers(OWNER)["Authorization"]
    assert header == vault._auth_headers(OWNER)["Authorization"] and vault._kms.calls == 1
    scheme, token = header.split(" ")
    _, claims, sig = (_dec(p) for p in token.split("."))
    assert scheme == "VaultService"
    assert json.loads(claims)["sub"] == OWNER
    assert sig == b"\xff" * 32 + b"\x00" + b"\x01" * 31
    assert "Authorization" not in vault._auth_headers(OWNER, require_auth=False)


def test_all_tool_routes_allowed_by_server():
    here = Path(__file__).parent
    server = here.parents[3] / "ob-note" / "application" / "mcp_service_auth.py"
    if not server.is_file():
        pytest.skip("ob-note checkout not found")
    pattern = r'"?(GET|PUT|POST)"?,\s*"(/api/[a-z/]+)"'
    used = set()
    for name in ("vault_apps.py", "mcp_server_ob_note.py"):
        used |= set(re.findall(pattern, (here / name).read_text()))
    used = (used - {("GET", "/api/health")}) | {("POST", "/api/files/upload")}
    assert used == set(re.findall(pattern, server.read_text()))
