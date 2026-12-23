"""A connector call with no answer returns a JSON-RPC error and files one report (U1017)."""

from datetime import UTC, datetime
from unittest import mock

import pytest

from accounts.models import SiteFeedback
from agent_access.site_tokens import create_site_token

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1017")]

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
ARG = "zz-secret-arg"


@pytest.fixture(autouse=True)
def _fixed_now():
    with mock.patch("accounts.error_reports.timezone.now", return_value=NOW):
        yield


@pytest.fixture
def empty(monkeypatch):
    async def fake(scope, body, srv=None):
        return []

    monkeypatch.setattr("agent_access.mcp.server._run_asgi", fake)


def call_whoami(mcp_raw, secret):
    body = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "tools/call",
        "params": {"name": "whoami", "arguments": {"x": ARG}},
    }
    return mcp_raw(secret, body)


def test_empty_reply_gets_json_error_and_one_report(empty, mcp_raw, gm_connection, club):
    response = call_whoami(mcp_raw, gm_connection[1])
    assert response.status_code == 500
    data = response.json()
    assert data["error"]["code"] == -32603
    assert data["id"] == 7
    row = SiteFeedback.objects.get(source=SiteFeedback.Source.ERROR)
    assert row.error_count == 1
    assert row.club == club
    assert "tools/call" in row.body and "whoami" in row.body
    assert gm_connection[1] not in row.body and ARG not in row.body


def test_second_empty_reply_raises_the_count(empty, mcp_raw, gm_connection):
    call_whoami(mcp_raw, gm_connection[1])
    call_whoami(mcp_raw, gm_connection[1])
    row = SiteFeedback.objects.get(source=SiteFeedback.Source.ERROR)
    assert row.error_count == 2


def test_site_connector_files_a_report_without_club(empty, mcp_raw, site_admin):
    secret = create_site_token(site_admin, "dev agent")[1]
    response = call_whoami(mcp_raw, secret)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == -32603
    row = SiteFeedback.objects.get(source=SiteFeedback.Source.ERROR)
    assert row.club is None


def test_listen_call_gets_method_not_found(mcp_raw, gm_connection):
    meta = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    body = {"jsonrpc": "2.0", "id": 3, "method": "subscriptions/listen", "params": {"_meta": meta}}
    response = mcp_raw(
        gm_connection[1],
        body,
        headers={
            "HTTP_MCP_PROTOCOL_VERSION": "2026-07-28",
            "HTTP_MCP_METHOD": "subscriptions/listen",
        },
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == -32601
    assert not SiteFeedback.objects.filter(source=SiteFeedback.Source.ERROR).exists()


def test_demo_mode_gets_the_error_and_no_report(empty, mcp_raw, gm_connection):
    # The demo middleware redirects every request in demo mode, so only the report skips.
    demo = mock.Mock(DEMO_MODE=True, APP_VERSION="1")
    with mock.patch("accounts.error_reports.settings", demo):
        response = call_whoami(mcp_raw, gm_connection[1])
    assert response.status_code == 500
    assert response.json()["error"]["code"] == -32603
    assert not SiteFeedback.objects.filter(source=SiteFeedback.Source.ERROR).exists()
