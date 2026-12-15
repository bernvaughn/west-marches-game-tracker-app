"""Tests for report_to_site_admins (A34).

The tool writes a SiteFeedback record with source="agent", shares the form's
rate limit and text limit, and returns created: false for duplicate open text.
"""

import pytest
from django.test import override_settings
from django.urls import reverse

from accounts.models import SiteFeedback
from agent_access.models import TokenAuditLog
from agent_access.tests.conftest import H

_RATELIMIT_CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "agent-site-feedback-tool-tests",
    }
}


@pytest.fixture(autouse=True)
def _empty_ratelimit_store():
    """Empty this file's private rate-limit store after each test.

    An unnamed LocMemCache shares one process-wide store, so counters left at the
    limit would reach the next test on the same worker (user pks are reused).
    """
    yield
    with override_settings(CACHES=_RATELIMIT_CACHES):
        from django.core.cache import cache

        cache.clear()


pytestmark = [pytest.mark.django_db]


def call_tool(mcp_raw, secret, **arguments):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "report_to_site_admins", "arguments": arguments},
    }
    return mcp_raw(secret, body, headers=H).json()["result"]


def search(mcp_raw, secret, **arguments):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "search_site_features", "arguments": arguments},
    }
    return mcp_raw(secret, body, headers=H).json()["result"]


def propose(mcp_raw, secret, **arguments):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "propose_feature_request", "arguments": arguments},
    }
    return mcp_raw(secret, body, headers=H).json()["result"]


# ---------------------------------------------------------------------------
# Basic creation
# ---------------------------------------------------------------------------


def test_report_creates_site_feedback_with_source_agent(mcp_raw, gm_connection):
    """Creates a SiteFeedback with user, club, kind, source=agent, empty page_url."""
    _, secret = gm_connection
    result = call_tool(
        mcp_raw, secret, kind="bug", text="The map crashes.", related_tool="propose_shop"
    )
    assert not result.get("isError"), result
    data = result["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == "bug"
    assert data["status"] == "open"
    assert data["source"] == "agent"
    assert "Tool: propose_shop" in data["body"]
    assert "The map crashes." in data["body"]

    feedback = SiteFeedback.objects.get(pk=data["site_feedback_id"])
    assert feedback.user == gm_connection[0].user
    assert feedback.club == gm_connection[0].club
    assert feedback.kind == "bug"
    assert feedback.source == "agent"
    assert feedback.page_url == ""
    assert feedback.body == "Tool: propose_shop\nThe map crashes."


def test_report_feature_kind(mcp_raw, gm_connection):
    """kind=feature works."""
    _, secret = gm_connection
    result = call_tool(mcp_raw, secret, kind="feature", text="Add dark mode.")
    assert not result.get("isError"), result
    assert result["structuredContent"]["kind"] == "feature"
    feedback = SiteFeedback.objects.get()
    assert feedback.kind == "feature"


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def test_report_bad_kind_refused(mcp_raw, gm_connection):
    """Invalid kind is refused with a list of valid kinds."""
    _, secret = gm_connection
    result = call_tool(mcp_raw, secret, kind="evil", text="x")
    assert result.get("isError")
    assert "kind must be one of" in result["content"][0]["text"]
    assert "bug" in result["content"][0]["text"]
    assert "feature" in result["content"][0]["text"]


def test_report_empty_text_refused(mcp_raw, gm_connection):
    """Empty text is refused."""
    _, secret = gm_connection
    for text in ("", "   "):
        result = call_tool(mcp_raw, secret, kind="bug", text=text)
        assert result.get("isError"), f"text={text!r}"
        assert "text is required" in result["content"][0]["text"].lower()


def test_report_text_length_limit(mcp_raw, gm_connection):
    """2000 chars ok, 2001 refused (form's limit)."""
    _, secret = gm_connection
    # 2000 ok
    result = call_tool(mcp_raw, secret, kind="bug", text="x" * 2000)
    assert not result.get("isError"), result
    # 2001 refused
    result = call_tool(mcp_raw, secret, kind="bug", text="x" * 2001)
    assert result.get("isError")
    assert "2000" in result["content"][0]["text"]


def test_report_related_tool_length_limit(mcp_raw, gm_connection):
    """related_tool max 100 chars."""
    _, secret = gm_connection
    result = call_tool(mcp_raw, secret, kind="bug", text="x", related_tool="x" * 101)
    assert result.get("isError")
    assert "related_tool must be at most 100 characters" in result["content"][0]["text"]


def test_report_idempotency_key_length_limit(mcp_raw, gm_connection):
    """idempotency_key max 200 chars."""
    _, secret = gm_connection
    result = call_tool(mcp_raw, secret, kind="bug", text="x", idempotency_key="x" * 201)
    assert result.get("isError")
    assert "idempotency_key must be at most 200 characters" in result["content"][0]["text"]


# ---------------------------------------------------------------------------
# Rate limit (shared with form)
# ---------------------------------------------------------------------------


def test_report_rate_limit_shared_with_form(mcp_raw, gm_connection, club, player, login):
    """5 form posts + 5 tool calls = 10, the 11th of either fails, both directions.

    Uses the same user (player) for both form and tool calls by creating
    a connection for that user.
    """
    with override_settings(CACHES=_RATELIMIT_CACHES):
        # Clear cache
        from django.core.cache import cache

        cache.clear()

        # Create a connection for the player user
        from agent_access.models import AgentConnection

        AgentConnection.objects.create(
            user=player,
            club=club,
            label="Test player connection",
            kind=AgentConnection.Kind.TOKEN,
        )

        # For this test, we'll use the gm_connection for tool calls but log in
        # as the gm_connection's user for form posts too.
        from django.test import Client

        gm_user = gm_connection[0].user
        client = Client()
        client.force_login(gm_user)
        _, secret = gm_connection

        # 5 form posts (as gm_user)
        for i in range(5):
            r = client.post(
                reverse("feedback_new"),
                {"kind": "bug", "body": f"Form report {i}"},
            )
            assert r.status_code == 302, f"Form {i}: {r.status_code}"

        # 5 tool calls (as gm_user via gm_connection)
        for i in range(5):
            result = call_tool(mcp_raw, secret, kind="bug", text=f"Tool report {i}")
            assert not result.get("isError"), f"Tool {i}: {result}"
            assert result["structuredContent"]["created"] is True

        # 11th call (form) should fail
        r = client.post(
            reverse("feedback_new"),
            {"kind": "bug", "body": "Form report 11"},
        )
        assert r.status_code == 429, f"11th form: {r.status_code}"

        # 11th call (tool) should also fail (cache is shared)
        result = call_tool(mcp_raw, secret, kind="bug", text="Tool report 11")
        assert result.get("isError")
        assert "Too many reports" in result["content"][0]["text"]


def test_tool_ratelimit_alone(mcp_raw, gm_connection):
    """Test that the tool's rate limit works alone."""
    with override_settings(CACHES=_RATELIMIT_CACHES):
        _, secret = gm_connection

        # Clear cache
        from django.core.cache import cache

        cache.clear()

        # 10 tool calls should succeed
        for i in range(10):
            result = call_tool(mcp_raw, secret, kind="bug", text=f"Tool report {i}")
            assert not result.get("isError"), f"Call {i}: {result}"
            assert result["structuredContent"]["created"] is True

        # 11th should fail
        result = call_tool(mcp_raw, secret, kind="bug", text="Tool report 11")
        assert result.get("isError")
        assert "Too many reports" in result["content"][0]["text"]


# ---------------------------------------------------------------------------
# Deduplication
# ---------------------------------------------------------------------------


def test_report_same_open_text_returns_existing_created_false(mcp_raw, gm_connection):
    """Repeating the same open text returns the existing report with created: false."""
    _, secret = gm_connection
    first = call_tool(
        mcp_raw, secret, kind="bug", text="The map crashes.", related_tool="propose_shop"
    )
    assert not first.get("isError")
    assert first["structuredContent"]["created"] is True

    second = call_tool(
        mcp_raw, secret, kind="bug", text="The map crashes.", related_tool="propose_shop"
    )
    assert not second.get("isError")
    assert second["structuredContent"]["created"] is False
    assert (
        second["structuredContent"]["site_feedback_id"]
        == first["structuredContent"]["site_feedback_id"]
    )

    # No extra row created
    assert SiteFeedback.objects.filter(user=gm_connection[0].user).count() == 1

    # Rate limit budget not spent twice - we'd need a separate test to prove
    # but the dedupe happens before rate limit check


def test_report_same_text_case_insensitive(mcp_raw, gm_connection):
    """Repeat match is case-insensitive."""
    _, secret = gm_connection
    first = call_tool(mcp_raw, secret, kind="bug", text="The Map Crashes.")
    second = call_tool(mcp_raw, secret, kind="bug", text="the map crashes.")
    assert not first.get("isError") and not second.get("isError")
    assert second["structuredContent"]["created"] is False
    assert (
        second["structuredContent"]["site_feedback_id"]
        == first["structuredContent"]["site_feedback_id"]
    )


def test_report_reopened_after_handled_creates_new(mcp_raw, gm_connection):
    """Text reopened after handled creates a new row."""
    _, secret = gm_connection
    first = call_tool(mcp_raw, secret, kind="bug", text="The map crashes.")
    assert first["structuredContent"]["created"] is True
    feedback = SiteFeedback.objects.get(pk=first["structuredContent"]["site_feedback_id"])
    feedback.status = "handled"
    feedback.save()

    second = call_tool(mcp_raw, secret, kind="bug", text="The map crashes.")
    assert second["structuredContent"]["created"] is True
    assert (
        second["structuredContent"]["site_feedback_id"]
        != first["structuredContent"]["site_feedback_id"]
    )
    assert SiteFeedback.objects.filter(user=gm_connection[0].user).count() == 2


def test_report_same_idempotency_key_returns_existing(mcp_raw, gm_connection):
    """Repeating the same idempotency key returns the existing report with created: false."""
    _, secret = gm_connection
    first = call_tool(mcp_raw, secret, kind="bug", text="First report", idempotency_key="key1")
    assert first["structuredContent"]["created"] is True

    second = call_tool(mcp_raw, secret, kind="bug", text="Different text", idempotency_key="key1")
    assert second["structuredContent"]["created"] is False
    assert (
        second["structuredContent"]["site_feedback_id"]
        == first["structuredContent"]["site_feedback_id"]
    )
    assert second["structuredContent"]["body"] == first["structuredContent"]["body"]

    assert SiteFeedback.objects.filter(user=gm_connection[0].user).count() == 1


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------


def test_report_writes_audit_log(mcp_raw, gm_connection):
    """An audit log entry is written with the right metadata."""
    _, secret = gm_connection
    result = call_tool(
        mcp_raw,
        secret,
        kind="bug",
        text="Audit test",
        related_tool="propose_shop",
        idempotency_key="audit-key",
    )
    assert not result.get("isError")

    # Check that an audit log entry was created for this report
    audit = TokenAuditLog.objects.filter(
        connection=gm_connection[0],
        metadata__site_feedback_id=result["structuredContent"]["site_feedback_id"],
    ).latest("timestamp")
    assert audit.action == TokenAuditLog.Action.FEATURE_REQUEST
    assert audit.metadata["site_feedback_id"] == result["structuredContent"]["site_feedback_id"]
    assert audit.metadata["report_kind"] == "bug"
    assert audit.metadata["related_tool"] == "propose_shop"
    assert audit.metadata["idempotency_key"] == "audit-key"
    expected = f"accounts.sitefeedback:{result['structuredContent']['site_feedback_id']}"
    assert audit.metadata["target"] == expected
    assert audit.connection == gm_connection[0]


# ---------------------------------------------------------------------------
# No ProposedChange created
# ---------------------------------------------------------------------------


def test_report_does_not_create_proposed_change(mcp_raw, gm_connection):
    """The tool does not create a ProposedChange row."""
    from agent_access.models import ProposedChange

    _, secret = gm_connection
    before = ProposedChange.objects.count()
    result = call_tool(mcp_raw, secret, kind="bug", text="No proposed change")
    assert not result.get("isError")
    assert ProposedChange.objects.count() == before


# ---------------------------------------------------------------------------
# Tool is not read-only
# ---------------------------------------------------------------------------


def test_report_is_write_tool(mcp_raw, gm_connection):
    """report_to_site_admins is a write tool (not read_only)."""
    _, secret = gm_connection
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "describe_mcp", "arguments": {}},
    }
    result = mcp_raw(secret, body, headers=H).json()["result"]
    assert not result.get("isError"), result
    tools = result["structuredContent"]["tools"]
    report_tool = next(t for t in tools if t["name"] == "report_to_site_admins")
    assert report_tool["read_only"] is False


# ---------------------------------------------------------------------------
# Description routing text
# ---------------------------------------------------------------------------


def test_propose_feature_request_description_routes_to_club_admins(mcp_raw, gm_connection):
    """propose_feature_request says it goes to this club's admins with new routing rule."""
    _, secret = gm_connection
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "describe_mcp", "arguments": {}},
    }
    result = mcp_raw(secret, body, headers=H).json()["result"]
    tools = result["structuredContent"]["tools"]
    propose_tool = next(t for t in tools if t["name"] == "propose_feature_request")
    desc = propose_tool["description"]
    # Old phrasing "club features" should be gone
    assert "club features" not in desc.lower()
    # New routing rule phrases should be present
    assert "code to change" in desc
    assert "report_to_site_admins" in desc
    assert "loot, rulings, content" in desc
    assert "Cloak of Elvenkind" in desc


def test_search_site_features_description_routes(mcp_raw, gm_connection):
    """search_site_features docstring mentions routing with new rule."""
    _, secret = gm_connection
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "describe_mcp", "arguments": {}},
    }
    result = mcp_raw(secret, body, headers=H).json()["result"]
    tools = result["structuredContent"]["tools"]
    search_tool = next(t for t in tools if t["name"] == "search_site_features")
    desc = search_tool["description"]
    # Old phrasing "club features" should be gone
    assert "club features" not in desc.lower()
    # New routing rule phrases should be present
    assert "code to change" in desc
    assert "report_to_site_admins" in desc
    assert "loot, rulings, content" in desc


def test_search_site_features_result_includes_routing(mcp_raw, gm_connection):
    """search_site_features result has a routing key with the new sentence and examples."""
    _, secret = gm_connection
    result = search(mcp_raw, secret, query="feature")
    assert not result.get("isError"), result
    data = result["structuredContent"]
    assert "routing" in data
    routing = data["routing"]
    # Old phrasing "club features" should be gone
    assert "club features" not in routing.lower()
    # New routing rule phrases should be present
    assert "code to change" in routing
    assert "report_to_site_admins" in routing
    assert "loot, rulings, content" in routing
    # Examples should be present
    assert "per-option hidden flag" in routing
    assert "Cloak of Elvenkind" in routing


def test_report_to_site_admins_description_routes(mcp_raw, gm_connection):
    """report_to_site_admins docstring says not for club requests with new routing rule."""
    _, secret = gm_connection
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "describe_mcp", "arguments": {}},
    }
    result = mcp_raw(secret, body, headers=H).json()["result"]
    tools = result["structuredContent"]["tools"]
    report_tool = next(t for t in tools if t["name"] == "report_to_site_admins")
    desc = report_tool["description"]
    # Old phrasing "club features" should be gone
    assert "club features" not in desc.lower()
    # New routing rule phrases should be present
    assert "code to change" in desc
    assert "report_to_site_admins" in desc
    assert "loot, rulings, content" in desc
    # Example should be present
    assert "per-option hidden flag" in desc


def test_describe_mcp_includes_routing_rule(mcp_raw, gm_connection):
    """describe_mcp returns a routing_rule key with the rule and examples."""
    _, secret = gm_connection
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "describe_mcp", "arguments": {}},
    }
    result = mcp_raw(secret, body, headers=H).json()["result"]
    assert not result.get("isError"), result
    data = result["structuredContent"]
    assert "routing_rule" in data
    routing = data["routing_rule"]
    # Old phrasing "club features" should be gone
    assert "club features" not in routing.lower()
    # New routing rule phrases should be present
    assert "code to change" in routing
    assert "report_to_site_admins" in routing
    assert "loot, rulings, content" in routing
    # Examples should be present
    assert "per-option hidden flag" in routing
    assert "Cloak of Elvenkind" in routing
