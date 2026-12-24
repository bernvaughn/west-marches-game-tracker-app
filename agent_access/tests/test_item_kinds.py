"""Tests for item change kinds: item_create, item_update, item_retire.

MCP-level tests with approve/undo at the kind level.
"""

import pytest
from django.urls import reverse

from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from items.models import ContainerSlot, ContainerSlotOption, Item

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def call_view(client):
    """Call a Django view directly for approve/undo."""

    def _call(user, view_name, club_slug, pk, data=None, method="post"):
        client.force_login(user)
        url = reverse(f"agent_access:{view_name}", kwargs={"club_slug": club_slug, "pk": pk})
        if method == "post":
            return client.post(
                url, {"revision": ProposedChange.objects.get(pk=pk).revision, **(data or {})}
            )
        return client.get(url)

    return _call


# =============================================================================
# item_create: every field round-trips
# =============================================================================


def test_item_create_all_fields_roundtrip(call, call_view, gm_connection, club, club_admin):
    """Every item field round-trips through propose_item and approve to an Item."""
    _, secret = gm_connection

    # Propose with all fields
    err, res = call(
        secret,
        "propose_item",
        name="Test Item",
        symbol="TST",
        description="A test item",
        tags=["magical"],
        details="Details here",
        gm_details="Secret info",
        rarity="rare",
        magic_type="weapon",
        value_cp=12345,
        weight_lb="1.25",
        is_container=False,
        is_stacked=False,
        unit_name="",
        value_units=1,
        slots=None,
        note="Please approve",
    )
    assert not err
    data = res["structuredContent"]
    change_id = data["proposed_change_id"]
    assert data["created"] is True
    assert data["kind"] == "item_create"
    assert data["status"] == "pending"

    # Approve via the change view (club_admin only)
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    # Verify the Item was created with all fields
    item = Item.objects.get(name="Test Item")
    assert item.symbol == "TST"
    assert item.description == "A test item"
    assert list(item.tags.values_list("name", flat=True)) == ["magical"]
    assert item.details == "Details here"
    assert item.gm_details == "Secret info"
    assert item.rarity == "rare"
    assert item.magic_type == "weapon"
    assert item.value_cp == 12345
    assert item.weight_hundredth_lb == 125  # 1.25 lb = 125 hundredths
    assert item.is_container is False
    assert item.is_stacked is False
    assert item.unit_name == ""
    assert item.value_units == 1
    assert not item.retired


def test_item_create_weight_unset_stays_null(call, call_view, gm_connection, club, club_admin):
    """Unset weight stays null (not 0)."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="Weightless", value_cp=100)
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item = Item.objects.get(name="Weightless")
    assert item.weight_hundredth_lb is None


def test_item_create_weight_zero_stays_zero(call, call_view, gm_connection, club, club_admin):
    """Weight 0 stays 0."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="Zero Weight", value_cp=100, weight_lb="0")
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item = Item.objects.get(name="Zero Weight")
    assert item.weight_hundredth_lb == 0


# =============================================================================
# item_create: loot table validation
# =============================================================================


def test_item_create_loot_table_creates_slots_options_positions(
    call, call_view, gm_connection, club, club_admin
):
    """Loot table creates slots, options, positions correctly."""
    _, secret = gm_connection
    # Create an item to reference in the container
    option_item = Item.objects.create(club=club, name="Option Item", value_cp=100)
    err, res = call(
        secret,
        "propose_item",
        name="Container",
        is_container=True,
        slots=[
            {
                "chance_pct": 50,
                "unknown": True,
                "options": [
                    {"item_id": option_item.pk, "qty_min": 1, "qty_max": 2, "weight": 3},
                ],
            },
            {
                "chance_pct": 100,
                "unknown": False,
                "options": [
                    {"item_id": option_item.pk, "qty_min": 1, "qty_max": 1, "weight": 1},
                ],
            },
        ],
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    container = Item.objects.get(name="Container")
    slots = container.slots.order_by("position")
    assert slots.count() == 2
    s0 = slots[0]
    assert s0.chance_pct == 50
    assert s0.unknown is True
    assert s0.position == 0
    opts = s0.options.all()
    assert opts.count() == 1
    assert opts[0].item_id == option_item.pk
    assert opts[0].qty_min == 1
    assert opts[0].qty_max == 2
    assert opts[0].weight == 3


def test_item_create_depth_over_3_refused(call, gm_connection, club):
    """Depth over 3 refused with slot named."""
    _, secret = gm_connection
    # Create a chain of 3 containers
    c1 = Item.objects.create(club=club, name="C1", is_container=True)
    c2 = Item.objects.create(club=club, name="C2", is_container=True)
    c3 = Item.objects.create(club=club, name="C3", is_container=True)
    ContainerSlot.objects.create(container=c1, chance_pct=100, position=0)
    ContainerSlot.objects.create(container=c2, chance_pct=100, position=0)
    ContainerSlot.objects.create(container=c3, chance_pct=100, position=0)
    ContainerSlotOption.objects.create(
        slot=c1.slots.first(), item=c2, qty_min=1, qty_max=1, weight=1
    )
    ContainerSlotOption.objects.create(
        slot=c2.slots.first(), item=c3, qty_min=1, qty_max=1, weight=1
    )
    ContainerSlotOption.objects.create(
        slot=c3.slots.first(), item=c1, qty_min=1, qty_max=1, weight=1
    )

    # Try to create a 4th level - should fail
    err, res = call(
        secret,
        "propose_item",
        name="Deep Container",
        is_container=True,
        slots=[
            {
                "chance_pct": 100,
                "options": [{"item_id": c1.pk}],
            }
        ],
    )
    assert err
    assert (
        "depth" in res["content"][0]["text"].lower()
        or "nesting" in res["content"][0]["text"].lower()
    )


def test_item_create_self_containment_refused(call, gm_connection, club):
    """Self-containment refused with slot named."""
    _, secret = gm_connection
    # Create an existing container that contains itself
    existing = Item.objects.create(club=club, name="Existing", is_container=True)
    slot = ContainerSlot.objects.create(container=existing, chance_pct=100, position=0)
    ContainerSlotOption.objects.create(slot=slot, item=existing, qty_min=1, qty_max=1, weight=1)

    # Try to create a new container that references the existing one (which contains itself)
    err, res = call(
        secret,
        "propose_item",
        name="Cycle Container",
        is_container=True,
        slots=[{"chance_pct": 100, "options": [{"item_id": existing.pk}]}],
    )
    assert err
    # Validation catches this via depth check (existing container has
    # infinite depth due to self-containment)
    assert (
        "depth" in res["content"][0]["text"].lower()
        or "nesting" in res["content"][0]["text"].lower()
    )


def test_item_create_cycle_through_another_container_refused(call, gm_connection, club):
    """Cycle through another container refused."""
    _, secret = gm_connection
    a = Item.objects.create(club=club, name="A", is_container=True)
    b = Item.objects.create(club=club, name="B", is_container=True)
    sa = ContainerSlot.objects.create(container=a, chance_pct=100, position=0)
    sb = ContainerSlot.objects.create(container=b, chance_pct=100, position=0)
    ContainerSlotOption.objects.create(slot=sa, item=b, qty_min=1, qty_max=1, weight=1)
    ContainerSlotOption.objects.create(slot=sb, item=a, qty_min=1, qty_max=1, weight=1)

    err, res = call(
        secret,
        "propose_item",
        name="Cycle Container 2",
        is_container=True,
        slots=[{"chance_pct": 100, "options": [{"item_id": a.pk}]}],
    )
    assert err


def test_item_create_stacked_container_refused(call, gm_connection, club):
    """Stacked container refused."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Stacked Container",
        is_container=True,
        is_stacked=True,
        unit_name="box",
        slots=[{"chance_pct": 100, "options": [{"item_id": 1}]}],
    )
    assert err
    assert "container or stacked" in res["content"][0]["text"].lower()


def test_item_create_slots_on_non_container_refused(call, gm_connection, club):
    """Slots on non-container refused with slot named."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Not Container",
        is_container=False,
        slots=[{"chance_pct": 100, "options": [{"item_id": 1}]}],
    )
    assert err
    assert "slots is only allowed when is_container is true" in res["content"][0]["text"].lower()


def test_item_create_slots_empty_on_new_container_refused(call, gm_connection, club):
    """Slots empty on a new container refused with slot named."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Empty Container",
        is_container=True,
        slots=[],
    )
    assert err
    assert "at least one slot" in res["content"][0]["text"].lower()


# =============================================================================
# Form rules validation
# =============================================================================


def test_item_create_stacked_needs_unit_name(call, gm_connection, club):
    """Stacked item needs unit name."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Stacked No Unit",
        is_stacked=True,
        unit_name="",
    )
    assert err
    assert "unit name" in res["content"][0]["text"].lower()


def test_item_create_unit_name_on_non_stacked_refused(call, gm_connection, club):
    """Non-stacked item with unit name refused."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Non Stacked With Unit",
        is_stacked=False,
        unit_name="ft",
    )
    assert err
    assert "non-stacked item cannot have a unit name" in res["content"][0]["text"].lower()


def test_item_create_bad_rarity_refused(call, gm_connection, club):
    """Bad rarity refused."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="Bad Rarity", rarity="invalid_rarity")
    assert err
    assert "invalid rarity" in res["content"][0]["text"].lower()


def test_item_create_bad_magic_type_refused(call, gm_connection, club):
    """Bad magic type refused."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="Bad Magic", magic_type="invalid_type")
    assert err
    assert "invalid magic_type" in res["content"][0]["text"].lower()


def test_item_create_symbol_too_long_refused(call, gm_connection, club):
    """Symbol 9 chars refused."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="Long Symbol", symbol="123456789")
    assert err
    assert "symbol must be at most 8" in res["content"][0]["text"].lower()


def test_item_create_negative_value_refused(call, gm_connection, club):
    """Negative value refused."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="Negative", value_cp=-1)
    assert err
    assert "value_cp must be" in res["content"][0]["text"].lower()


def test_item_create_three_decimal_weight_refused(call, gm_connection, club):
    """3-decimal weight refused."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="Three Decimal", weight_lb="1.234")
    assert err
    assert "2 decimal places" in res["content"][0]["text"].lower()


def test_item_create_retired_option_item_refused(call, gm_connection, club):
    """Retired option item refused."""
    _, secret = gm_connection
    retired = Item.objects.create(club=club, name="Retired Item", retired=True)
    err, res = call(
        secret,
        "propose_item",
        name="Container",
        is_container=True,
        slots=[{"chance_pct": 100, "options": [{"item_id": retired.pk}]}],
    )
    assert err
    assert "retired" in res["content"][0]["text"].lower()


def test_item_create_foreign_club_option_item_refused(call, gm_connection, club, other_club):
    """Foreign-club option item refused."""
    _, secret = gm_connection
    foreign_item = Item.objects.create(club=other_club, name="Foreign Item")
    err, res = call(
        secret,
        "propose_item",
        name="Container",
        is_container=True,
        slots=[{"chance_pct": 100, "options": [{"item_id": foreign_item.pk}]}],
    )
    assert err
    assert "not found in this club" in res["content"][0]["text"].lower()


# =============================================================================
# Duplicate names
# =============================================================================


def test_item_create_duplicate_name_refused_case_insensitive(call, gm_connection, club):
    """Duplicate names refused case-insensitive."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="Gem")
    assert not err
    assert res["structuredContent"]["created"] is True
    first_id = res["structuredContent"]["proposed_change_id"]
    err, res = call(secret, "propose_item", name="GEM")
    assert not err
    assert res["structuredContent"]["created"] is False
    assert res["structuredContent"]["proposed_change_id"] == first_id


def test_item_create_retired_name_allowed(call, gm_connection, club):
    """Retired items do not clash with new names."""
    _, secret = gm_connection
    Item.objects.create(club=club, name="Old Gem", retired=True)
    err, res = call(secret, "propose_item", name="Old Gem")
    assert not err


# =============================================================================
# item_create: coin range
# =============================================================================


def test_item_create_coin_range_roundtrips(call, call_view, gm_connection, club, club_admin):
    """Container with coin range + step round-trips through create."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Coin Bag",
        is_container=True,
        coins_min_cp=500,
        coins_max_cp=5000,
        coins_round_cp=100,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item = Item.objects.get(name="Coin Bag")
    assert item.coins_min_cp == 500
    assert item.coins_max_cp == 5000
    assert item.coins_round_cp == 100


def test_item_create_coin_range_no_slots(call, call_view, gm_connection, club, club_admin):
    """Container with coin range but no slots creates."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Coin Bag",
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
        slots=[],
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item = Item.objects.get(name="Coin Bag")
    assert item.coins_min_cp == 100
    assert item.coins_max_cp == 500


def test_item_create_coin_range_plus_slots(call, call_view, gm_connection, club, club_admin):
    """Container with coin range and slots creates both."""
    _, secret = gm_connection
    option_item = Item.objects.create(club=club, name="Option Item", value_cp=100)
    err, res = call(
        secret,
        "propose_item",
        name="Coin Bag",
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
        slots=[
            {
                "chance_pct": 100,
                "options": [{"item_id": option_item.pk, "qty_min": 1, "qty_max": 1, "weight": 1}],
            }
        ],
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item = Item.objects.get(name="Coin Bag")
    assert item.coins_min_cp == 100
    assert item.coins_max_cp == 500
    assert item.slots.count() == 1


def test_item_create_coin_range_on_non_container_refused(call, gm_connection, club):
    """Range on non-container refused, naming the field."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Not Container",
        is_container=False,
        coins_min_cp=100,
        coins_max_cp=500,
    )
    assert err
    assert "coins_min_cp" in str(res["content"][0]).lower()
    assert "only allowed on a container" in res["content"][0]["text"].lower()


def test_item_create_coin_range_min_gt_max_refused(call, gm_connection, club):
    """min > max refused, naming coins_max_cp."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Range",
        is_container=True,
        coins_min_cp=500,
        coins_max_cp=100,
    )
    assert err
    assert "coins_max_cp" in str(res["content"][0]).lower()


def test_item_create_coin_range_max_zero_refused(call, gm_connection, club):
    """max 0 refused, naming coins_max_cp."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Range",
        is_container=True,
        coins_min_cp=0,
        coins_max_cp=0,
    )
    assert err
    assert "coins_max_cp" in str(res["content"][0]).lower()


def test_item_create_coin_range_step_no_multiple_refused(call, gm_connection, club):
    """Step with no multiple in range refused, naming coins_round_cp."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Range",
        is_container=True,
        coins_min_cp=10,
        coins_max_cp=20,
        coins_round_cp=100,
    )
    assert err
    assert "coins_round_cp" in str(res["content"][0]).lower()


def test_item_create_coin_range_step_no_range_refused(call, gm_connection, club):
    """Step with no range refused, naming coins_round_cp."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Range",
        is_container=True,
        coins_round_cp=100,
    )
    assert err
    assert "coins_round_cp" in str(res["content"][0]).lower()


def test_item_create_coin_range_one_end_only_refused(call, gm_connection, club):
    """One end only refused, naming the missing end."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Range",
        is_container=True,
        coins_min_cp=100,
    )
    assert err
    assert "coins_max_cp" in str(res["content"][0]).lower()


def test_item_create_coin_range_negative_refused(call, gm_connection, club):
    """Negative value refused, naming the field."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Range",
        is_container=True,
        coins_min_cp=-1,
        coins_max_cp=100,
    )
    assert err
    assert "coins_min_cp" in str(res["content"][0]).lower()


def test_item_create_coin_range_bool_refused(call, gm_connection, club):
    """Bool refused, naming the field."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Range",
        is_container=True,
        coins_min_cp=True,
        coins_max_cp=100,
    )
    assert err
    assert "coins_min_cp" in str(res["content"][0]).lower()


def test_item_create_coin_range_junk_string_refused(call, gm_connection, club):
    """Junk string refused, naming the field."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Range",
        is_container=True,
        coins_min_cp="abc",
        coins_max_cp=100,
    )
    assert err
    assert "coins_min_cp" in str(res["content"][0]).lower()


def test_item_create_coin_range_over_max_int_refused(call, gm_connection, club):
    """Over MAX_INT refused, naming the field."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Range",
        is_container=True,
        coins_min_cp=9999999999,
        coins_max_cp=100,
    )
    assert err
    assert "coins_min_cp" in str(res["content"][0]).lower()


# =============================================================================
# item_update
# =============================================================================


def test_item_update_changes_named_fields_only(call, call_view, gm_connection, club, club_admin):
    """Update changes named fields only, replaces slots, undo restores."""
    # Create an item to update
    item = Item.objects.create(club=club, name="Original", value_cp=100)
    _, secret = gm_connection
    # Propose update
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        description="New description",
        value_cp=999,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Approve
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    item.refresh_from_db()
    assert item.description == "New description"
    assert item.value_cp == 999
    # Other fields unchanged
    assert item.name == "Original"


def test_item_update_replace_slots(call, call_view, gm_connection, club, club_admin):
    """Update replaces slots when given."""
    # Make item a container first
    item = Item.objects.create(club=club, name="Container Item", is_container=True, value_cp=100)
    slot = ContainerSlot.objects.create(container=item, chance_pct=100, position=0)
    ContainerSlotOption.objects.create(slot=slot, item=item, qty_min=1, qty_max=1, weight=1)

    _, secret = gm_connection
    other = Item.objects.create(club=club, name="Other Item", value_cp=50)
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        slots=[{"chance_pct": 50, "options": [{"item_id": other.pk, "qty_min": 2}]}],
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    item.refresh_from_db()
    slots = item.slots.all()
    assert slots.count() == 1
    assert slots[0].chance_pct == 50
    opts = slots[0].options.all()
    assert opts[0].item_id == other.pk
    assert opts[0].qty_min == 2


def test_item_update_undo_restores(call, call_view, gm_connection, club, club_admin):
    """Undo restores the snapshot."""
    item = Item.objects.create(club=club, name="To Update", description="Original", value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        description="Updated",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    # Undo
    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302

    item.refresh_from_db()
    assert item.description == "Original"


def test_item_update_undo_refuses_after_edit(
    call, call_view, gm_connection, club, club_admin, client
):
    """Undo refuses if item was edited after update."""
    item = Item.objects.create(club=club, name="To Update", description="Original", value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        description="Updated",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    # Edit the item directly
    item.description = "Edited by someone else"
    item.save()

    # Undo should refuse - follow redirect to detail page to check error message
    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302
    detail_url = resp.url
    resp = client.get(detail_url)
    assert resp.status_code == 200
    assert "edited after it was updated" in resp.content.decode()


# =============================================================================
# item_retire
# =============================================================================


def test_item_retire_sets_retired(call, call_view, gm_connection, club, club_admin):
    """Retire sets retired=True and never deletes."""
    item = Item.objects.create(club=club, name="To Retire", value_cp=100)
    _, secret = gm_connection
    err, res = call(secret, "propose_item_retire", name=item.name)
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    item.refresh_from_db()
    assert item.retired is True
    assert Item.objects.filter(pk=item.pk).exists()  # Not deleted


def test_item_retire_undo_restores(call, call_view, gm_connection, club, club_admin):
    """Undo restores retired=False."""
    item = Item.objects.create(club=club, name="To Retire", value_cp=100)
    _, secret = gm_connection
    err, res = call(secret, "propose_item_retire", name=item.name)
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302

    item.refresh_from_db()
    assert item.retired is False


def test_item_retire_undo_refuses_after_active_clash(
    call, call_view, gm_connection, club, club_admin, client
):
    """Undo refuses if another active item now holds the name."""
    item = Item.objects.create(club=club, name="To Retire", value_cp=100)
    _, secret = gm_connection
    err, res = call(secret, "propose_item_retire", name=item.name)
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    # Refresh item to see if it's retired
    item.refresh_from_db()
    assert item.retired is True

    # Create another item with same name
    new_item = Item.objects.create(club=club, name=item.name, value_cp=50)
    new_item.retired = False
    new_item.save()

    # Undo should refuse - follow redirect to detail page to check error message
    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302
    detail_url = resp.url
    resp = client.get(detail_url)
    assert resp.status_code == 200
    assert "active catalogue item with this name already exists" in resp.content.decode()


# =============================================================================
# Idempotency key and pending cap
# =============================================================================


def test_item_create_idempotency_key_replay(call, gm_connection):
    """Idempotency key replay returns same proposal."""
    _, secret = gm_connection
    _, a = call(secret, "propose_item", name="Item", idempotency_key="key1")
    _, b = call(secret, "propose_item", name="Item", idempotency_key="key1")
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )


def test_item_update_idempotency_key_replay(call, gm_connection, club):
    """Idempotency key replay for update."""
    item = Item.objects.create(club=club, name="Existing", value_cp=100)
    _, secret = gm_connection
    _, a = call(
        secret, "propose_item_update", name=item.name, description="x", idempotency_key="key2"
    )
    _, b = call(
        secret, "propose_item_update", name=item.name, description="x", idempotency_key="key2"
    )
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )


def test_item_retire_idempotency_key_replay(call, gm_connection, club):
    """Idempotency key replay for retire."""
    item = Item.objects.create(club=club, name="To Retire", value_cp=100)
    _, secret = gm_connection
    _, a = call(secret, "propose_item_retire", name=item.name, idempotency_key="key3")
    _, b = call(secret, "propose_item_retire", name=item.name, idempotency_key="key3")
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )


def test_item_create_pending_cap_20(call, gm_connection):
    """Cap at 20 pending item_create proposals."""
    _, secret = gm_connection
    for i in range(20):
        _, res = call(secret, "propose_item", name=f"Item {i}", idempotency_key=f"key-{i}")
        assert res["structuredContent"]["created"] is True
    err, res = call(secret, "propose_item", name="Item 21", idempotency_key="key-21")
    assert err
    assert "at most 20 pending" in res["content"][0]["text"].lower()


def test_item_update_pending_cap_20(call, gm_connection, club):
    """Cap at 20 pending item_update proposals."""
    _, secret = gm_connection
    items = [Item.objects.create(club=club, name=f"Existing {i}", value_cp=100) for i in range(20)]
    for i, item in enumerate(items):
        _, res = call(
            secret,
            "propose_item_update",
            name=item.name,
            description=f"x{i}",
            idempotency_key=f"key-{i}",
        )
        assert res["structuredContent"]["created"] is True
    extra = Item.objects.create(club=club, name="Existing 21", value_cp=100)
    err, res = call(
        secret, "propose_item_update", name=extra.name, description="y", idempotency_key="key-21"
    )
    assert err
    assert "at most 20 pending" in res["content"][0]["text"].lower()


def test_item_retire_pending_cap_20(call, gm_connection, club):
    """Cap at 20 pending item_retire proposals."""
    _, secret = gm_connection
    items = [Item.objects.create(club=club, name=f"Retire {i}", value_cp=100) for i in range(20)]
    for i, it in enumerate(items):
        _, res = call(secret, "propose_item_retire", name=it.name, idempotency_key=f"key-{i}")
        assert res["structuredContent"]["created"] is True
    extra = Item.objects.create(club=club, name="Retire 21", value_cp=100)
    err, res = call(secret, "propose_item_retire", name=extra.name, idempotency_key="key-21")
    assert err
    assert "at most 20 pending" in res["content"][0]["text"].lower()


def test_item_pending_cap_other_connection_unaffected(
    call, gm_connection, other_club_gm_connection
):
    """Other connections' proposals do not count toward cap."""
    _, secret1 = gm_connection
    _, secret2 = other_club_gm_connection
    for i in range(20):
        call(secret1, "propose_item", name=f"Item {i}", idempotency_key=f"key-{i}")
    _, res = call(secret2, "propose_item", name="Other Item", idempotency_key="other-key")
    assert res["structuredContent"]["created"] is True


# =============================================================================
# list_proposed_changes lists new kinds, admin approve works, GM gets 403
# =============================================================================


def test_list_proposed_changes_includes_item_kinds(call, gm_connection, club):
    """list_proposed_changes lists item_create, item_update, item_retire."""
    _, secret = gm_connection
    # Create one of each
    call(secret, "propose_item", name="Create", idempotency_key="k1")
    Item.objects.create(club=club, name="Existing", value_cp=100)
    call(secret, "propose_item_update", name="Existing", description="x", idempotency_key="k2")
    Item.objects.create(club=club, name="RetireMe", value_cp=100)
    call(secret, "propose_item_retire", name="RetireMe", idempotency_key="k3")

    _, res = call(secret, "list_proposed_changes", status="all")
    kinds = [c["kind"] for c in res["structuredContent"]["proposed_changes"]]
    assert "item_create" in kinds
    assert "item_update" in kinds
    assert "item_retire" in kinds


def test_admin_approve_item_change_works(call, call_view, gm_connection, club, club_admin):
    """Admin can approve item changes via change view."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="New Item", idempotency_key="k1")
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    assert Item.objects.filter(name="New Item").exists()


def test_game_master_cannot_approve_item_change(call, call_view, gm_connection, club, game_master):
    """Game master gets 403 on approve for item changes (requires club admin)."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="New Item", idempotency_key="k1")
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    resp = call_view(game_master, "change_approve", club.slug, change_id)
    assert resp.status_code == 403


# =============================================================================
# Additional tests for review feedback fixes
# =============================================================================


def test_item_update_diff_shows_weight_and_new_name(
    call, call_view, gm_connection, club, club_admin, client
):
    """Update weight and new_name, then check the diff rows."""
    item = Item.objects.create(club=club, name="Rope", weight_hundredth_lb=150, value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        weight_lb="2.50",
        new_name="Hemp Rope",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Check diff via the change detail view
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change_id})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "1.5 lb" in content  # before weight
    assert "2.5 lb" in content  # after weight
    assert "Hemp Rope" in content  # new name in diff
    assert "Rope" in content  # old name in diff


def test_item_update_undo_restores_weight(call, call_view, gm_connection, club, club_admin):
    """Update weight, approve, undo, and check the weight is restored."""
    item = Item.objects.create(club=club, name="Rope", weight_hundredth_lb=150, value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        weight_lb="2.50",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Approve
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.weight_hundredth_lb == 250

    # Undo
    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.weight_hundredth_lb == 150  # Restored


def test_item_update_undo_restores_name_after_rename(
    call, call_view, gm_connection, club, club_admin
):
    """Rename, approve, undo, and check the old name is back."""
    item = Item.objects.create(club=club, name="Rope", value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        new_name="Hemp Rope",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Approve
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.name == "Hemp Rope"

    # Undo
    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.name == "Rope"  # Restored


def test_item_update_flip_to_container_no_slots_refused(call, gm_connection, club):
    """Flip to container with no slots is refused."""
    item = Item.objects.create(club=club, name="Bag", value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        is_container=True,
        # No slots provided
    )
    assert err
    assert "at least one slot" in res["content"][0]["text"].lower()


def test_item_update_coin_range_unset_keeps(call, call_view, gm_connection, club, club_admin):
    """Unset coin fields keep the current value on update."""
    item = Item.objects.create(
        club=club,
        name="Bag",
        value_cp=100,
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
        coins_round_cp=50,
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        description="New desc",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.coins_min_cp == 100
    assert item.coins_max_cp == 500
    assert item.coins_round_cp == 50


def test_item_update_coin_range_blank_clears(call, call_view, gm_connection, club, club_admin):
    """Explicit blank clears all three coin fields on update."""
    item = Item.objects.create(
        club=club,
        name="Bag",
        value_cp=100,
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
        coins_round_cp=50,
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        coins_min_cp="",
        coins_max_cp="",
        coins_round_cp="",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.coins_min_cp is None
    assert item.coins_max_cp is None
    assert item.coins_round_cp is None


def test_item_update_coin_range_clear_one_end_refused(call, gm_connection, club):
    """Clearing only one end on update is refused."""
    item = Item.objects.create(
        club=club,
        name="Bag",
        value_cp=100,
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
        coins_round_cp=50,
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        coins_min_cp="",
    )
    assert err
    # Should name a coin field (coins_min_cp, coins_max_cp, or coins_round_cp)
    text = str(res["content"][0]).lower()
    assert any(f in text for f in ("coins_min_cp", "coins_max_cp", "coins_round_cp"))


def test_item_update_coin_range_change_one_end_validated(call, gm_connection, club):
    """Changing one end validates against the kept other."""
    item = Item.objects.create(
        club=club,
        name="Bag",
        value_cp=100,
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
        coins_round_cp=50,
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        coins_min_cp=600,  # Now min > max (500)
    )
    assert err
    assert "coins_max_cp" in str(res["content"][0]).lower()


def test_item_update_coin_range_undo_restores(call, call_view, gm_connection, club, club_admin):
    """Undo restores the coin range."""
    item = Item.objects.create(
        club=club,
        name="Bag",
        value_cp=100,
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
        coins_round_cp=50,
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        coins_min_cp="",
        coins_max_cp="",
        coins_round_cp="",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    # Now undo
    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.coins_min_cp == 100
    assert item.coins_max_cp == 500
    assert item.coins_round_cp == 50


def test_item_update_flip_to_non_container_keeping_range_refused(call, gm_connection, club):
    """Flip to non-container keeping the range is refused."""
    item = Item.objects.create(
        club=club,
        name="Bag",
        value_cp=100,
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        is_container=False,
        coins_min_cp=100,
        coins_max_cp=500,
    )
    assert err
    assert "coins_min_cp" in str(res["content"][0]).lower()


def test_item_update_set_range_on_non_container_refused(call, gm_connection, club):
    """Set range on a non-container is refused."""
    item = Item.objects.create(club=club, name="Sword", value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        coins_min_cp=100,
        coins_max_cp=500,
    )
    assert err
    assert "coins_min_cp" in str(res["content"][0]).lower()


# --- Bug regression tests ----------------------------------------------------


def test_item_update_clear_then_revalidate_keeps_clear(
    call, call_view, gm_connection, club, club_admin
):
    """Clear on update survives re-validation of the cleaned payload."""
    item = Item.objects.create(
        club=club,
        name="Bag",
        value_cp=100,
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
        coins_round_cp=50,
    )
    _, secret = gm_connection
    # Propose clear
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        coins_min_cp="",
        coins_max_cp="",
        coins_round_cp="",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.coins_min_cp is None
    assert item.coins_max_cp is None
    assert item.coins_round_cp is None

    # Now simulate re-validation (edit path): validate the cleaned payload again
    from agent_access.change_kinds.item import validate_coin_fields

    cleaned = {"coins_min_cp": None, "coins_max_cp": None, "coins_round_cp": None}
    current = {"coins_min_cp": 100, "coins_max_cp": 500, "coins_round_cp": 50}
    result = validate_coin_fields(cleaned, True, current=current)
    assert result["coins_min_cp"] is None
    assert result["coins_max_cp"] is None
    assert result["coins_round_cp"] is None


def test_item_create_blank_range_no_slots_refused(call, gm_connection, club):
    """Blank range on create with no slots is refused."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Empty Bag",
        is_container=True,
        coins_min_cp="",
        coins_max_cp="",
        coins_round_cp="",
    )
    assert err
    assert "slots" in str(res["content"][0]).lower()
    assert "at least one slot" in res["content"][0]["text"].lower()


# --- Bug 3 regression tests -------------------------------------------------


def test_item_update_flip_to_non_container_without_coin_keys_refused(call, gm_connection, club):
    """Flip to non-container keeping stored range is refused even without coin keys."""
    item = Item.objects.create(
        club=club,
        name="Bag",
        value_cp=100,
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
        coins_round_cp=50,
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        is_container=False,
    )
    assert err
    assert "coins_min_cp" in str(res["content"][0]).lower()


def test_item_update_flip_to_non_container_with_blank_coin_keys_succeeds(
    call, call_view, gm_connection, club, club_admin
):
    """Flip to non-container with blank coin keys succeeds and clears the range."""
    item = Item.objects.create(
        club=club,
        name="Bag",
        value_cp=100,
        is_container=True,
        coins_min_cp=100,
        coins_max_cp=500,
        coins_round_cp=50,
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        is_container=False,
        coins_min_cp="",
        coins_max_cp="",
        coins_round_cp="",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.is_container is False
    assert item.coins_min_cp is None
    assert item.coins_max_cp is None
    assert item.coins_round_cp is None


# --- Review detail page with blank coin values (regression for 500 error) ----


def test_item_update_review_detail_with_blank_coin_values_200(
    club_admin, club, login, gm_connection
):
    """Review detail page for item_update with blank coin values returns 200."""
    from agent_access.models import ProposedChange

    bag = Item.objects.create(
        club=club,
        name="Bag",
        is_container=True,
        coins_min_cp=500,
        coins_max_cp=5000,
        coins_round_cp=25,
        value_cp=100,
    )
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload={
            "name": "Bag",
            "coins_min_cp": "",
            "coins_max_cp": "",
            "coins_round_cp": "",
        },
        before={"item_id": bag.pk},
        status="pending",
    )
    client = login(club_admin)
    from django.urls import reverse

    resp = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    assert resp.status_code == 200


def test_item_create_review_detail_with_blank_coin_values_200(
    club_admin, club, login, gm_connection
):
    """Review detail page for item_create with blank coin values returns 200."""
    from agent_access.models import ProposedChange

    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_create",
        payload={
            "name": "Empty Bag",
            "is_container": True,
            "coins_min_cp": "",
            "coins_max_cp": "",
            "coins_round_cp": "",
            "value_cp": 100,
        },
        before={},
        status="pending",
    )
    client = login(club_admin)
    from django.urls import reverse

    resp = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    assert resp.status_code == 200


def test_item_retire_with_retired_and_active_same_name(
    call, call_view, gm_connection, club, club_admin
):
    """Retire with a retired and an active item of the same name."""
    # Create retired item with same name first
    Item.objects.create(club=club, name="Dup", value_cp=100, retired=True)
    # Create active item with same name
    active = Item.objects.create(club=club, name="Dup", value_cp=200)

    _, secret = gm_connection
    err, res = call(secret, "propose_item_retire", name="Dup")
    assert not err

    # Should target the active item (validated against active items only)
    change_id = res["structuredContent"]["proposed_change_id"]

    change = ProposedChange.objects.get(pk=change_id)
    # Snapshot should show retired=False (active item)
    assert change.before.get("retired") is False

    # After approve, target should be the active item
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    change.refresh_from_db()
    assert change.target_id == active.pk


def test_item_update_diff_weight_unchanged_when_not_proposed(
    call, call_view, gm_connection, club, club_admin, client
):
    """Update with value_cp only: assert the Weight row has equal before and after."""
    item = Item.objects.create(club=club, name="Rope", weight_hundredth_lb=150, value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        value_cp=500,  # Only change value_cp
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Check diff via the change detail view
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change_id})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    # Weight should show same before and after (1.5 lb)
    assert "1.5 lb" in content
    # Should not show "not listed" for after weight
    # The diff table should have a row with Weight and both columns showing 1.50 lb
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    weight_row = None
    for row in soup.select("table tbody tr"):
        cells = row.find_all("td")
        if len(cells) >= 2 and "Weight" in cells[0].get_text():
            weight_row = row
            break
    assert weight_row is not None, "Weight row not found in diff"
    before_cell = weight_row.find_all("td")[1].get_text(strip=True)
    after_cell = weight_row.find_all("td")[2].get_text(strip=True)
    assert before_cell == after_cell == "1.5 lb", (
        f"Expected both to be 1.5 lb, got {before_cell} -> {after_cell}"
    )


def test_item_update_with_retired_and_active_same_name(
    call, call_view, gm_connection, club, club_admin
):
    """Update with a retired and an active item of the same name:
    approve, then assert the active item changed."""
    # Create retired item with same name first
    retired = Item.objects.create(club=club, name="Dup", value_cp=100, retired=True)
    # Create active item with same name
    active = Item.objects.create(club=club, name="Dup", value_cp=200)

    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name="Dup",
        value_cp=999,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Approve
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    # Refresh both items
    retired.refresh_from_db()
    active.refresh_from_db()

    # Active item should have been updated
    assert active.value_cp == 999
    # Retired item should NOT have been updated
    assert retired.value_cp == 100


def test_item_update_validate_requires_bool_for_chance_pct(call, gm_connection, club):
    """chance_pct refuses bool."""
    item = Item.objects.create(club=club, name="Container", is_container=True, value_cp=100)
    other = Item.objects.create(club=club, name="Other", value_cp=50)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        slots=[{"chance_pct": True, "options": [{"item_id": other.pk}]}],
    )
    assert err
    assert "chance_pct must be an integer" in res["content"][0]["text"].lower()


def test_item_update_validate_requires_bool_for_unknown(call, gm_connection, club):
    """unknown requires bool, not string."""
    item = Item.objects.create(club=club, name="Container", is_container=True, value_cp=100)
    other = Item.objects.create(club=club, name="Other", value_cp=50)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        slots=[{"chance_pct": 100, "unknown": "false", "options": [{"item_id": other.pk}]}],
    )
    assert err
    assert "unknown must be a boolean" in res["content"][0]["text"].lower()


def test_item_update_validate_refuses_bool_qty_min(call, gm_connection, club):
    """qty_min refuses bool."""
    item = Item.objects.create(club=club, name="Container", is_container=True, value_cp=100)
    other = Item.objects.create(club=club, name="Other", value_cp=50)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        slots=[{"chance_pct": 100, "options": [{"item_id": other.pk, "qty_min": True}]}],
    )
    assert err
    assert "qty_min must be an integer" in res["content"][0]["text"].lower()


def test_item_update_validate_refuses_bool_weight(call, gm_connection, club):
    """weight refuses bool."""
    item = Item.objects.create(club=club, name="Container", is_container=True, value_cp=100)
    other = Item.objects.create(club=club, name="Other", value_cp=50)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        slots=[{"chance_pct": 100, "options": [{"item_id": other.pk, "weight": True}]}],
    )
    assert err
    assert "weight must be an integer" in res["content"][0]["text"].lower()


# =============================================================================
# Approve from the review page: it posts every saved payload key back
# =============================================================================


def _review_form(change, **overrides):
    """What the review page posts: one field_<key> per saved payload key.
    Converts weight_hundredth_lb to weight_lb for the form."""
    import json

    data = {}
    for key, value in change.payload.items():
        # Convert weight_hundredth_lb to weight_lb for form field name
        form_key = "weight_lb" if key == "weight_hundredth_lb" else key
        if isinstance(value, bool):
            if value:
                data[f"field_{form_key}"] = "on"
        elif isinstance(value, (list, dict)):
            data[f"field_{form_key}"] = json.dumps(value)
        else:
            # Convert weight value for form display
            if key == "weight_hundredth_lb" and value is not None:
                from items.weights import format_weight

                # format_weight returns "1.25 lb", we need just "1.25"
                data[f"field_{form_key}"] = format_weight(value, precision=2).replace(" lb", "")
            else:
                data[f"field_{form_key}"] = "" if value is None else value
    data.update(overrides)
    return data


@pytest.mark.parametrize("weight_lb, expected", [("1.25", 125), (None, None)])
def test_approve_item_create_from_review_form(
    call, call_view, gm_connection, club, club_admin, weight_lb, expected
):
    """Approving an item from the review page works, with or without a weight."""
    _, secret = gm_connection
    args = {"name": "Form Item", "value_cp": 50}
    if weight_lb is not None:
        args["weight_lb"] = weight_lb
    err, res = call(secret, "propose_item", **args)
    assert not err
    change = ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])

    resp = call_view(club_admin, "change_approve", club.slug, change.pk, _review_form(change))
    assert resp.status_code == 302, (
        [str(m) for m in resp.context["messages"]] if resp.status_code == 200 else ""
    )
    assert Item.objects.get(name="Form Item").weight_hundredth_lb == expected


def test_approve_item_create_with_edited_weight(call, call_view, gm_connection, club, club_admin):
    """The admin can change the saved weight (in pounds) while approving."""
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="Heavier", weight_lb="1.25")
    assert not err
    change = ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])

    form = _review_form(change, field_weight_lb="3.00")
    resp = call_view(club_admin, "change_approve", club.slug, change.pk, form)
    assert resp.status_code == 302
    assert Item.objects.get(name="Heavier").weight_hundredth_lb == 300


def test_approve_item_update_from_review_form(call, call_view, gm_connection, club, club_admin):
    """An item update with a weight can also be approved from the review page."""
    _, secret = gm_connection
    Item.objects.create(club=club, name="Lantern", value_cp=10)
    err, res = call(secret, "propose_item_update", name="Lantern", weight_lb="2.5")
    assert not err
    change = ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])

    resp = call_view(club_admin, "change_approve", club.slug, change.pk, _review_form(change))
    assert resp.status_code == 302, (
        [str(m) for m in resp.context["messages"]] if resp.status_code == 200 else ""
    )
    assert Item.objects.get(name="Lantern").weight_hundredth_lb == 250


# =============================================================================
# no_starting_equipment flag tests
# =============================================================================


def test_mcp_propose_item_with_no_starting_equipment(
    call, call_view, gm_connection, club, club_admin
):
    """MCP propose_item accepts no_starting_equipment and approve sets the flag."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Flagged Item",
        value_cp=100,
        no_starting_equipment=True,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Check payload has the flag
    change = ProposedChange.objects.get(pk=change_id)
    assert change.payload.get("no_starting_equipment") is True

    # Approve
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    # Item should have flag set
    item = Item.objects.get(name="Flagged Item")
    assert item.no_starting_equipment is True


def test_mcp_propose_item_without_no_starting_equipment_defaults_false(
    call, call_view, gm_connection, club, club_admin
):
    """MCP propose_item without no_starting_equipment defaults to False."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Normal Item",
        value_cp=100,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    change = ProposedChange.objects.get(pk=change_id)
    assert change.payload.get("no_starting_equipment") is False

    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    item = Item.objects.get(name="Normal Item")
    assert item.no_starting_equipment is False


def test_mcp_propose_item_update_flag_only_valid(call, call_view, gm_connection, club, club_admin):
    """MCP propose_item_update with only no_starting_equipment is valid."""
    item = Item.objects.create(club=club, name="Existing Item", value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        no_starting_equipment=True,
    )
    assert not err, f"Expected no error, got: {res}"
    change_id = res["structuredContent"]["proposed_change_id"]

    # Approve
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    item.refresh_from_db()
    assert item.no_starting_equipment is True


def test_mcp_propose_item_update_clear_flag(call, call_view, gm_connection, club, club_admin):
    """MCP propose_item_update with no_starting_equipment=False clears the flag."""
    item = Item.objects.create(
        club=club, name="Flagged Item", value_cp=100, no_starting_equipment=True
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        no_starting_equipment=False,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302

    item.refresh_from_db()
    assert item.no_starting_equipment is False


def test_mcp_propose_item_update_diff_shows_no_to_yes(
    call, call_view, gm_connection, club, club_admin
):
    """Diff for flag-only update shows No to Yes."""
    item = Item.objects.create(club=club, name="Existing Item", value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        no_starting_equipment=True,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    change = ProposedChange.objects.get(pk=change_id)
    kind = get_kind(change.kind)
    diff_rows = kind.diff(change)

    flag_row = next(r for r in diff_rows if r.label == "Not allowed as starting equipment")
    assert flag_row.before == "No"
    assert flag_row.after == "Yes"


def test_old_snapshot_without_key_does_not_raise_stale(
    call, call_view, gm_connection, club, club_admin
):
    """Old proposal snapshot without no_starting_equipment key does not
    raise 'changed since proposed'."""
    item = Item.objects.create(club=club, name="Old Item", value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        description="Updated description",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Manually remove no_starting_equipment from before snapshot to simulate old proposal
    change = ProposedChange.objects.get(pk=change_id)
    before_fields = change.before.get("fields", {})
    before_fields.pop("no_starting_equipment", None)
    change.before["fields"] = before_fields
    change.save(update_fields=["before"])

    # Approve should work (no stale error)
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302, (
        [str(m) for m in resp.context["messages"]] if resp.status_code == 200 else ""
    )

    item.refresh_from_db()
    assert item.description == "Updated description"


def test_real_flag_change_does_raise_stale(call, call_view, gm_connection, club, club_admin):
    """A real flag change after proposal raises 'changed since proposed'."""
    item = Item.objects.create(
        club=club, name="Flagged Item", value_cp=100, no_starting_equipment=False
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        description="Updated description",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Another admin changes the flag after proposal
    item.no_starting_equipment = True
    item.save()

    # Approve should fail with stale error
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 200  # Stays on page with error
    messages = [str(m) for m in resp.context["messages"]]
    assert any("changed since it was proposed" in m for m in messages)


def test_change_summary_shows_flag_only_update(call, call_view, gm_connection, club, club_admin):
    """change_summary for flag-only update names the field."""
    item = Item.objects.create(club=club, name="Existing Item", value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        no_starting_equipment=True,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    change = ProposedChange.objects.get(pk=change_id)
    kind = get_kind(change.kind)
    diff_rows = kind.diff(change)

    flag_row = next(r for r in diff_rows if r.label == "Not allowed as starting equipment")
    assert flag_row.before == "No"
    assert flag_row.after == "Yes"

    # Summary label should use SUMMARY_LABELS mapping
    from agent_access.change_kinds.item_update import SUMMARY_LABELS

    assert SUMMARY_LABELS["no_starting_equipment"] == "not allowed as starting equipment"


def test_preview_changed_list_includes_flag(call, call_view, gm_connection, club, club_admin):
    """Preview changed list includes the flag label."""
    item = Item.objects.create(club=club, name="Existing Item", value_cp=100)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        no_starting_equipment=True,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    from agent_access.previews import preview_for

    change = ProposedChange.objects.get(pk=change_id)
    preview = preview_for(change)
    assert preview is not None
    template, ctx = preview
    assert "Not allowed as starting equipment" in ctx["changed"]


def test_bundle_with_item_child_sets_flag(call, call_view, gm_connection, club, club_admin):
    """Bundle with an item child that sets the flag creates item with flag."""
    connection, secret = gm_connection
    from agent_access.change_kinds.bundle import propose_bundle

    bundle_change, created = propose_bundle(
        connection,
        [
            {
                "temp_id": "$item1",
                "kind": "item_create",
                "payload": {
                    "name": "Bundled Flagged Item",
                    "value_cp": 100,
                    "no_starting_equipment": True,
                },
            },
        ],
        note="Test bundle",
    )
    assert created

    # Approve the bundle
    resp = call_view(club_admin, "change_approve", club.slug, bundle_change.pk)
    assert resp.status_code == 302

    # Item should have flag set
    item = Item.objects.get(name="Bundled Flagged Item")
    assert item.no_starting_equipment is True


def test_undo_restores_flag_from_snapshot(call, call_view, gm_connection, club, club_admin):
    """Undo restores no_starting_equipment from before snapshot."""
    item = Item.objects.create(
        club=club, name="Flagged Item", value_cp=100, no_starting_equipment=False
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        no_starting_equipment=True,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Approve
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.no_starting_equipment is True

    # Undo
    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.no_starting_equipment is False


def test_undo_old_snapshot_without_key_keeps_current(
    call, call_view, gm_connection, club, club_admin
):
    """Undo with old snapshot (no key) keeps current flag value."""
    item = Item.objects.create(
        club=club, name="Flagged Item", value_cp=100, no_starting_equipment=False
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        description="Updated description",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Approve
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.description == "Updated description"

    # Another admin changes flag after approval
    item.no_starting_equipment = True
    item.save()

    # Manually remove no_starting_equipment from before snapshot to simulate old proposal
    change = ProposedChange.objects.get(pk=change_id)
    before_fields = change.before.get("fields", {})
    before_fields.pop("no_starting_equipment", None)
    change.before["fields"] = before_fields
    change.save(update_fields=["before"])

    # Undo should not fail and should not restore the flag (key missing from before)
    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    # Flag should remain True (not restored from old snapshot)
    assert item.no_starting_equipment is True
    # But description should be restored to original (empty string)
    assert item.description == ""


def test_comparable_fields_skips_flag_for_old_snapshot():
    """comparable_fields drops no_starting_equipment only when recorded lacks it."""
    from agent_access.change_kinds.item import comparable_fields

    recorded = {"name": "Test", "is_container": False}
    current = {"name": "Test", "is_container": False, "no_starting_equipment": True}
    assert comparable_fields(recorded, current) == {"name": "Test", "is_container": False}

    current_different = {"name": "Test", "is_container": True, "no_starting_equipment": True}
    assert comparable_fields(recorded, current_different) != recorded

    # Recorded has the key: nothing is dropped
    recorded_with_key = {"name": "Test", "no_starting_equipment": True}
    current_without = {"name": "Test"}
    assert comparable_fields(recorded_with_key, current_without) == {"name": "Test"}

    # comparable_fields drops weight_units when recorded lacks it
    recorded_no_wu = {"name": "Test", "weight_hundredth_lb": 100}
    current_with_wu = {"name": "Test", "weight_hundredth_lb": 100, "weight_units": 20}
    assert comparable_fields(recorded_no_wu, current_with_wu) == {
        "name": "Test",
        "weight_hundredth_lb": 100,
    }

    # recorded has weight_units: nothing dropped
    recorded_with_wu = {"name": "Test", "weight_units": 1}
    current_with_wu2 = {"name": "Test", "weight_units": 20}
    assert comparable_fields(recorded_with_wu, current_with_wu2) == {
        "name": "Test",
        "weight_units": 20,
    }


def test_item_update_undo_old_snapshot_no_weight_units(
    call, call_view, gm_connection, club, club_admin
):
    """Undo with an old snapshot (no weight_units key) keeps the current weight_units value."""
    item = Item.objects.create(
        club=club, name="Weighted Item", value_cp=100, weight_hundredth_lb=200
    )
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        name=item.name,
        weight_lb="1.50",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Approve
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.weight_hundredth_lb == 150

    # Another admin changes weight_units after approval
    item.weight_units = 5
    item.save()

    # Manually remove weight_units from before snapshot to simulate old proposal
    change = ProposedChange.objects.get(pk=change_id)
    before_fields = change.before.get("fields", {})
    before_fields.pop("weight_units", None)
    change.before["fields"] = before_fields
    change.save(update_fields=["before"])

    # Undo should not fail and should not reset weight_units (key missing from before)
    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    # weight_units should remain 5 (not restored from old snapshot)
    assert item.weight_units == 5
    # But weight should be restored to original (200)
    assert item.weight_hundredth_lb == 200


def test_item_create_undo_old_applied_no_weight_units(
    call, call_view, gm_connection, club, club_admin
):
    """Undo of item_create with old applied snapshot (no weight_units key) still works."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Undo Weighted Item",
        value_cp=100,
        weight_lb="1.00",
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]

    # Approve
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item = Item.objects.get(club=club, name="Undo Weighted Item")
    assert item.weight_units == 1  # default

    # Manually remove weight_units from applied snapshot to simulate old proposal
    change = ProposedChange.objects.get(pk=change_id)
    applied_fields = change.applied.get("fields", {})
    applied_fields.pop("weight_units", None)
    change.applied["fields"] = applied_fields
    change.save(update_fields=["applied"])

    # Undo should still work (default missing weight_units to 1 for comparison)
    resp = call_view(club_admin, "change_undo", club.slug, change_id)
    assert resp.status_code == 302
    assert not Item.objects.filter(club=club, name="Undo Weighted Item").exists()


# =============================================================================
# item_create: weight_units validation
# =============================================================================


def test_item_create_refuses_weight_units_zero(call, gm_connection, club):
    """propose_item refuses weight_units=0."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Weight Units",
        value_cp=100,
        weight_units=0,
    )
    assert err
    assert "weight_units" in str(res["content"][0]).lower()


def test_item_create_refuses_non_stacked_with_weight_units_gt_1(call, gm_connection, club):
    """propose_item refuses a non-stacked item with weight_units > 1."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Bad Non Stacked",
        value_cp=100,
        is_stacked=False,
        weight_units=20,
    )
    assert err
    assert "weight_units" in str(res["content"][0]).lower()


def test_item_create_stacked_with_weight_units(call, call_view, gm_connection, club, club_admin):
    """propose_item accepts weight_units for stacked items."""
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Stacked Arrows",
        value_cp=100,
        is_stacked=True,
        unit_name="arrow",
        weight_lb="1.00",
        weight_units=20,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item = Item.objects.get(name="Stacked Arrows")
    assert item.weight_units == 20
    assert item.weight_hundredth_lb == 100


# =============================================================================
# item_update: weight_units handling
# =============================================================================


def test_item_update_weight_units_on_unstack(call, call_view, gm_connection, club, club_admin):
    """propose_item_update resets weight_units to 1 when unstacking."""
    item = Item.objects.create(
        club=club,
        name="Stacked Item",
        is_stacked=True,
        unit_name="arrow",
        weight_hundredth_lb=100,
        weight_units=20,
    )

    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        item_id=item.pk,
        name="Stacked Item",
        is_stacked=False,
        unit_name="",
        weight_units=1,
    )
    assert not err, res.get("content", [])
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert not item.is_stacked
    assert item.weight_units == 1


def test_item_update_weight_units_kept_on_stacked(call, call_view, gm_connection, club, club_admin):
    """propose_item_update keeps weight_units when item stays stacked."""
    item = Item.objects.create(
        club=club,
        name="Stacked Item",
        is_stacked=True,
        unit_name="arrow",
        weight_hundredth_lb=100,
        weight_units=20,
    )

    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        item_id=item.pk,
        name="Stacked Item",
        is_stacked=True,
        unit_name="arrow",
        weight_lb="2.00",
        weight_units=40,
    )
    assert not err
    change_id = res["structuredContent"]["proposed_change_id"]
    resp = call_view(club_admin, "change_approve", club.slug, change_id)
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.weight_units == 40
    assert item.weight_hundredth_lb == 200


def test_item_update_refuses_weight_units_zero(call, call_view, gm_connection, club, club_admin):
    """propose_item_update refuses weight_units = 0."""
    item = Item.objects.create(
        club=club,
        name="Stacked Item",
        is_stacked=True,
        unit_name="arrow",
        weight_hundredth_lb=100,
        weight_units=20,
    )

    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        item_id=item.pk,
        name="Stacked Item",
        weight_units=0,
    )
    assert err
    assert "weight_units" in str(res["content"][0]["text"]).lower()


def test_item_update_refuses_non_stacked_wu_20(call, call_view, gm_connection, club, club_admin):
    """propose_item_update refuses a non-stacked item with weight_units other than 1."""
    item = Item.objects.create(
        club=club,
        name="Normal Item",
        is_stacked=False,
        weight_hundredth_lb=250,
    )

    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item_update",
        item_id=item.pk,
        name="Normal Item",
        is_stacked=False,
        unit_name="",
        weight_units=20,
    )
    assert err
    assert "non-stacked" in str(res["content"][0]["text"]).lower()


# =============================================================================
# describe_mcp shows weight_units
# =============================================================================


def test_describe_mcp_shows_weight_units(describe_via_mcp, gm_connection, club):
    """describe_mcp includes weight_units in propose_item fields."""
    _, secret = gm_connection
    err, data = describe_via_mcp(secret, tool="propose_item")
    assert not err
    item_fields = {f["name"]: f for f in data["tool"]["fields"]}
    assert "weight_units" in item_fields
    assert item_fields["weight_units"]["default"] == 1
    assert item_fields["weight_units"]["type"] == "integer"
