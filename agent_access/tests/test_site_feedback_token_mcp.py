"""A site feedback token reaches only the site tools over /mcp (A96, A98)."""

import json

import pytest
from asgiref.sync import async_to_sync
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

from accounts.models import SiteFeedback, User
from agent_access.mcp import server as server_module
from agent_access.mcp.server import AgentContext, server
from agent_access.mcp.site_server import SITE_TOOLS, SiteContext, site_server
from agent_access.models import SiteFeedbackTokenAudit
from agent_access.site_tokens import create_site_token, revoke_site_token
from agent_access.tests.conftest import H

pytestmark = [pytest.mark.django_db]

FIVE = {
    "whoami",
    "describe_mcp",
    "list_site_feedback",
    "get_site_feedback",
    "set_site_feedback_status",
}
CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "site-feedback-token-mcp-tests",
    }
}


@pytest.fixture(autouse=True)
def _cache():
    with override_settings(CACHES=CACHE, RATELIMIT_MCP_ATTEMPTS=100000):
        cache.clear()
        yield
        cache.clear()


@pytest.fixture
def site_token(site_admin):
    return create_site_token(site_admin, "dev agent")


def rpc(mcp_raw, secret, method, params=None):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return mcp_raw(secret, body, headers=H)


def call(mcp_raw, secret, name, **arguments):
    return rpc(mcp_raw, secret, "tools/call", {"name": name, "arguments": arguments})


def is_error(response):
    if response.status_code != 200:
        return True
    data = response.json()
    return "error" in data or data.get("result", {}).get("isError", False)


@pytest.mark.story("A98")
def test_registry_walk_site_token_reaches_only_five(mcp_raw, site_token):
    _, secret = site_token
    fb = SiteFeedback.objects.create(body="x", kind="bug")
    names = {t.name for t in async_to_sync(server.list_tools)()}
    names |= {t.name for t in async_to_sync(site_server.list_tools)()}
    assert {t.name for t in async_to_sync(site_server.list_tools)()} == FIVE
    assert SITE_TOOLS == FIVE
    for name in sorted(names):
        if name in FIVE:
            continue
        response = call(mcp_raw, secret, name)
        assert is_error(response), f"{name} must be closed to a site token"
    assert fb.pk


@pytest.mark.story("A98")
def test_tools_list_with_site_token_lists_five(mcp_raw, site_token):
    _, secret = site_token
    data = rpc(mcp_raw, secret, "tools/list").json()
    assert {t["name"] for t in data["result"]["tools"]} == FIVE


@pytest.mark.story("A98")
def test_club_token_cannot_call_feedback_tools(mcp_raw, gm_connection):
    _, secret = gm_connection
    for name, args in [
        ("list_site_feedback", {}),
        ("get_site_feedback", {"feedback_id": 1}),
        ("set_site_feedback_status", {"feedback_id": 1, "status": "closed", "note": "x"}),
    ]:
        assert is_error(call(mcp_raw, secret, name, **args))
    listed = rpc(mcp_raw, secret, "tools/list").json()["result"]["tools"]
    assert not {"list_site_feedback", "get_site_feedback"} & {t["name"] for t in listed}


@pytest.mark.story("A98")
def test_club_tool_refuses_site_context(site_token):
    token, _ = site_token
    reset = server_module._current.set(SiteContext(token=token, user=token.created_by))
    try:
        with pytest.raises(Exception, match="This token cannot call this tool"):
            async_to_sync(server.call_tool)("whoami", {})
    finally:
        server_module._current.reset(reset)


@pytest.mark.story("A98")
def test_site_tool_refuses_agent_context(gm_connection):
    connection, _ = gm_connection
    ctx = AgentContext(connection=connection, user=connection.user, club=connection.club)
    reset = server_module._current.set(ctx)
    try:
        with pytest.raises(Exception, match="This token cannot call this tool"):
            async_to_sync(site_server.call_tool)("list_site_feedback", {})
    finally:
        server_module._current.reset(reset)


@pytest.mark.story("A98")
def test_dead_tokens_get_401(mcp_raw, site_admin):
    revoked, revoked_secret = create_site_token(site_admin, "revoked")
    revoke_site_token(revoked, site_admin)
    expired, expired_secret = create_site_token(site_admin, "expired")
    expired.expires_at = timezone.now() - timezone.timedelta(days=1)
    expired.save()
    creator = User.objects.create_superuser("c@example.com", password="pw", display_name="C")
    _, demoted_secret = create_site_token(creator, "demoted")
    creator.is_superuser = False
    creator.save()
    for secret in (revoked_secret, expired_secret, demoted_secret):
        assert rpc(mcp_raw, secret, "tools/list").status_code == 401


@pytest.mark.story("A98")
def test_every_call_writes_an_audit_row(mcp_raw, site_token):
    token, secret = site_token
    call(mcp_raw, secret, "list_site_feedback")
    call(mcp_raw, secret, "propose_shop")
    rpc(mcp_raw, secret, "tools/list")
    tools = list(
        SiteFeedbackTokenAudit.objects.filter(token=token, action="call")
        .order_by("id")
        .values_list("tool", flat=True)
    )
    assert tools == ["list_site_feedback", "propose_shop", "tools/list"]


@pytest.mark.story("A98")
def test_batch_body_writes_one_row_per_message(mcp_raw, site_token):
    token, secret = site_token
    body = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "whoami"}},
    ]
    mcp_raw(secret, body, headers=H)
    rows = SiteFeedbackTokenAudit.objects.filter(token=token, action="call")
    assert sorted(rows.values_list("tool", flat=True)) == ["tools/list", "whoami"]


@pytest.mark.story("A98")
def test_whoami_and_describe_show_only_site_tools(mcp_raw, site_token):
    _, secret = site_token
    who = call(mcp_raw, secret, "whoami").json()["result"]["structuredContent"]
    assert who["kind"] == "site_feedback"
    assert set(who["tools"]) == FIVE
    assert "club" not in who and "email" not in json.dumps(who)
    desc = call(mcp_raw, secret, "describe_mcp").json()["result"]["structuredContent"]
    assert {t["name"] for t in desc["tools"]} == FIVE
    one = call(mcp_raw, secret, "describe_mcp", tool="list_site_feedback").json()
    assert one["result"]["structuredContent"]["name"] == "list_site_feedback"
    assert is_error(call(mcp_raw, secret, "describe_mcp", tool="propose_shop"))
    assert is_error(call(mcp_raw, secret, "describe_mcp", topic="characters"))


@pytest.mark.story("A98")
def test_per_tool_rate_limit(mcp_raw, site_token):
    _, secret = site_token
    from agent_access.mcp import site_server as mod

    with override_settings(RATELIMIT_MCP_ATTEMPTS=100000):
        original = dict(mod.RATE_LIMITS)
        mod.RATE_LIMITS["read"] = 2
        try:
            assert not is_error(call(mcp_raw, secret, "list_site_feedback"))
            assert not is_error(call(mcp_raw, secret, "list_site_feedback"))
            third = call(mcp_raw, secret, "list_site_feedback")
            assert is_error(third)
            assert "Too many calls" in json.dumps(third.json())
            assert not is_error(call(mcp_raw, secret, "whoami"))
        finally:
            mod.RATE_LIMITS.update(original)
