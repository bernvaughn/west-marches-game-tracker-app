"""The retire-with-replacement service: checks, preview, swap, notices, swap back."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Membership, User
from downtime.tests.factories import make_adventure
from items.models import Item
from items.replacement import (
    ReplacementError,
    ReplacementSpec,
    check_replacement,
    replacement_preview,
    retire_with_replacement,
    swap_back,
)
from items.tests.factories import add_slot, make_container, make_enchantment
from ledger.models import LedgerEntry
from ledger.services import Line, item_quantities, record
from player_characters.models import Character, ItemNote, JunkMark
from player_items.models import PlayerNotice

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("U711"),
    pytest.mark.story("A99"),
]


def make_character(club, name, owner=None):
    if owner is None:
        user = User.objects.create_user(f"{name}@example.com", password="pw", display_name=name)
        owner = Membership.objects.create(user=user, club=club)
    return Character.objects.create(club=club, owner=owner, name=name)


def give(character, item, qty):
    record(character, "award", [Line(item=item, quantity=qty)])


def make_item(club, name, **kw):
    return Item.objects.create(club=club, name=name, value_cp=kw.pop("value_cp", 100), **kw)


def spec(item):
    return ReplacementSpec(item=item)


def assert_refused(club, old, replacement_spec, match, actor):
    with pytest.raises(ReplacementError, match=match):
        check_replacement(club, old, replacement_spec)
    entries = LedgerEntry.objects.count()
    with pytest.raises(ReplacementError, match=match):
        retire_with_replacement(club, old, replacement_spec, actor)
    old.refresh_from_db()
    assert old.retired is False
    assert LedgerEntry.objects.count() == entries
    assert PlayerNotice.objects.count() == 0


@pytest.fixture
def old(club):
    return make_item(club, "Old Sword", value_cp=1500)


@pytest.fixture
def new(club):
    return make_item(club, "New Sword", value_cp=2500)


def test_swaps_every_holder_one_for_one(club, club_admin, old, new, character):
    other = make_character(club, "Bram")
    dead = make_character(club, "Cato")
    give(character, old, 3)
    give(other, old, 1)
    give(dead, old, 2)
    result = retire_with_replacement(club, old, spec(new), club_admin)
    old.refresh_from_db()
    assert old.retired is True
    for c, qty in ((character, 3), (other, 1), (dead, 2)):
        assert item_quantities(c) == {new.pk: qty}
    assert result["replacement_id"] == new.pk
    assert result["replacement_created"] is False
    assert sorted(h["quantity"] for h in result["holders"]) == [1, 2, 3]


def test_one_adjustment_entry_per_holder_names_both_items_and_moves_no_coins(
    club, club_admin, old, new, character
):
    other = make_character(club, "Bram")
    give(character, old, 3)
    give(other, old, 1)
    before = LedgerEntry.objects.count()
    result = retire_with_replacement(club, old, spec(new), club_admin, via_agent=True)
    entries = LedgerEntry.objects.exclude(kind="award")
    assert LedgerEntry.objects.count() - before == 2
    assert {e.kind for e in entries} == {"adjustment"}
    assert {e.pk for e in entries} == {h["entry_id"] for h in result["holders"]}
    for entry in entries:
        assert entry.note == 'Replaced "Old Sword" with "New Sword" (the old item was retired).'
        assert entry.created_by == club_admin
        assert entry.via_agent is True
        lines = list(entry.lines.order_by("id"))
        assert [(line.item, line.coins) for line in lines] == [(old, 0), (new, 0)]
        assert lines[0].quantity == -lines[1].quantity


def test_notice_one_per_player_also_for_two_holders(club, club_admin, old, new, character):
    second = make_character(club, "Aria Two", owner=character.owner)
    other = make_character(club, "Bram")
    for c in (character, second, other):
        give(c, old, 1)
    retire_with_replacement(club, old, spec(new), club_admin)
    notices = {n.membership_id: n for n in PlayerNotice.objects.all()}
    assert len(notices) == 2
    shared = notices[character.owner_id]
    assert shared.kind == PlayerNotice.Kind.GENERIC
    assert shared.character_id is None
    assert shared.text == 'Your "Old Sword" is now "New Sword" in the catalogue (Aria, Aria Two).'
    single = notices[other.owner_id]
    assert single.character_id == other.pk
    assert single.text.endswith("(Bram).")


def test_no_holders_writes_no_entry_and_no_notice(club, club_admin, old, new):
    result = retire_with_replacement(club, old, spec(new), club_admin)
    assert result["holders"] == []
    assert LedgerEntry.objects.count() == 0
    assert PlayerNotice.objects.count() == 0


def test_refuses_retired_replacement(club, club_admin, old, new):
    new.retired = True
    new.save()
    assert_refused(club, old, spec(new), "retired", club_admin)


def test_refuses_same_item(club, club_admin, old):
    assert_refused(club, old, spec(old), "retiring", club_admin)


def test_refuses_other_club(club, other_club, club_admin, old):
    foreign = make_item(other_club, "Foreign Sword")
    assert_refused(club, old, spec(foreign), "another club", club_admin)


def test_refuses_enchantment_that_does_not_fit(club, club_admin, old):
    base = make_item(club, "Cloak", rarity="rare")
    enchantment = make_enchantment(club)
    assert_refused(
        club, old, ReplacementSpec(base=base, enchantment=enchantment), "magic", club_admin
    )


def test_refuses_enchanted_spec_made_from_the_old_item(club, club_admin, old):
    enchantment = make_enchantment(club)
    assert_refused(
        club,
        old,
        ReplacementSpec(base=old, enchantment=enchantment),
        "cannot be made from",
        club_admin,
    )


def test_refuses_enchanted_spec_that_is_the_old_item(club, club_admin):
    from items.enchanting import get_or_create_generated_item

    base = make_item(club, "Dagger")
    enchantment = make_enchantment(club)
    generated = get_or_create_generated_item(base, enchantment)
    assert_refused(
        club, generated, ReplacementSpec(base=base, enchantment=enchantment), "retiring", club_admin
    )


def test_refuses_replacement_made_from_the_old_item(club, club_admin, old):
    from items.enchanting import get_or_create_generated_item

    generated = get_or_create_generated_item(old, make_enchantment(club))
    assert_refused(club, old, spec(generated), "made from", club_admin)


def test_refuses_stacked_mismatch(club, club_admin, old):
    stacked = make_item(club, "Arrows", is_stacked=True, unit_name="arrow")
    assert_refused(club, old, spec(stacked), "count differently", club_admin)


def test_refuses_container_mismatch(club, club_admin, old):
    box = make_container(club, "Box")
    assert_refused(club, old, spec(box), "container", club_admin)


def test_refuses_replacement_that_leaves_behind_the_old_item(club, club_admin, old):
    chain_end = make_item(club, "Shard", leaves_behind=old)
    holder = make_item(club, "Flask", leaves_behind=chain_end)
    assert_refused(club, old, spec(holder), "leaves behind", club_admin)


def test_refuses_when_old_is_starting_equipment_and_new_is_not_allowed(club, club_admin, old):
    from character_options.models import CharacterClass
    from starting_equipment.models import (
        StartingEquipmentClassEntry,
        StartingEquipmentClassLine,
        StartingEquipmentTemplate,
    )

    template = StartingEquipmentTemplate.objects.create(club=club, name="Default")
    entry = StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=CharacterClass.objects.create(club=club, name="Fighter"),
        min_level=1,
        max_level=20,
        coins_cp=0,
    )
    StartingEquipmentClassLine.objects.create(class_entry=entry, item=old)
    blocked = make_item(club, "Cursed Sword", no_starting_equipment=True)
    assert_refused(club, old, spec(blocked), "starting equipment", club_admin)
    base = make_item(club, "Dagger")
    enchantment = make_enchantment(club, no_starting_equipment=True)
    assert_refused(
        club, old, ReplacementSpec(base=base, enchantment=enchantment), "starting", club_admin
    )


def test_refuses_when_old_gates_an_adventure_choice(club, club_admin, old, new):
    from downtime.models import DowntimeAction

    action = DowntimeAction.objects.create(club=club, name="Watchtower", cost=1, description="x")
    make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated",
                    "gate": {"item_id": old.pk},
                    "goes_to": {"outcome": {"entries": []}},
                }
            ],
        },
    )
    assert_refused(club, old, spec(new), "Gated", club_admin)


def test_enchanted_spec_makes_the_item_then_reuses_it(club, club_admin, old, character):
    base = make_item(club, "Dagger", value_cp=200)
    enchantment = make_enchantment(club, flat_cp=1000)
    other_old = make_item(club, "Other Old")
    give(character, old, 2)
    give(character, other_old, 1)
    made = retire_with_replacement(
        club, old, ReplacementSpec(base=base, enchantment=enchantment), club_admin
    )
    assert made["replacement_created"] is True
    generated = Item.objects.get(pk=made["replacement_id"])
    assert generated.name == "Dagger +1"
    reused = retire_with_replacement(
        club, other_old, ReplacementSpec(base=base, enchantment=enchantment), club_admin
    )
    assert reused["replacement_created"] is False
    assert reused["replacement_id"] == generated.pk
    assert item_quantities(character) == {generated.pk: 3}


def test_preview_lists_holders_places_and_prices(club, old, new, character):
    give(character, old, 3)
    JunkMark.objects.create(character=character, item=old, quantity=1)
    shop = make_container(club, "Unused")  # an item in the club, not a place
    add_slot(shop, [old])
    preview = replacement_preview(club, old, spec(new))
    assert preview["holders"] == 1
    assert preview["copies"] == 3
    assert preview["old_price"] == "15 gp"
    assert preview["new_price"] == "25 gp"
    assert preview["replacement_name"] == "New Sword"
    assert preview["problems"] == []
    labels = {p["label"]: p["count"] for p in preview["places"]}
    assert labels["Player stalls"] == 1
    assert labels["Possible contents of containers"] == 1


def test_preview_prices_an_enchanted_spec_that_does_not_exist_yet(club, old):
    base = make_item(club, "Dagger", value_cp=200)
    enchantment = make_enchantment(club, flat_cp=1000)
    preview = replacement_preview(club, old, ReplacementSpec(base=base, enchantment=enchantment))
    assert preview["replacement_name"] == "Dagger +1"
    assert preview["new_price"] == "12 gp"
    assert preview["problems"] == []
    assert not Item.objects.filter(name="Dagger +1").exists()


def test_preview_reports_the_refusal(club, old):
    preview = replacement_preview(club, old, spec(old))
    assert preview["problems"] == ["The replacement is the item you are retiring."]


def test_a_failure_in_the_middle_rolls_everything_back(
    club, club_admin, old, new, character, monkeypatch
):
    give(character, old, 2)
    entries = LedgerEntry.objects.count()

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("items.replacement._move_references", boom)
    with pytest.raises(RuntimeError):
        retire_with_replacement(club, old, spec(new), club_admin)
    old.refresh_from_db()
    assert old.retired is False
    assert LedgerEntry.objects.count() == entries
    assert item_quantities(character) == {old.pk: 2}
    assert PlayerNotice.objects.count() == 0


def _swap_queries(club, club_admin, holders):
    old = make_item(club, f"Old {holders}")
    new = make_item(club, f"New {holders}")
    for i in range(holders):
        c = make_character(club, f"H{holders}-{i}")
        give(c, old, 2)
        JunkMark.objects.create(character=c, item=old, quantity=1)
        ItemNote.objects.create(character=c, item=old, text="mine")
    with CaptureQueriesContext(connection) as ctx:
        record_ = retire_with_replacement(club, old, spec(new), club_admin)
    with CaptureQueriesContext(connection) as back:
        swap_back(club, old, new, record_, club_admin)
    return len(ctx), len(back)


def test_query_count_is_the_same_for_two_and_eight_holders(club, club_admin):
    assert _swap_queries(club, club_admin, 2) == _swap_queries(club, club_admin, 8)


def test_swap_back_counts_sold_and_consumed_copies_as_skipped(
    club, club_admin, old, new, character
):
    other = make_character(club, "Bram")
    give(character, old, 3)
    give(other, old, 2)
    result = retire_with_replacement(club, old, spec(new), club_admin)
    record(character, "consumed", [Line(item=new, quantity=-2)])
    record(other, "sale", [Line(item=new, quantity=-2, coins=10)])
    PlayerNotice.objects.all().delete()
    back = swap_back(club, old, new, result, club_admin)
    assert back["swapped_back"] == 1
    assert back["skipped"] == 4
    assert "skipped" in back["note"]
    assert item_quantities(character) == {old.pk: 1}
    assert item_quantities(other) == {}
    reversal = LedgerEntry.objects.get(kind="reversal")
    swap_entry = next(h["entry_id"] for h in result["holders"] if h["character_id"] == character.pk)
    assert reversal.reverses_id == swap_entry
    assert reversal.character == character
    notices = PlayerNotice.objects.all()
    assert [n.membership_id for n in notices] == [character.owner_id]


def test_swap_back_returns_everything_when_nothing_was_used(club, club_admin, old, new, character):
    give(character, old, 3)
    result = retire_with_replacement(club, old, spec(new), club_admin)
    back = swap_back(club, old, new, result, club_admin)
    assert (back["swapped_back"], back["skipped"]) == (3, 0)
    assert item_quantities(character) == {old.pk: 3}


def test_swap_back_moves_the_noted_rows_back(club, club_admin, old, new, character):
    give(character, old, 1)
    note = ItemNote.objects.create(character=character, item=old, text="mine")
    mark = JunkMark.objects.create(character=character, item=old, quantity=1)
    result = retire_with_replacement(club, old, spec(new), club_admin)
    note.refresh_from_db()
    assert note.item_id == new.pk
    swap_back(club, old, new, result, club_admin)
    note.refresh_from_db()
    mark.refresh_from_db()
    assert note.item_id == old.pk
    assert mark.item_id == old.pk
