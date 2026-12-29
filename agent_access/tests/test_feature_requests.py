"""Tests for feature requests (A26).

A feature request is a proposed change of kind ``feature_request``: the agent
sends free text, nothing on the site changes, and a club admin marks it
handled or closed in the review queue.
"""

import pytest
from django.test import RequestFactory
from django.urls import reverse

from agent_access.approvals import pending_changes
from agent_access.change_kinds import get as get_kind
from agent_access.mcp.limits import DEFAULT_LIST_LIMIT
from agent_access.models import ProposedChange, ProposedItem, TokenAuditLog
from agent_access.services.changes import approve as approve_change
from agent_access.services.pending import pending_count
from agent_access.tests.conftest import H
from downtime.models import DowntimeAction
from items.models import Item
from shops.models import Shop

pytestmark = [pytest.mark.django_db]


def propose(mcp_raw, secret, **arguments):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "propose_feature_request", "arguments": arguments},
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


def site_counts():
    return {
        "item": Item.objects.count(),
        "shop": Shop.objects.count(),
        "action": DowntimeAction.objects.count(),
        "proposed_item": ProposedItem.objects.count(),
    }


# ---------------------------------------------------------------------------
# propose_feature_request
# ---------------------------------------------------------------------------


def test_propose_creates_pending_request(mcp_raw, gm_connection):
    """Proposing creates a pending row, before == {}, and no site data changes."""
    conn, secret = gm_connection
    before = site_counts()
    result = propose(mcp_raw, secret, text="Add a print button.", note="please")
    assert not result.get("isError"), result
    data = result["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == "feature_request"
    assert data["status"] == "pending"
    assert data["payload"]["text"] == "Add a print button."
    assert data["payload"]["related_tool"] == ""
    assert data["before"] == {}
    assert data["applied"] == {}
    assert data["note"] == "please"

    change = ProposedChange.objects.get(pk=data["proposed_change_id"])
    assert change.before == {}
    assert change.connection == conn
    assert change.club == conn.club

    # No site data changed.
    assert site_counts() == before


def test_same_pending_text_returns_existing(mcp_raw, gm_connection):
    """Repeating the same pending text returns the existing request."""
    _, secret = gm_connection
    first = propose(mcp_raw, secret, text="Add a print button.")
    second = propose(mcp_raw, secret, text="Add a print button.")
    assert not first.get("isError") and not second.get("isError")
    assert first["structuredContent"]["created"] is True
    assert second["structuredContent"]["created"] is False
    assert (
        second["structuredContent"]["proposed_change_id"]
        == first["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.filter(kind="feature_request").count() == 1


def test_same_idempotency_key_returns_existing(mcp_raw, gm_connection):
    """Repeating the same idempotency key returns the same row, once."""
    _, secret = gm_connection
    first = propose(mcp_raw, secret, text="One", idempotency_key="k1")
    second = propose(mcp_raw, secret, text="Two", idempotency_key="k1")
    assert not first.get("isError") and not second.get("isError")
    assert first["structuredContent"]["created"] is True
    assert second["structuredContent"]["created"] is False
    assert (
        second["structuredContent"]["proposed_change_id"]
        == first["structuredContent"]["proposed_change_id"]
    )
    assert second["structuredContent"]["payload"]["text"] == "One"
    assert ProposedChange.objects.filter(kind="feature_request").count() == 1


def test_propose_with_related_links(mcp_raw, gm_connection, club):
    """related_change_id and related_tool are stored as given."""
    _, secret = gm_connection
    other = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="shop_create",
        payload={"name": "Related"},
        status=ProposedChange.Status.PENDING,
    )
    result = propose(
        mcp_raw,
        secret,
        text="Please look at this too.",
        related_change_id=other.pk,
        related_tool="propose_shop",
    )
    assert not result.get("isError"), result
    payload = result["structuredContent"]["payload"]
    assert payload["related_change_id"] == other.pk
    assert payload["related_tool"] == "propose_shop"


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def test_propose_validation_errors(mcp_raw, gm_connection, club, other_club_gm_connection):
    """Empty text, over-limit text, bad related_change_id, long related_tool refused."""
    _, secret = gm_connection

    # Empty text
    result = propose(mcp_raw, secret, text="   ")
    assert result.get("isError")
    assert "text is required" in result["content"][0]["text"].lower()

    # Text over limit
    result = propose(mcp_raw, secret, text="x" * 5001)
    assert result.get("isError")
    assert "text must be at most 5000 characters" in result["content"][0]["text"]

    # related_tool over limit
    result = propose(mcp_raw, secret, text="t", related_tool="x" * 101)
    assert result.get("isError")
    assert "related_tool must be at most 100 characters" in result["content"][0]["text"]

    # Unknown related_change_id
    result = propose(mcp_raw, secret, text="t", related_change_id=999999)
    assert result.get("isError")
    assert "no proposal with id 999999 in this club" in result["content"][0]["text"].lower()

    # related_change_id from another club
    conn_b, secret_b = other_club_gm_connection
    other = ProposedChange.objects.create(
        club=conn_b.club,
        connection=conn_b,
        kind="shop_create",
        payload={"name": "Other"},
        status=ProposedChange.Status.PENDING,
    )
    result = propose(mcp_raw, secret, text="t", related_change_id=other.pk)
    assert result.get("isError")
    assert "in this club" in result["content"][0]["text"].lower()


def test_validate_unknown_key_refused(club):
    """The kind refuses unknown payload keys."""
    kind = get_kind("feature_request")
    try:
        kind.validate(club, {"text": "t", "bogus": 1})
    except Exception as exc:
        assert "Unknown fields" in str(exc)
        assert "bogus" in str(exc)
        return
    raise AssertionError("validate did not refuse unknown keys")


# ---------------------------------------------------------------------------
# Pending cap
# ---------------------------------------------------------------------------


def test_pending_cap(mcp_raw, gm_connection, other_club_gm_connection):
    """The 21st pending request is refused; another connection is unaffected."""
    _, secret = gm_connection
    _, secret2 = other_club_gm_connection

    for i in range(20):
        result = propose(mcp_raw, secret, text=f"Request {i}")
        assert not result.get("isError"), result
        assert result["structuredContent"]["created"] is True

    assert pending_count(gm_connection[0], "feature_request") == 20

    result = propose(mcp_raw, secret, text="Request 21")
    assert result.get("isError")
    assert "at most 20 pending feature request" in result["content"][0]["text"].lower()

    # Another connection is unaffected.
    result = propose(mcp_raw, secret2, text="Request 21 from elsewhere")
    assert not result.get("isError"), result
    assert result["structuredContent"]["created"] is True


def test_approved_requests_do_not_count_toward_cap(mcp_raw, gm_connection, club, club_admin):
    """Approved requests do not count toward the cap."""
    _, secret = gm_connection
    for i in range(20):
        result = propose(mcp_raw, secret, text=f"Request {i}")
        assert result["structuredContent"]["created"] is True

    # Approve all 20 via the service.
    changes = ProposedChange.objects.for_club(club).filter(
        kind="feature_request", status=ProposedChange.Status.PENDING
    )
    for change in changes:
        approve_change(change, club_admin)

    assert pending_count(gm_connection[0], "feature_request") == 0

    # A 21st request is now allowed.
    result = propose(mcp_raw, secret, text="Request 21")
    assert not result.get("isError"), result
    assert result["structuredContent"]["created"] is True


# ---------------------------------------------------------------------------
# search_site_features
# ---------------------------------------------------------------------------


def test_search_finds_story_and_tool(mcp_raw, gm_connection):
    """Search finds a shipped story and a registered MCP tool."""
    _, secret = gm_connection

    result = search(mcp_raw, secret, query="feature request")
    assert not result.get("isError"), result
    rows = result["structuredContent"]["results"]
    story = next(
        (row for row in rows if row["kind"] == "story" and row["id"] == "A26"),
        None,
    )
    assert story is not None
    assert "Agents ask for site features" in story["title"]

    result = search(mcp_raw, secret, query="propose_downtime_action")
    assert not result.get("isError"), result
    rows = result["structuredContent"]["results"]
    assert any(row["kind"] == "tool" and row["id"] == "propose_downtime_action" for row in rows)


def test_search_kind_filter(mcp_raw, gm_connection):
    """kind filter restricts results to stories or tools."""
    _, secret = gm_connection

    result = search(mcp_raw, secret, kind="tool")
    assert not result.get("isError"), result
    assert all(row["kind"] == "tool" for row in result["structuredContent"]["results"])

    result = search(mcp_raw, secret, kind="story")
    assert not result.get("isError"), result
    assert all(row["kind"] == "story" for row in result["structuredContent"]["results"])

    result = search(mcp_raw, secret, kind="bogus")
    assert result.get("isError")
    assert 'kind must be "story" or "tool"' in result["content"][0]["text"]


def test_search_empty_query_lists_stories(mcp_raw, gm_connection):
    """An empty query lists everything (clamped to the default limit)."""
    _, secret = gm_connection
    result = search(mcp_raw, secret)
    assert not result.get("isError"), result
    rows = result["structuredContent"]["results"]
    assert len(rows) == DEFAULT_LIST_LIMIT
    assert all(row["kind"] == "story" for row in rows[:DEFAULT_LIST_LIMIT])

    # Tools are listed when filtered by kind.
    result = search(mcp_raw, secret, kind="tool")
    assert not result.get("isError"), result
    assert any(row["kind"] == "tool" for row in result["structuredContent"]["results"])


def test_search_no_match_returns_empty(mcp_raw, gm_connection):
    """No match returns an empty list."""
    _, secret = gm_connection
    result = search(mcp_raw, secret, query="zzzqqqnope")
    assert not result.get("isError"), result
    assert result["structuredContent"]["results"] == []


def test_search_limit_clamped(mcp_raw, gm_connection):
    """Limit is clamped to 1..MAX_LIMIT."""
    _, secret = gm_connection
    result = search(mcp_raw, secret, limit=2)
    assert not result.get("isError"), result
    assert len(result["structuredContent"]["results"]) == 2
    assert result["structuredContent"]["limit"] == 2


# ---------------------------------------------------------------------------
# Admin queue: list, detail, approve, reject, undo
# ---------------------------------------------------------------------------


def test_request_shows_in_admin_queue(mcp_raw, gm_connection, club_admin, club, login, game_master):
    """The request is in the admin /changes/ list and the pending count."""
    _, secret = gm_connection
    result = propose(mcp_raw, secret, text="Add a print button.")
    change_id = result["structuredContent"]["proposed_change_id"]

    client = login(club_admin)
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    assert b"feature_request" in response.content

    # The pending_changes dropdown provider counts it.
    factory = RequestFactory()
    request = factory.get("/")
    request.user = club_admin
    request.club = club
    request.membership = club_admin.memberships.filter(club=club).first()
    label, count, provider_url = pending_changes(request)
    assert count == 1
    assert provider_url == url

    client = login(game_master)
    # GMs can open their queue, but only admins can review feature requests.
    response = client.get(url)
    assert response.status_code == 200
    assert response.context["changes"] == []
    assert pending_changes(response.wsgi_request)[1] == 0

    detail_url = reverse("agent_access:change_detail", args=[club.slug, change_id])
    assert client.get(detail_url).status_code == 200  # the GM proposed it: read only
    assert b"change_approve" not in client.get(detail_url).content


def test_admin_approve_reject_undo(mcp_raw, gm_connection, club_admin, club, login):
    """Admin can mark handled (approve) or closed (reject); undo of approved works."""
    _, secret = gm_connection
    propose(mcp_raw, secret, text="Add a print button.", note="please")
    propose(mcp_raw, secret, text="Add a second button.", note="no")

    changes = list(
        ProposedChange.objects.for_club(club)
        .filter(kind="feature_request", status=ProposedChange.Status.PENDING)
        .order_by("created")
    )
    assert len(changes) == 2

    before = site_counts()

    # Audit after propose: PROPOSE then FEATURE_REQUEST per request.
    logs = TokenAuditLog.objects.filter(connection=gm_connection[0])
    assert logs.filter(action=TokenAuditLog.Action.PROPOSE).count() == 2
    assert logs.filter(action=TokenAuditLog.Action.FEATURE_REQUEST).count() == 2

    client = login(club_admin)

    # Approve the first: handled, applied == {"handled": True}, no target.
    change = changes[0]
    response = client.post(
        reverse("agent_access:change_approve", args=[club.slug, change.pk]),
        {"revision": change.revision},
    )
    assert response.status_code == 302
    change.refresh_from_db()
    assert change.status == "approved"
    assert change.applied == {"handled": True}
    assert change.target is None
    assert change.approved_by == club_admin
    assert site_counts() == before  # no site data changed
    assert (
        TokenAuditLog.objects.filter(
            connection=change.connection, action=TokenAuditLog.Action.APPROVE
        ).count()
        == 1
    )

    # Undo the approved one: reversed, touches nothing.
    response = client.post(reverse("agent_access:change_undo", args=[club.slug, change.pk]))
    assert response.status_code == 302
    change.refresh_from_db()
    assert change.status == "reversed"
    assert change.applied == {"handled": True}
    assert (
        TokenAuditLog.objects.filter(
            connection=change.connection, action=TokenAuditLog.Action.UNDO
        ).count()
        == 1
    )

    # Reject the second: closed.
    change = changes[1]
    response = client.post(reverse("agent_access:change_reject", args=[club.slug, change.pk]))
    assert response.status_code == 302
    change.refresh_from_db()
    assert change.status == "rejected"
    assert change.applied == {}
    assert (
        TokenAuditLog.objects.filter(
            connection=change.connection, action=TokenAuditLog.Action.REJECT
        ).count()
        == 1
    )


def test_game_master_cannot_decide(mcp_raw, gm_connection, club_admin, club, login, game_master):
    """A game master gets 403 on approve, reject and undo."""
    _, secret = gm_connection
    result = propose(mcp_raw, secret, text="Add a print button.")
    change_id = result["structuredContent"]["proposed_change_id"]

    client = login(game_master)
    assert (
        client.post(reverse("agent_access:change_approve", args=[club.slug, change_id])).status_code
        == 403
    )
    assert (
        client.post(reverse("agent_access:change_reject", args=[club.slug, change_id])).status_code
        == 403
    )
    assert (
        client.post(reverse("agent_access:change_undo", args=[club.slug, change_id])).status_code
        == 403
    )


def test_search_is_read_only(mcp_raw, gm_connection):
    """search_site_features needs no club data and writes no audit of its own."""
    _, secret = gm_connection
    before = TokenAuditLog.objects.filter(action=TokenAuditLog.Action.FEATURE_REQUEST).count()
    result = search(mcp_raw, secret, query="feature request")
    assert not result.get("isError"), result
    assert (
        TokenAuditLog.objects.filter(action=TokenAuditLog.Action.FEATURE_REQUEST).count() == before
    )
