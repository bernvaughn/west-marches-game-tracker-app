"""Contract tests for bulk approve of proposed changes.

These tests cover the shared contract only: routes, permission stubs, the
BulkResult session shape, and the list view popping the result into context.
"""

import json

import pytest
from django.test import Client
from django.urls import resolve, reverse

from agent_access.services.bulk import SESSION_KEY, ApprovedRow, BulkResult, RefusedRow


def _context_value(response, key):
    """Read a template variable from a ContextList (multiple rendered templates)."""
    for ctx in response.context:
        if key in ctx:
            return ctx[key]
    return None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_bulk_confirm_route_resolves(club):
    """change_bulk_confirm resolves to its own URL and view."""
    url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    assert url == f"/c/{club.slug}/agent/proposed-changes/bulk-approve/confirm/"
    match = resolve(url)
    assert match.url_name == "change_bulk_confirm"
    assert match.func.__name__ == "change_bulk_confirm"


@pytest.mark.django_db
def test_bulk_approve_route_not_swallowed_by_pk(club):
    """bulk-approve/ is matched before <int:pk>/ and resolves to its own view."""
    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    assert url == f"/c/{club.slug}/agent/proposed-changes/bulk-approve/"
    match = resolve(url)
    assert match.url_name == "change_bulk_approve"
    assert match.func.__name__ == "change_bulk_approve"


# ---------------------------------------------------------------------------
# Permissions and methods
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_bulk_routes_admin_get_405(club_admin, club, login):
    """Club admin GET gets 405 (POST only) on both bulk routes."""
    client = login(club_admin)
    for name in ("change_bulk_confirm", "change_bulk_approve"):
        url = reverse("agent_access:" + name, args=[club.slug])
        response = client.get(url)
        assert response.status_code == 405, f"{name} GET should be 405, got {response.status_code}"


@pytest.mark.django_db
def test_bulk_routes_admin_post(club_admin, club, login):
    """Both change_bulk_confirm and change_bulk_approve are implemented."""
    client = login(club_admin)

    # change_bulk_confirm now returns 200 (implemented)
    url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = client.post(url)
    assert response.status_code == 200, (
        f"bulk_confirm POST should be 200, got {response.status_code}"
    )

    # change_bulk_approve is implemented: empty selection -> redirect with info message
    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    response = client.post(url)
    assert response.status_code == 302, (
        f"bulk_approve POST should redirect, got {response.status_code}"
    )


@pytest.mark.django_db
def test_bulk_routes_gm_403(game_master, club, login):
    """Game master gets 403 on POST for both bulk routes."""
    client = login(game_master)
    for name in ("change_bulk_confirm", "change_bulk_approve"):
        url = reverse("agent_access:" + name, args=[club.slug])
        response = client.post(url)
        assert response.status_code == 403, (
            f"{name} gm POST should be 403, got {response.status_code}"
        )


@pytest.mark.django_db
def test_bulk_routes_player_403(player, club, login):
    """Player gets 403 on POST for both bulk routes."""
    client = login(player)
    for name in ("change_bulk_confirm", "change_bulk_approve"):
        url = reverse("agent_access:" + name, args=[club.slug])
        response = client.post(url)
        assert response.status_code == 403, (
            f"{name} player POST should be 403, got {response.status_code}"
        )


@pytest.mark.django_db
def test_bulk_routes_anonymous_post_redirects(club, login):
    """Anonymous POST redirects to login on both bulk routes."""
    client = Client()
    for name in ("change_bulk_confirm", "change_bulk_approve"):
        url = reverse("agent_access:" + name, args=[club.slug])
        response = client.post(url)
        assert response.status_code == 302, (
            f"{name} anonymous POST should redirect, got {response.status_code}"
        )


# ---------------------------------------------------------------------------
# BulkResult session shape
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_bulk_result_round_trip():
    """BulkResult round-trips through to_session/from_session."""
    result = BulkResult(
        approved=[ApprovedRow(pk=1, kind_label="Update item", name="Bag of Tricks")],
        refused=[
            RefusedRow(pk=None, kind_label="Update item", name="Rusty Sword", reason="not pending")
        ],
    )
    data = result.to_session()
    assert json.dumps(data)  # plain JSON values
    rebuilt = BulkResult.from_session(data)
    assert rebuilt is not None
    assert rebuilt.approved == [ApprovedRow(pk=1, kind_label="Update item", name="Bag of Tricks")]
    assert rebuilt.refused == [
        RefusedRow(pk=None, kind_label="Update item", name="Rusty Sword", reason="not pending")
    ]


@pytest.mark.django_db
def test_bulk_result_from_session_tolerates_bad_data():
    """from_session returns None for missing or malformed data."""
    assert BulkResult.from_session(None) is None
    assert BulkResult.from_session({}) is None  # falsy dict -> None
    assert BulkResult.from_session({"approved": "not-a-list"}) is None
    assert BulkResult.from_session({"approved": [{"pk": "nope"}]}) is None


# ---------------------------------------------------------------------------
# List view pops the session result into context
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_list_no_stored_result(club_admin, club, login):
    """The list renders 200 with no stored result; bulk_result is None."""
    client = login(club_admin)
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    assert _context_value(response, "bulk_result") is None


@pytest.mark.django_db
def test_list_pops_stored_result(club_admin, club, login):
    """The list pops the stored result into context and clears it on the next GET."""
    client = login(club_admin)
    result = BulkResult(
        approved=[ApprovedRow(pk=3, kind_label="Update item", name="Bag of Tricks")],
        refused=[],
    )
    session = client.session
    session[SESSION_KEY] = result.to_session()
    session.save()

    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    bulk_result = _context_value(response, "bulk_result")
    assert bulk_result is not None
    assert bulk_result.approved == [
        ApprovedRow(pk=3, kind_label="Update item", name="Bag of Tricks")
    ]

    # The key is popped: the second GET has no result in context.
    response = client.get(url)
    assert response.status_code == 200
    assert _context_value(response, "bulk_result") is None
