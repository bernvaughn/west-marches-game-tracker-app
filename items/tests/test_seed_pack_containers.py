"""Tests for the seed_pack_containers management command."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from items.containers import roll_container, validate_container_config
from items.management.commands.seed_pack_containers import PACKS
from items.models import ContainerSlot, ContainerSlotOption, Item
from items.opening import open_container
from items.pack_seeding import slot_options
from ledger.models import LedgerEntry
from ledger.services import Line, available_items, record

pytestmark = [pytest.mark.django_db]


def test_seed_command_creates_content_items_slots_and_options(club):
    """Command creates missing content items, sets is_container, builds slots."""
    # Create the pack item but no content items
    pack = Item.objects.create(club=club, name="Diplomat's Pack", value_cp=3900)

    out = StringIO()
    call_command("seed_pack_containers", "--club", club.slug, stdout=out)

    pack.refresh_from_db()
    assert pack.is_container is True

    slots = list(pack.slots.order_by("position"))
    expected = PACKS["Diplomat's Pack"]
    # Diplomat's Pack now has 12 slots (two case slots)
    assert len(slots) == len(expected) == 12

    # Walk slots with slot_options: fixed slots have 1 option, case slots have 2
    for slot, entry in zip(slots, expected, strict=True):
        assert slot.chance_pct == 100
        assert slot.unknown is False
        opts = list(slot.options.all())
        options = slot_options(entry)
        assert len(opts) == len(options)
        for opt, (name, qty_min, qty_max, _value, _symbol) in zip(opts, options, strict=True):
            assert opt.item == Item.objects.get(club=club, name=name)
            assert opt.qty_min == qty_min == qty_max == opt.qty_max
    # Oil is at index 7 (two case slots before it); SRD 5.2.1 gives 4 flasks
    oil = slots[7].options.get()
    assert oil.item.name == "Oil (flask)" and oil.qty_min == 4

    # Validate
    validate_container_config(pack)

    # Roll works
    roll = roll_container(pack)
    assert len(roll.slots) == 12
    for outcome in roll.slots:
        assert outcome.hit is True
        assert outcome.item_id is not None
        assert outcome.qty >= 1

    assert "configured" in out.getvalue()
    assert "Diplomat's Pack" in out.getvalue()


def test_seed_command_idempotent(club):
    """Second run adds no items, slots or options."""
    pack = Item.objects.create(club=club, name="Diplomat's Pack", value_cp=3900)

    # First run
    out1 = StringIO()
    call_command("seed_pack_containers", "--club", club.slug, stdout=out1)

    item_count_1 = Item.objects.filter(club=club).count()
    slot_count_1 = ContainerSlot.objects.filter(container=pack).count()
    option_count_1 = ContainerSlotOption.objects.filter(slot__container=pack).count()

    # Second run
    out2 = StringIO()
    call_command("seed_pack_containers", "--club", club.slug, stdout=out2)

    item_count_2 = Item.objects.filter(club=club).count()
    slot_count_2 = ContainerSlot.objects.filter(container=pack).count()
    option_count_2 = ContainerSlotOption.objects.filter(slot__container=pack).count()

    assert item_count_2 == item_count_1
    assert slot_count_2 == slot_count_1
    assert option_count_2 == option_count_1
    assert "already configured" in out2.getvalue()


def test_seed_command_reuses_existing_content_items(club):
    """Reuses existing content items by case-insensitive name."""
    Item.objects.create(club=club, name="Diplomat's Pack", value_cp=3900)
    # Pre-create one content item
    fine_clothes = Item.objects.create(club=club, name="Fine Clothes", value_cp=999, symbol="👕")
    original_pk = fine_clothes.pk

    call_command("seed_pack_containers", "--club", club.slug)

    # Should reuse the same item (case-insensitive match)
    fine_clothes.refresh_from_db()
    assert fine_clothes.pk == original_pk
    # Value should not be overwritten
    assert fine_clothes.value_cp == 999


def test_seed_command_skips_packs_not_in_catalogue(club):
    """Packs absent from the club are skipped; no pack item created."""
    # Don't create any pack items

    out = StringIO()
    call_command("seed_pack_containers", "--club", club.slug, stdout=out)

    # No items should be created at all
    assert Item.objects.filter(club=club).count() == 0
    assert "not in catalogue" in out.getvalue()


def test_seed_command_does_not_overwrite_admin_edited_pack(club):
    """Pack that already has slots is skipped (admin edits preserved)."""
    pack = Item.objects.create(club=club, name="Diplomat's Pack", value_cp=3900, is_container=True)
    # Admin already added a custom slot
    from items.tests.factories import add_slot

    custom_item = Item.objects.create(club=club, name="Custom Item", value_cp=100)
    add_slot(pack, [(custom_item, 5, 5, 1)], chance_pct=50, position=0)

    out = StringIO()
    call_command("seed_pack_containers", "--club", club.slug, stdout=out)

    pack.refresh_from_db()
    slots = list(pack.slots.all())
    # Should still have only the admin's slot
    assert len(slots) == 1
    assert slots[0].chance_pct == 50
    assert slots[0].options.first().item == custom_item
    assert "already configured" in out.getvalue()


def test_seed_command_touches_only_named_club(club, other_club):
    """Items in other clubs are not affected."""
    pack1 = Item.objects.create(club=club, name="Diplomat's Pack", value_cp=3900)
    pack2 = Item.objects.create(club=other_club, name="Diplomat's Pack", value_cp=3900)

    call_command("seed_pack_containers", "--club", club.slug)

    pack1.refresh_from_db()
    pack2.refresh_from_db()

    assert pack1.is_container is True
    assert pack1.slots.exists()
    assert pack2.is_container is False
    assert not pack2.slots.exists()


def test_seed_command_no_ledger_writes_keeps_inventory(club, character):
    """Command writes no ledger rows and keeps inventory intact."""
    pack = Item.objects.create(club=club, name="Diplomat's Pack", value_cp=3900)
    # Give the character 2 packs via ledger
    record(character=character, kind="award", lines=[Line(item=pack, quantity=2)], note="test")

    ledger_before = LedgerEntry.objects.count()
    # Check inventory via ledger
    from ledger.services import item_quantities

    inv_before = item_quantities(character).get(pack, 0)

    call_command("seed_pack_containers", "--club", club.slug)

    ledger_after = LedgerEntry.objects.count()
    inv_after = item_quantities(character).get(pack, 0)

    assert ledger_after == ledger_before
    assert inv_after == inv_before


def test_seed_command_dry_run_leaves_db_unchanged(club):
    """--dry-run makes no persistent changes."""
    pack = Item.objects.create(club=club, name="Diplomat's Pack", value_cp=3900)

    out = StringIO()
    call_command("seed_pack_containers", "--club", club.slug, "--dry-run", stdout=out)

    pack.refresh_from_db()
    assert pack.is_container is False
    assert not pack.slots.exists()
    assert Item.objects.filter(club=club, name="Fine Clothes").count() == 0
    assert "Rolled back" in out.getvalue() or "Dry run" in out.getvalue()


def test_seed_command_unknown_club_raises_error():
    """Unknown club slug raises CommandError."""
    with pytest.raises(CommandError) as exc:
        call_command("seed_pack_containers", "--club", "nonexistent")
    assert "does not exist" in str(exc.value)


def test_seed_command_missing_club_arg_raises_error():
    """Missing --club argument raises error."""
    with pytest.raises(CommandError) as exc:
        call_command("seed_pack_containers")
    assert "required" in str(exc.value).lower() or "club" in str(exc.value).lower()


def test_seed_command_all_packs_pass_validation(club):
    """Every seeded pack passes validate_container_config."""
    # Create all pack items
    for pack_name in [
        "Diplomat's Pack",
        "Explorer's Pack",
        "Priest's Pack",
        "Dungeoneer's Pack",
        "Burglar's Pack",
        "Scholar's Pack",
        "Entertainer's Pack",
    ]:
        Item.objects.create(club=club, name=pack_name, value_cp=1000)

    call_command("seed_pack_containers", "--club", club.slug)

    for pack_name in [
        "Diplomat's Pack",
        "Explorer's Pack",
        "Priest's Pack",
        "Dungeoneer's Pack",
        "Burglar's Pack",
        "Scholar's Pack",
        "Entertainer's Pack",
    ]:
        pack = Item.objects.get(club=club, name=pack_name)
        validate_container_config(pack)  # Should not raise

    # The Entertainer's Pack is the SRD 5.2.1 list: no lute, a Bell and a Bullseye Lantern
    entertainer_pack = Item.objects.get(club=club, name="Entertainer's Pack")
    all_names = [o.item.name for s in entertainer_pack.slots.all() for o in s.options.all()]
    assert "Lute (Musical Instrument)" not in all_names
    assert "Bell" in all_names and "Lantern, Bullseye" in all_names

    # Verify Diplomat's Pack case slots
    diplomat_pack = Item.objects.get(club=club, name="Diplomat's Pack")
    case_slot_1 = diplomat_pack.slots.get(position=1)
    case_slot_2 = diplomat_pack.slots.get(position=2)
    for case_slot in [case_slot_1, case_slot_2]:
        assert case_slot.chance_pct == 100
        assert case_slot.unknown is False
        opts = list(case_slot.options.all())
        assert len(opts) == 2
        names = {o.item.name for o in opts}
        assert names == {"Map Case", "Scroll Case"}
        for o in opts:
            assert o.qty_min == 1 == o.qty_max
            assert o.weight == 1
            assert o.item.value_cp == 100
    # No "Map or Scroll Case" item or option exists
    old_names = ["Map or Scroll Case", "Case, Map or Scroll"]
    assert not Item.objects.filter(club=club, name__in=old_names).exists()


def test_seed_command_existing_owner_can_open(club, character, player):
    """Character who owned the pack before seeding can open it (if open_container exists)."""
    pack = Item.objects.create(club=club, name="Diplomat's Pack", value_cp=3900)
    # Give the character 1 pack via ledger
    record(character=character, kind="award", lines=[Line(item=pack, quantity=1)], note="test")

    call_command("seed_pack_containers", "--club", club.slug)

    pack.refresh_from_db()
    assert pack.is_container is True
    assert pack.slots.count() == 12  # Diplomat's Pack now has 12 slots

    opening = open_container(character, pack, player)
    assert opening.container == pack
    assert opening.character == character
    assert opening.result  # Has per-slot outcomes
    # The pack is used up and its contents are in the inventory.
    held = available_items(character)
    assert held.get(pack.pk, 0) == 0
    assert held[Item.objects.get(club=club, name="Paper (one sheet)").pk] == 5


SRD_521_PACKS = {
    "Burglar's Pack": {
        "Backpack": 1,
        "Ball Bearings": 1000,
        "Bell": 1,
        "Candle": 10,
        "Crowbar": 1,
        "Lantern, Hooded": 1,
        "Oil (flask)": 7,
        "Ration": 5,
        "Rope": 1,
        "Tinderbox": 1,
        "Waterskin": 1,
    },
    "Dungeoneer's Pack": {
        "Backpack": 1,
        "Caltrops": 20,
        "Crowbar": 1,
        "Oil (flask)": 2,
        "Ration": 10,
        "Rope": 1,
        "Tinderbox": 1,
        "Torch": 10,
        "Waterskin": 1,
    },
    "Entertainer's Pack": {
        "Backpack": 1,
        "Bedroll": 1,
        "Bell": 1,
        "Lantern, Bullseye": 1,
        "Costume": 3,
        "Mirror": 1,
        "Oil (flask)": 8,
        "Ration": 9,
        "Tinderbox": 1,
        "Waterskin": 1,
    },
    "Explorer's Pack": {
        "Backpack": 1,
        "Bedroll": 1,
        "Oil (flask)": 2,
        "Ration": 10,
        "Rope": 1,
        "Tinderbox": 1,
        "Torch": 10,
        "Waterskin": 1,
    },
    "Priest's Pack": {
        "Backpack": 1,
        "Blanket": 1,
        "Holy Water": 1,
        "Lamp": 1,
        "Ration": 7,
        "Robe": 1,
        "Tinderbox": 1,
    },
    "Scholar's Pack": {
        "Backpack": 1,
        "Book": 1,
        "Ink (1 oz)": 1,
        "Ink Pen": 1,
        "Lamp": 1,
        "Oil (flask)": 10,
        "Parchment (one sheet)": 10,
        "Tinderbox": 1,
    },
}


@pytest.fixture
def fresh_club(club):
    from accounts.club_seeding import seed_new_club

    seed_new_club(club)
    return club


@pytest.mark.story("U112")
def test_new_club_packs_hold_srd_521_contents(fresh_club):
    """Each pack of a new club opens into the SRD 5.2.1 list with the right counts."""
    for pack_name, expected in SRD_521_PACKS.items():
        pack = Item.objects.get(club=fresh_club, name=pack_name)
        got = {}
        for slot in pack.slots.all():
            for opt in slot.options.all():
                got[opt.item.name] = opt.qty_min
        assert got == expected, pack_name
    diplomat = Item.objects.get(club=fresh_club, name="Diplomat's Pack")
    got = {o.item.name: o.qty_min for s in diplomat.slots.all() for o in s.options.all()}
    assert got["Ink Pen"] == 5 and got["Oil (flask)"] == 4 and got["Tinderbox"] == 1
    assert got["Parchment (one sheet)"] == 5


@pytest.mark.story("U112")
def test_new_club_has_no_pack_only_duplicates(fresh_club):
    """Pack contents use the catalogue items; no pack-only twins are created."""
    names = set(Item.objects.filter(club=fresh_club).values_list("name", flat=True))
    for old in (
        "Ball bearings (1,000)",
        "Hooded lantern",
        "Hempen rope (50 ft)",
        "String (10 ft)",
        "Parchment (10 sheets)",
        "Alms box",
        "Censer",
        "Piton",
    ):
        assert old not in names


@pytest.mark.story("U112")
def test_new_club_bell_costs_one_gold_and_stacks_stay_stacked(fresh_club):
    assert Item.objects.get(club=fresh_club, name="Bell").value_cp == 100
    for name in ("Ball Bearings", "Caltrops"):
        assert Item.objects.get(club=fresh_club, name=name).is_stacked


@pytest.mark.story("U112")
def test_pack_content_prices_match_the_general_store(fresh_club):
    from shops.gear import GENERAL_STORE_GEAR

    gear = {g.name: g for g in GENERAL_STORE_GEAR}
    for contents in PACKS.values():
        for slot in contents:
            for name, _lo, _hi, value_cp, _symbol in slot_options(slot):
                assert gear[name].value_cp == value_cp, name
