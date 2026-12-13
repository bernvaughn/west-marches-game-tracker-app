"""Tests for item update/retire/create previews on the change review page.

Tests load the real review page via login(club_admin) + reverse("agent_access:change_detail").
"""

import pytest
from django.urls import reverse

from agent_access.models import ProposedChange
from agent_access.services.changes import approve, propose
from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from tests.html_utils import strip_tokens

from agent_access.models import ProposedChange
from items.models import Item
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db]


def _make_item(club, **kw):
    data = {
        "name": "Grandfather Clock",
        "symbol": "GC",
        "description": "A fine antique clock.",
        "traits": "ornate",
        "details": "Chimes on the hour.",
        "value_cp": 30000,  # 300 gp
        "rarity": "uncommon",
        "magic_type": "",
        "is_container": False,
        "is_stacked": False,
        "unit_name": "",
        "value_units": 1,
        "weight_hundredth_lb": 12000,  # 120.0 lb
    }
    data.update(kw)
    return Item.objects.create(club=club, **data)


def _propose_item_update(club_admin, club, gm_connection, payload, name="Grandfather Clock"):
    conn, _ = gm_connection
    change, _ = propose(conn, "item_update", {"name": name, **payload})
    return change


def _create_item_update_change(
    club, gm_connection, payload, name="Grandfather Clock", status="pending"
):
    """Create a change directly without validation (for missing item test)."""
    conn, _ = gm_connection
    return ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={"name": name, **payload},
        status=status,
    )


def _propose_item_create(club_admin, club, gm_connection, payload):
    conn, _ = gm_connection
    return ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_create",
        payload=payload,
        status="pending",
    )


def _propose_item_retire(club_admin, club, gm_connection, name="Grandfather Clock"):
    conn, _ = gm_connection
    return ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_retire",
        payload={"name": name},
        status="pending",
    )


# ---------------------------------------------------------------------------
# Item create
# ---------------------------------------------------------------------------


def test_item_create_preview_unset_weight_and_value(club_admin, club, login, gm_connection):
    """Item create with no weight/value shows 'not listed' and 0 cp."""
    change = _propose_item_create(
        club_admin, club, gm_connection, {"name": "New Item", "symbol": "NI"}
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()
    assert "New Item" in content
    assert "not listed" in content
    assert "0 cp" in content


def test_item_create_preview_set_weight_value(club_admin, club, login, gm_connection):
    """Item create with weight and value shows them."""
    change = _propose_item_create(
        club_admin,
        club,
        gm_connection,
        {"name": "New Item", "symbol": "NI", "value_cp": 500, "weight_hundredth_lb": 500},
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()
    assert "5 gp" in content  # 500 cp = 5 gp
    assert "5.0 lb" in content  # 500 hundredths = 5.0 lb


# ---------------------------------------------------------------------------
# Item update: symbol-only
# ---------------------------------------------------------------------------


def test_item_update_symbol_only_shows_real_values(club_admin, club, login, gm_connection):
    """Symbol-only update of 300 gp / 120 lb item shows 300 gp, 120.0 lb, changed=Symbol."""
    _make_item(club)
    change = _propose_item_update(club_admin, club, gm_connection, {"symbol": "CLK"})
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    # Real values from the live item
    assert "300 gp" in content
    assert "120.0 lb" in content
    assert "CLK" in content  # new symbol

    # Changed label - verify exactly which fields are marked
    import re

    match = re.search(r"Changed in this proposal:</strong>\s*([^<]+)", content)
    assert match is not None, "Changed in this proposal paragraph not found"
    changed_fields = match.group(1).strip()
    assert changed_fields == "Symbol", f"Expected 'Symbol', got {changed_fields!r}"


# ---------------------------------------------------------------------------
# Item update: multi-field
# ---------------------------------------------------------------------------


def test_item_update_multi_field_shows_new_values(club_admin, club, login, gm_connection):
    """Multi-field update shows new rarity, value, and weight."""
    _make_item(club)
    change = _propose_item_update(
        club_admin,
        club,
        gm_connection,
        {
            "symbol": "CLK",
            "rarity": "rare",
            "value_cp": 50000,  # 500 gp
            "weight_hundredth_lb": 15000,  # 150.0 lb
        },
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    assert "500 gp" in content
    assert "150.0 lb" in content
    assert "CLK" in content
    assert "Rare" in content  # rarity display

    assert "Changed in this proposal" in content
    # Verify the changed fields are exactly the ones in the payload
    import re

    match = re.search(r"Changed in this proposal:</strong>\s*([^<]+)", content)
    assert match is not None
    changed_fields = match.group(1).strip()
    assert "Symbol" in changed_fields
    assert "Rarity" in changed_fields
    assert "Value" in changed_fields
    assert "Weight" in changed_fields


# ---------------------------------------------------------------------------
# Item update: rename
# ---------------------------------------------------------------------------


def test_item_update_rename_shows_new_name_in_title(club_admin, club, login, gm_connection):
    """Rename shows new name in the card title."""
    _make_item(club)
    change = _propose_item_update(
        club_admin, club, gm_connection, {"new_name": "Grandfather Watch"}
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    assert "Grandfather Watch" in content


# ---------------------------------------------------------------------------
# Item update: weight change
# ---------------------------------------------------------------------------


def test_item_update_weight_change_shows_new_weight(club_admin, club, login, gm_connection):
    """Weight change shows the new weight."""
    _make_item(club)
    change = _propose_item_update(
        club_admin,
        club,
        gm_connection,
        {"weight_hundredth_lb": 8000},  # 80.0 lb
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    assert "80.0 lb" in content


# ---------------------------------------------------------------------------
# Item update: loot table change
# ---------------------------------------------------------------------------


def test_item_update_loot_table_change_shows_new_contents(club_admin, club, login, gm_connection):
    """Loot table change shows the new contents."""
    # Create a loot item to reference
    loot_item = _make_item(club, name="Gold Coin", value_cp=100, weight_hundredth_lb=1)
    _make_item(club, name="Treasure Chest", is_container=True, weight_hundredth_lb=500)

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="item_update",
        payload={
            "name": "Treasure Chest",
            "is_container": True,
            "slots": [
                {
                    "chance_pct": 100,
                    "unknown": False,
                    "options": [{"item_id": loot_item.pk, "qty_min": 1, "qty_max": 3, "weight": 1}],
                }
            ],
        },
        status="pending",
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    assert "Gold Coin" in content
    assert "Changed in this proposal" in content
    assert "Loot table" in content


# ---------------------------------------------------------------------------
# Item update: approved (decided) shows snapshot, not live
# ---------------------------------------------------------------------------


def test_item_update_approved_shows_snapshot_not_live(club_admin, club, login, gm_connection):
    """Approved update shows the item as approved, even if live item changed since."""
    item = _make_item(club)
    change = _propose_item_update(
        club_admin, club, gm_connection, {"symbol": "CLK"}, name="Grandfather Clock"
    )
    # Approve the change
    approve(change, club_admin)

    # Now change the live item
    item.symbol = "XX"
    item.value_cp = 1
    item.save()

    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = strip_tokens(response.content)

    # Should show the approved values (CLK, 300 gp), not the live ones (XX, 1 cp)
    assert "CLK" in content
    assert "300 gp" in content
    assert "XX" not in content


def test_item_update_approved_preview_shows_snapshot_weight_units(
    club_admin, club, login, gm_connection
):
    """Decided-update preview builds the item from the snapshot (_item_from_fields),
    so the snapshot's weight_units drives the displayed weight."""
    _make_item(
        club,
        name="Grandfather Clock",
        is_stacked=True,
        unit_name="clock",
        weight_hundredth_lb=400,  # 4.0 lb
        weight_units=20,  # 4.0 lb per 20 clocks
    )
    change = _propose_item_update(
        club_admin, club, gm_connection, {"symbol": "CLK"}, name="Grandfather Clock"
    )
    approve(change, club_admin)

    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = strip_tokens(response.content)

    # Preview is built from the snapshot via _item_from_fields
    assert "4.0 lb per 20 clocks" in content


# ---------------------------------------------------------------------------
# Item retire
# ---------------------------------------------------------------------------


def test_item_retire_shows_real_item_with_retire_note(club_admin, club, login, gm_connection):
    """Item retire shows the real item with a 'Will be retired' note."""
    _make_item(club)
    change = _propose_item_retire(club_admin, club, gm_connection)
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    assert "Grandfather Clock" in content
    assert "Will be retired" in content
    assert "300 gp" in content
    assert "120.0 lb" in content


def test_item_retire_approved_shows_real_item(club_admin, club, login, gm_connection):
    """Approved retire shows the real item (not 'The item no longer exists')."""
    _make_item(club)
    change = _propose_item_retire(club_admin, club, gm_connection)
    approve(change, club_admin)

    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    assert "Grandfather Clock" in content
    assert "300 gp" in content
    assert "120.0 lb" in content
    assert "The item no longer exists" not in content


def test_item_retire_pending_retired_namesake_shows_active(club_admin, club, login, gm_connection):
    """Pending retire with a retired same-named item shows the active item's value."""
    # Retired namesake with same name (lower pk)
    Item.objects.create(
        club=club,
        name="Grandfather Clock",
        symbol="OLD",
        value_cp=100,
        weight_hundredth_lb=100,
        retired=True,
    )
    # Active item to retire (300 gp, 120 lb)
    _make_item(club)
    change = _propose_item_retire(club_admin, club, gm_connection)
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    assert "Grandfather Clock" in content
    assert "Will be retired" in content
    assert "300 gp" in content  # active item's value, not the retired one's 1 gp
    assert "120.0 lb" in content


# ---------------------------------------------------------------------------
# Item update: missing item
# ---------------------------------------------------------------------------


def test_item_update_missing_item_shows_message(club_admin, club, login, gm_connection):
    """Missing item (no live match) shows 'The item no longer exists'."""
    change = _create_item_update_change(
        club, gm_connection, {"symbol": "CLK"}, name="Nonexistent Item"
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    assert "The item no longer exists" in content


# ---------------------------------------------------------------------------
# GM details shown once
# ---------------------------------------------------------------------------


def test_item_update_gm_details_shown_once(club_admin, club, login, gm_connection):
    """GM details appear once in the preview card for a club admin."""
    _make_item(club, gm_details="This clock is cursed.")
    change = _propose_item_update(club_admin, club, gm_connection, {"symbol": "CLK"})
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    # Extract the preview card section (between Preview card open and close)
    preview_start = content.find("Preview (as players will see it)")
    preview_end = content.find("Original, edits, approved")
    preview_section = content[preview_start:preview_end]

    # GM details content should appear exactly once in the preview card
    assert preview_section.count("This clock is cursed.") == 1
    assert preview_section.count("GM-only details") == 1


# ---------------------------------------------------------------------------
# Existing item details modal unchanged
# ---------------------------------------------------------------------------


def test_item_modal_unchanged(club_admin, club, login, gm_connection):
    """The shared item details body renders without any 'changed' text for a plain item."""
    from django.template.loader import render_to_string

    item = _make_item(club)
    html = render_to_string("items/_details_body.html", {"item": item, "loot_rows": None})
    assert "changed" not in html.lower()
    assert "Grandfather Clock" not in html  # shared body has no name row
    assert "300 gp" in html
    assert "120.0 lb" in html

# ---------------------------------------------------------------------------
# New tests for the bug fix
# ---------------------------------------------------------------------------


def test_item_preview_shows_base_item_link_for_retired_base(club_admin, club, login, gm_connection):
    """A pending item_update on a generated item whose base is retired shows the base name as a link."""
    # Create base item "Longsword"
    base = _make_item(club, name="Longsword")
    # Retire the base item (cascades to generated item)
    base.retired = True
    base.save()

    # Create an enchantment to generate an item from the base
    enchantment = make_enchantment(club, name_pattern="{base} +1")

    # Create a generated item (this will also be retired because base is retired)
    gen_item = make_generated_item(base, enchantment)

    # Create a pending item_update on the generated item (not on the base)
    change = _create_item_update_change(
        club,
        gm_connection,
        {"symbol": "ENCH", "new_name": "Enchanted Longsword"},
        name=gen_item.name,
        status="pending",
    )

    # Log in as club admin and request the change detail page
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    # The base item name should be a link to the item detail view
    base_url = reverse("items:detail", args=[club.slug, base.pk])
    assert f'href="{base_url}"' in content
    # Ensure the link text is the base item's name
    assert "Longsword" in content
    # Ensure there is an <a> tag around the name
    assert "<a" in content and "Longsword" in content


def test_item_preview_shows_base_item_link_for_non_retired_base(club_admin, club, login, gm_connection):
    """A pending item_update on a generated item whose base is not retired shows the base name as a link."""
    # Create base item "Longsword" (not retired)
    base = _make_item(club, name="Longsword")

    # Create an enchantment to generate an item from the base
    enchantment = make_enchantment(club, name_pattern="{base} +1")

    # Create a generated item (not retired)
    gen_item = make_generated_item(base, enchantment)

    # Create a pending item_update on the generated item
    change = _create_item_update_change(
        club,
        gm_connection,
        {"symbol": "ENCH", "new_name": "Enchanted Longsword"},
        name=gen_item.name,
        status="pending",
    )

    # Log in as club admin and request the change detail page
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    # The base item name should be a link to the item detail view
    base_url = reverse("items:detail", args=[club.slug, base.pk])
    assert f'href="{base_url}"' in content
    # Ensure the link text is the base item's name
    assert "Longsword" in content
    # Ensure there is an <a> tag around the name
    assert "<a" in content and "Longsword" in content