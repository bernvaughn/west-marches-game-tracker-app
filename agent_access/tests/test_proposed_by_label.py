"""Tests for AgentConnection.proposed_by_label property and template usage."""

import pytest
from django.db import connection
from django.http import HttpRequest
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from accounts.scoping import club_queryset
from agent_access.models import AgentConnection, ProposedChange, ProposedItem

# ---------------------------------------------------------------------------
# Unit tests for the property
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_proposed_by_label_display_name_and_label(club, game_master):
    """Display name + label: "Vaughn - VPL Main"."""
    game_master.display_name = "Vaughn"
    game_master.save()
    conn = AgentConnection.objects.create(
        user=game_master,
        club=club,
        label="VPL Main",
    )
    assert conn.proposed_by_label == "Vaughn - VPL Main"
    assert game_master.email not in conn.proposed_by_label


@pytest.mark.django_db
def test_proposed_by_label_no_display_name(club, game_master):
    """No display name: "Unknown user - <label>", email never shown."""
    game_master.display_name = ""
    game_master.save()
    conn = AgentConnection.objects.create(
        user=game_master,
        club=club,
        label="Test agent",
    )
    assert conn.proposed_by_label == "Unknown user - Test agent"
    assert game_master.email not in conn.proposed_by_label


@pytest.mark.django_db
def test_proposed_by_label_empty_label(club, game_master):
    """Empty label: user name only."""
    game_master.display_name = "Vaughn"
    game_master.save()
    conn = AgentConnection.objects.create(
        user=game_master,
        club=club,
        label="",
    )
    assert conn.proposed_by_label == "Vaughn"


@pytest.mark.django_db
def test_proposed_by_label_no_display_name_no_label(club, game_master):
    """No display name and no label: "Unknown user"."""
    game_master.display_name = ""
    game_master.save()
    conn = AgentConnection.objects.create(
        user=game_master,
        club=club,
        label="",
    )
    assert conn.proposed_by_label == "Unknown user"
    assert game_master.email not in conn.proposed_by_label


# ---------------------------------------------------------------------------
# View tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_changes_list_shows_proposed_by_label(club_admin, club, login, gm_connection):
    """Changes list shows "<display name> - <connection label>"."""
    conn, _ = gm_connection
    conn.user.display_name = "Vaughn"
    conn.user.save()
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="fake",
        payload={"name": "Test Shop", "description": ""},
        status="pending",
    )
    client = login(club_admin)
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Vaughn - Test agent" in content
    assert conn.user.email not in content


@pytest.mark.django_db
def test_change_detail_subtitle(club_admin, club, login, gm_connection):
    """Change detail subtitle shows "Proposed by <label> on <date>"."""
    conn, _ = gm_connection
    conn.user.display_name = "Vaughn"
    conn.user.save()
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="fake",
        payload={"name": "Test Shop", "description": ""},
        status="pending",
    )
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Proposed by Vaughn - Test agent on" in content
    assert conn.user.email not in content


@pytest.mark.django_db
def test_proposed_item_list_shows_proposed_by_label(club_admin, club, login, gm_connection):
    """Proposed items list shows "<display name> - <connection label>"."""
    conn, _ = gm_connection
    conn.user.display_name = "Vaughn"
    conn.user.save()
    ProposedItem.objects.create(
        club=club,
        connection=conn,
        name="Test Item",
        status="pending",
    )
    client = login(club_admin)
    url = reverse("agent_access:proposed_items", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Vaughn - Test agent" in content
    assert conn.user.email not in content


@pytest.mark.django_db
def test_proposed_item_detail_subtitle(club_admin, club, login, gm_connection):
    """Proposed item detail subtitle shows "Proposed by <label> on <date>"."""
    conn, _ = gm_connection
    conn.user.display_name = "Vaughn"
    conn.user.save()
    p = ProposedItem.objects.create(
        club=club,
        connection=conn,
        name="Test Item",
        status="pending",
    )
    client = login(club_admin)
    url = reverse("agent_access:proposed_item_detail", args=[club.slug, p.pk])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Proposed by Vaughn - Test agent on" in content
    assert conn.user.email not in content


# ---------------------------------------------------------------------------
# Query count tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_changes_list_no_query_per_row(club_admin, club, login, gm_connection):
    """Changes list does not run an extra query per row for the user."""
    conn, _ = gm_connection
    conn.user.display_name = "Vaughn"
    conn.user.save()

    user2 = User.objects.create_user("u2@example.com", password="pw", display_name="User2")
    conn2 = AgentConnection.objects.create(
        user=user2,
        club=club,
        label="Agent B",
    )

    # Create 3 rows from 2 different users
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="fake",
        payload={"name": "One", "description": ""},
        status="pending",
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn2,
        kind="fake",
        payload={"name": "Two", "description": ""},
        status="pending",
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn2,
        kind="fake",
        payload={"name": "Three", "description": ""},
        status="pending",
    )

    # Fetch the queryset the same way the view does, then access proposed_by_label
    # for every row. With select_related("connection__user"), this should add no
    # extra queries beyond the initial fetch.
    request = HttpRequest()
    request.user = club_admin
    request.club = club
    request.GET = {}

    qs = (
        club_queryset(request, ProposedChange)
        .select_related("connection", "connection__user")
        .filter(parent__isnull=True)
        .order_by("-created", "-pk")
    )
    changes = list(qs)

    # Access proposed_by_label on every row: should add zero queries
    with CaptureQueriesContext(connection) as ctx:
        for change in changes:
            _ = change.connection.proposed_by_label
    assert len(ctx.captured_queries) == 0, (
        f"Expected 0 extra queries, got {len(ctx.captured_queries)}"
    )


@pytest.mark.django_db
def test_proposed_items_list_no_query_per_row(club_admin, club, login, gm_connection):
    """Proposed items list does not run an extra query per row for the user."""
    conn, _ = gm_connection
    conn.user.display_name = "Vaughn"
    conn.user.save()

    user2 = User.objects.create_user("u2@example.com", password="pw", display_name="User2")
    conn2 = AgentConnection.objects.create(
        user=user2,
        club=club,
        label="Agent B",
    )

    # Create 3 rows from 2 different users
    ProposedItem.objects.create(
        club=club,
        connection=conn,
        name="One",
        status="pending",
    )
    ProposedItem.objects.create(
        club=club,
        connection=conn2,
        name="Two",
        status="pending",
    )
    ProposedItem.objects.create(
        club=club,
        connection=conn2,
        name="Three",
        status="pending",
    )

    request = HttpRequest()
    request.user = club_admin
    request.club = club
    request.GET = {}

    qs = club_queryset(request, ProposedItem).select_related("connection", "connection__user")
    rows = [{"p": p} for p in qs.order_by("-created", "-pk")]

    # Access proposed_by_label on every row: should add zero queries
    with CaptureQueriesContext(connection) as ctx:
        for row in rows:
            _ = row["p"].connection.proposed_by_label
    assert len(ctx.captured_queries) == 0, (
        f"Expected 0 extra queries, got {len(ctx.captured_queries)}"
    )
