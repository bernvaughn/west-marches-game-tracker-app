"""Tests for change_summary in the Proposed changes list."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from agent_access.models import ProposedChange
from agent_access.summary import change_summary
from agent_access.views.changes import change_summary as change_summary_from_views

# ---------------------------------------------------------------------------
# Item update summaries
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_item_update_symbol(gm_connection, club):
    """Item update shows name then changed field: symbol → 🪄."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Bag of Tricks (Gray)", "symbol": "🪄"},
        status="pending",
    )
    assert change_summary(change) == "Bag of Tricks (Gray): symbol → 🪄"


@pytest.mark.django_db
def test_item_update_rename(gm_connection, club):
    """A rename shows name → New name (key new_name, label name)."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Old Name", "new_name": "New Name"},
        status="pending",
    )
    assert change_summary(change) == "Old Name: name → New Name"


@pytest.mark.django_db
def test_item_update_four_fields_shows_three_plus_more(gm_connection, club):
    """Four changed fields show three then +1 more."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={
            "name": "Item",
            "symbol": "🪄",
            "description": "A fine item",
            "rarity": "rare",
            "value_cp": 100,
        },
        status="pending",
    )
    result = change_summary(change)
    assert result == "Item: symbol → 🪄, description → A fine item, rarity → rare, +1 more"


@pytest.mark.django_db
def test_item_update_long_value_cut(gm_connection, club):
    """A 100-character value is cut near 40 characters with ellipsis."""
    conn, _ = gm_connection
    long_value = "x" * 100
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Item", "description": long_value},
        status="pending",
    )
    result = change_summary(change)
    assert "…" in result
    value_part = result.split("description → ", 1)[1]
    assert len(value_part) == 40


@pytest.mark.django_db
def test_item_update_none_shows_dash(gm_connection, club):
    """None value shows as em dash."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Item", "weight_hundredth_lb": None},
        status="pending",
    )
    assert change_summary(change) == "Item: weight → —"


@pytest.mark.django_db
def test_item_update_bool_shows_yes_no(gm_connection, club):
    """Bool value shows as Yes/No."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Item", "is_container": True, "is_stacked": False},
        status="pending",
    )
    assert change_summary(change) == "Item: is container → Yes, is stacked → No"


@pytest.mark.django_db
def test_item_update_list_shows_count(gm_connection, club):
    """List value shows as a count."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Item", "slots": [{"a": 1}, {"b": 2}, {"c": 3}]},
        status="pending",
    )
    assert change_summary(change) == "Item: slots → 3 rows"


@pytest.mark.django_db
def test_item_update_value_cp_coins(gm_connection, club):
    """value_cp uses format_coins."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Item", "value_cp": 100},
        status="pending",
    )
    assert change_summary(change) == "Item: value → 1 gp"


@pytest.mark.django_db
def test_item_update_weight_hundredth_lb(gm_connection, club):
    """weight_hundredth_lb uses format_weight."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Item", "weight_hundredth_lb": 230},
        status="pending",
    )
    assert change_summary(change) == "Item: weight → 2.3 lb"


@pytest.mark.django_db
def test_item_update_no_changed_fields_name_only(gm_connection, club):
    """No changed field: show the name only."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Item"},
        status="pending",
    )
    assert change_summary(change) == "Item"


# ---------------------------------------------------------------------------
# Quest update summaries
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_quest_update(gm_connection, club):
    """Quest update shows label → value."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="quest_update",
        payload={"name": "Pelts for the Tanner", "description": "A new description"},
        status="pending",
    )
    assert change_summary(change) == "Pelts for the Tanner: description → A new description"


@pytest.mark.django_db
def test_quest_update_multiple_fields(gm_connection, club):
    """Quest update shows up to three fields then +N more."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="quest_update",
        payload={
            "name": "Quest",
            "description": "Desc",
            "max_completions": 5,
            "max_per_character": 2,
        },
        status="pending",
    )
    result = change_summary(change)
    assert result == "Quest: description → Desc, max completions → 5, max per character → 2"


# ---------------------------------------------------------------------------
# Downtime action update summaries
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_downtime_action_update(gm_connection, club):
    """Downtime action update shows label → value."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="downtime_action_update",
        payload={"name": "Work at a bakery", "cost": 5},
        status="pending",
    )
    assert change_summary(change) == "Work at a bakery: cost (points) → 5"


@pytest.mark.django_db
def test_downtime_action_update_entries_label(gm_connection, club):
    """Downtime entries uses label "rewards"."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="downtime_action_update",
        payload={"name": "Action", "entries": [{"label": "Bread"}]},
        status="pending",
    )
    assert change_summary(change) == "Action: rewards → 1 rows"


# ---------------------------------------------------------------------------
# Edited payload wins
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_edited_payload_wins(gm_connection, club):
    """An edited payload wins over the original payload."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Item", "symbol": "🪄"},
        edited_payload={"name": "Item", "symbol": "⭐"},
        status="pending",
    )
    assert change_summary(change) == "Item: symbol → ⭐"


# ---------------------------------------------------------------------------
# Other kinds unchanged
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_other_kinds_unchanged(gm_connection, club):
    """Create, retire, feature request, shop stock update, bundle: output equals today's."""
    conn, _ = gm_connection

    # Item create with name
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_create",
        payload={"name": "New Item"},
        status="pending",
    )
    assert change_summary(change) == "New Item"

    # Feature request without name
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="feature_request",
        payload={"text": "A feature request text"},
        status="pending",
    )
    assert change_summary(change) == "A feature request text"

    # Shop stock update
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_stock_update",
        payload={"lines": [{"action": "add", "item_id": 1}]},
        status="pending",
    )
    assert change_summary(change) == "1 stock line(s)"

    # Bundle with name
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="bundle",
        payload={"name": "Bundle"},
        status="pending",
    )
    assert change_summary(change) == "Bundle"


# ---------------------------------------------------------------------------
# Old import still works
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_old_import_still_works():
    """The old import from agent_access.views.changes still works."""
    assert change_summary_from_views is change_summary


# ---------------------------------------------------------------------------
# No extra queries
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_change_summary_no_queries(gm_connection, club):
    """change_summary runs 0 queries on loaded rows."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Item", "symbol": "🪄"},
        status="pending",
    )
    with CaptureQueriesContext(connection) as ctx:
        change_summary(change)
    assert len(ctx.captured_queries) == 0


@pytest.mark.django_db
def test_change_list_same_queries_1_and_20_rows(club_admin, club, login, gm_connection):
    """The list runs the same number of queries for 1 row and for 20 rows."""
    conn, _ = gm_connection
    client = login(club_admin)
    url = reverse("agent_access:changes", args=[club.slug])

    # Warm-up request to trigger one-time initialisation (session, settings, etc.).
    client.get(url)

    # 1 pending update row
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": "Item 1", "symbol": "🪄"},
        status="pending",
    )

    with CaptureQueriesContext(connection) as ctx1:
        client.get(url)
    count_1 = len(ctx1.captured_queries)

    # Add 19 more (20 total): mix of item, quest, downtime
    for i in range(2, 8):
        ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind="item_update",
            payload={"name": f"Item {i}", "symbol": "🪄"},
            status="pending",
        )
    for i in range(8, 14):
        ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind="quest_update",
            payload={"name": f"Quest {i}", "description": "desc"},
            status="pending",
        )
    for i in range(14, 21):
        ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind="downtime_action_update",
            payload={"name": f"Action {i}", "cost": 5},
            status="pending",
        )

    with CaptureQueriesContext(connection) as ctx20:
        client.get(url)
    count_20 = len(ctx20.captured_queries)

    assert count_1 == count_20
