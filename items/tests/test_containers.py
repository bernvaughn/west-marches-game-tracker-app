"""Tests for the container contract (C0)."""

import json
import random
import sqlite3

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from items.containers import (
    PreviewOption,
    coin_preview_row,
    loot_preview,
    roll_container,
    validate_container_config,
)
from items.models import ContainerOpening, ContainerSlot, ContainerSlotOption, Item
from items.services import item_is_referenced
from items.tests.factories import add_slot, make_coin_bag, make_container
from ledger.models import AppendOnlyError, LedgerEntry, LedgerLine
from ledger.services import Line, record

pytestmark = [pytest.mark.story("C0"), pytest.mark.django_db]


class StubRNG:
    """Deterministic rng that consumes a pre-defined list of draws."""

    def __init__(self, draws):
        self.draws = list(draws)

    def randint(self, a, b):
        return self.draws.pop(0)

    def randrange(self, n):
        return self.draws.pop(0)


# ---------------------------------------------------------------------------
# roll_container
# ---------------------------------------------------------------------------


def test_roll_fixed_slot_always_hits(diplomats_pack):
    roll = roll_container(diplomats_pack, rng=random.Random(1))
    first = roll.slots[0]
    assert first.hit is True
    assert first.qty == 1
    assert first.item_id is not None


def test_roll_range_stays_within_min_max(diplomats_pack):
    seen = set()
    for seed in range(200):
        roll = roll_container(diplomats_pack, rng=random.Random(seed))
        flask = roll.slots[1]
        assert flask.hit is True
        assert 1 <= flask.qty <= 2
        seen.add(flask.qty)
    assert seen == {1, 2}


def test_roll_chance_100_never_draws(diplomats_pack):
    calls = []

    class CountingRNG:
        def randint(self, a, b):
            calls.append((a, b))
            return 1

        def randrange(self, n):
            calls.append(("randrange", n))
            return 0

    roll = roll_container(diplomats_pack, rng=CountingRNG())
    assert roll.slots[0].hit is True
    # Only the 50% perfume slot draws a chance check; every 100% slot hits.
    chance_draws = [c for c in calls if c == (1, 100)]
    assert len(chance_draws) == 1


def test_roll_chance_edge_hit_and_miss(club):
    item = Item.objects.create(club=club, name="Rope", value_cp=1)
    container = make_container(club)
    add_slot(container, [(item, 1, 1, 1)], chance_pct=50)
    # Draw below chance -> hit; draw above chance -> miss.
    assert roll_container(container, rng=StubRNG([1])).slots[0].hit is True
    assert roll_container(container, rng=StubRNG([100])).slots[0].hit is False


def test_roll_weighted_distribution(diplomats_pack):
    pack = diplomats_pack
    wax = Item.objects.get(club=pack.club, name="Sealing wax")
    wax_hits = 0
    trials = 300
    for seed in range(trials):
        weighted = roll_container(pack, rng=random.Random(seed)).slots[3]
        assert weighted.hit is True
        if weighted.item_id == wax.pk:
            wax_hits += 1
    share = wax_hits / trials
    assert 0.65 < share < 0.85  # weight 3 of 4


def test_roll_weighted_exact_pick_via_scripted_randrange(diplomats_pack):
    pack = diplomats_pack
    wax = Item.objects.get(club=pack.club, name="Sealing wax")
    soap = Item.objects.get(club=pack.club, name="Soap")
    # total weight 4; draw 3 -> soap, draw 0 -> wax.
    assert roll_container(pack, rng=StubRNG([1, 1, 3])).slots[3].item_id == soap.pk
    assert roll_container(pack, rng=StubRNG([1, 1, 0])).slots[3].item_id == wax.pk


def test_roll_slot_with_no_options_is_miss(club):
    container = make_container(club)
    add_slot(container, [], chance_pct=100)
    outcome = roll_container(container, rng=random.Random(1)).slots[0]
    assert outcome.hit is False
    assert outcome.qty == 0
    assert outcome.item_id is None


def test_roll_lines_merge_by_item(club):
    rope = Item.objects.create(club=club, name="Rope", value_cp=1)
    container = make_container(club)
    add_slot(container, [(rope, 1, 1, 1)], position=0)
    add_slot(container, [(rope, 2, 2, 1)], position=1)
    roll = roll_container(container, rng=random.Random(1))
    assert roll.lines[rope] == 3
    assert list(roll.lines.keys()) == [rope]


def test_roll_same_seed_same_roll(diplomats_pack):
    a = roll_container(diplomats_pack, rng=random.Random(42))
    b = roll_container(diplomats_pack, rng=random.Random(42))
    assert a.as_result() == b.as_result()


def test_roll_is_pure(diplomats_pack):
    before_entries = LedgerEntry.objects.count()
    before_lines = LedgerLine.objects.count()
    before_openings = ContainerOpening.objects.count()
    with CaptureQueriesContext(connection) as ctx:
        roll_container(diplomats_pack, rng=random.Random(7))
    write_prefixes = ("INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "TRUNCATE")
    write_queries = [
        q["sql"]
        for q in ctx.captured_queries
        if q["sql"].lstrip().upper().startswith(write_prefixes)
    ]
    assert not write_queries, write_queries
    assert LedgerEntry.objects.count() == before_entries
    assert LedgerLine.objects.count() == before_lines
    assert ContainerOpening.objects.count() == before_openings


def test_roll_as_result_is_json_serialisable(diplomats_pack):
    roll = roll_container(diplomats_pack, rng=random.Random(7))
    payload = json.dumps(roll.as_result())
    assert isinstance(payload, str)
    data = json.loads(payload)
    assert len(data) == 5  # one row per slot
    keys = {"slot_id", "position", "hit", "option_id", "item_id", "qty"}
    assert all(set(row) == keys for row in data)
    for row, outcome in zip(data, roll.slots, strict=True):
        assert row["option_id"] == outcome.option_id
        if row["hit"]:
            assert row["option_id"] is not None


# ---------------------------------------------------------------------------
# Roll.coins
# ---------------------------------------------------------------------------


def test_roll_coins_default_zero(club):
    """Roll.coins defaults to 0 when the container has no coin range."""
    container = make_container(club, name="Box")
    roll = roll_container(container, rng=random.Random(1))
    assert roll.coins == 0


def test_roll_coins_with_range(club):
    """Roll.coins is within the configured min/max range."""
    bag = make_coin_bag(club, min_cp=100, max_cp=1000)
    seen = set()
    for seed in range(100):
        roll = roll_container(bag, rng=random.Random(seed))
        assert 100 <= roll.coins <= 1000
        seen.add(roll.coins)
    assert len(seen) > 1


def test_roll_coins_step_multiple(club):
    """Roll.coins with a step is a multiple of the step."""
    bag = make_coin_bag(club, min_cp=0, max_cp=1000, round_cp=250)
    for seed in range(100):
        roll = roll_container(bag, rng=random.Random(seed))
        assert roll.coins % 250 == 0
        assert 0 <= roll.coins <= 1000


def test_roll_coins_fixed_amount(club):
    """Roll.coins equals min/max when they are equal (fixed amount, no step)."""
    bag = make_coin_bag(club, min_cp=500, max_cp=500)
    roll = roll_container(bag, rng=random.Random(1))
    assert roll.coins == 500


def test_roll_coins_zero_cp(club):
    """Roll.coins can be 0 when min is 0."""
    bag = make_coin_bag(club, min_cp=0, max_cp=10)
    roll = roll_container(bag, rng=StubRNG([0]))
    assert roll.coins == 0


def test_roll_coins_draws_after_slots(club):
    """Coins are rolled after slots, so scripted rng draws are slot draws first."""
    rope = Item.objects.create(club=club, name="Rope", value_cp=1)
    container = make_container(club)
    add_slot(container, [(rope, 1, 1, 1)], chance_pct=100)
    bag = make_coin_bag(club, name="Bag", min_cp=10, max_cp=20)
    add_slot(bag, [(rope, 1, 1, 1)], chance_pct=100)

    # StubRNG: first draw is the chance check (100 -> no draw), then coin randint
    # With chance_pct=100, no chance draw. Then roll_coins calls randint(10, 20).
    class StubRNG2:
        def __init__(self):
            self.calls = []

        def randint(self, a, b):
            self.calls.append((a, b))
            return 15

        def randrange(self, n):
            self.calls.append(("randrange", n))
            return 0

    rng = StubRNG2()
    roll = roll_container(bag, rng=rng)
    assert roll.coins == 15
    assert roll.slots[0].hit is True


# ---------------------------------------------------------------------------
# loot_preview
# ---------------------------------------------------------------------------


def test_preview_fixed_range_percent_one_of_rows(diplomats_pack):
    rows = loot_preview(diplomats_pack, viewer_can_see_unknown=True)
    assert len(rows) == 5
    club = diplomats_pack.club
    # Fixed: fine clothes x1
    assert rows[0].item is not None
    assert rows[0].label == "Fine clothes"
    assert rows[0].qty_min == 1 and rows[0].qty_max == 1
    assert rows[0].chance_pct == 100
    assert rows[0].options == ()
    assert rows[0].masked is False
    # Ranged: flask of oil 1-2
    assert rows[1].label == "Flask of oil"
    assert rows[1].qty_min == 1 and rows[1].qty_max == 2
    # Percent: vial of perfume 50%
    assert rows[2].chance_pct == 50
    # One of: sealing wax (75) / soap (25)
    assert rows[3].item is None
    assert rows[3].label == "One of"
    assert rows[3].options == (
        PreviewOption(
            item=Item.objects.get(club=club, name="Sealing wax"),
            label="Sealing wax",
            qty_min=1,
            qty_max=1,
            weight_pct=75,
        ),
        PreviewOption(
            item=Item.objects.get(club=club, name="Soap"),
            label="Soap",
            qty_min=1,
            qty_max=1,
            weight_pct=25,
        ),
    )
    # Unknown slot keeps the flag for a GM.
    assert rows[4].unknown is True


def test_preview_masks_unknown_for_player(diplomats_pack):
    rows = loot_preview(diplomats_pack, viewer_can_see_unknown=False)
    masked = rows[4]
    assert masked.masked is True
    assert masked.item is None
    assert masked.label == "???"
    assert masked.qty_min is None and masked.qty_max is None
    assert masked.options == ()
    assert masked.chance_pct == 100
    assert masked.unknown is True
    assert "Sealed letter" not in repr(rows)


def test_preview_unknown_visible_to_gm(diplomats_pack):
    rows = loot_preview(diplomats_pack, viewer_can_see_unknown=True)
    letter = Item.objects.get(club=diplomats_pack.club, name="Sealed letter")
    assert rows[4].masked is False
    assert rows[4].item == letter
    assert rows[4].label == "Sealed letter"


# ---------------------------------------------------------------------------
# validate_container_config
# ---------------------------------------------------------------------------


def test_validate_clean_pack_passes(diplomats_pack):
    validate_container_config(diplomats_pack)  # does not raise


def test_validate_self_cycle_rejected(club):
    container = make_container(club)
    add_slot(container, [container], chance_pct=100)
    with pytest.raises(ValidationError) as exc:
        validate_container_config(container)
    assert "contains itself" in str(exc.value)


def test_validate_ab_cycle_rejected(club):
    a = make_container(club, "A")
    b = make_container(club, "B")
    add_slot(a, [b], chance_pct=100)
    add_slot(b, [a], chance_pct=100)
    with pytest.raises(ValidationError):
        validate_container_config(a)
    with pytest.raises(ValidationError):
        validate_container_config(b)


def test_validate_depth_three_ok(club):
    a = make_container(club, "A")
    b = make_container(club, "B")
    c = make_container(club, "C")
    add_slot(b, [a], chance_pct=100)
    add_slot(c, [b], chance_pct=100)
    validate_container_config(c)  # A in B in C is ok


def test_validate_depth_four_fails_down(club):
    a = make_container(club, "A")
    b = make_container(club, "B")
    c = make_container(club, "C")
    d = make_container(club, "D")
    add_slot(b, [a], chance_pct=100)
    add_slot(c, [b], chance_pct=100)
    add_slot(d, [c], chance_pct=100)
    with pytest.raises(ValidationError):
        validate_container_config(d)  # four levels down


def test_validate_depth_four_fails_up(club):
    a = make_container(club, "A")
    b = make_container(club, "B")
    c = make_container(club, "C")
    d = make_container(club, "D")
    add_slot(b, [a], chance_pct=100)
    add_slot(c, [b], chance_pct=100)
    add_slot(d, [c], chance_pct=100)
    with pytest.raises(ValidationError):
        validate_container_config(a)  # four levels up through parents


def test_validate_empty_slot_rejected(club):
    container = make_container(club)
    add_slot(container, [], chance_pct=100)
    with pytest.raises(ValidationError):
        validate_container_config(container)


def test_validate_cross_club_item_rejected(club, other_club):
    container = make_container(club)
    foreign = Item.objects.create(club=other_club, name="Foreign", value_cp=1)
    add_slot(container, [(foreign, 1, 1, 1)], chance_pct=100)
    with pytest.raises(ValidationError):
        validate_container_config(container)


# ---------------------------------------------------------------------------
# models
# ---------------------------------------------------------------------------


def test_constraints_reject_invalid_values(club):
    container = make_container(club)
    good_item = Item.objects.create(club=club, name="Good", value_cp=1)

    slot = ContainerSlot.objects.create(container=container, chance_pct=50)

    def expect_integrity_error(fn):
        with pytest.raises((IntegrityError, sqlite3.IntegrityError)):
            with transaction.atomic():
                fn()

    expect_integrity_error(lambda: ContainerSlot.objects.create(container=container, chance_pct=0))
    expect_integrity_error(
        lambda: ContainerSlot.objects.create(container=container, chance_pct=101)
    )
    slot.chance_pct = 0
    expect_integrity_error(slot.save)

    expect_integrity_error(
        lambda: ContainerSlotOption.objects.create(
            slot=slot, item=good_item, qty_min=0, qty_max=1, weight=1
        )
    )
    expect_integrity_error(
        lambda: ContainerSlotOption.objects.create(
            slot=slot, item=good_item, qty_min=2, qty_max=1, weight=1
        )
    )
    expect_integrity_error(
        lambda: ContainerSlotOption.objects.create(
            slot=slot, item=good_item, qty_min=1, qty_max=1, weight=0
        )
    )


def test_container_opening_is_write_once(club, character):
    entry = LedgerEntry.objects.create(
        club=club,
        character=character,
        kind=LedgerEntry.Kind.OPENED,
        note="test",
    )
    container = make_container(club)
    opening = ContainerOpening.objects.create(
        entry=entry, container=container, character=character, result={}
    )
    with pytest.raises(AppendOnlyError):
        opening.save()
    with pytest.raises(AppendOnlyError):
        opening.delete()


def test_container_opening_marks_item_referenced(club):
    rope = Item.objects.create(club=club, name="Rope", value_cp=1)
    container = make_container(club)
    add_slot(container, [(rope, 1, 1, 1)], chance_pct=100)
    assert item_is_referenced(rope) is True


# ---------------------------------------------------------------------------
# ledger kind
# ---------------------------------------------------------------------------


def test_opened_kind_exists_and_records(club, character, item):
    assert LedgerEntry.Kind.OPENED.value == "opened"
    assert "opened" in LedgerEntry.Kind.values
    entry = record(
        character=character,
        kind="opened",
        lines=[Line(item=item, quantity=1)],
        note="opened a pack",
    )
    assert entry.kind == "opened"
    assert entry.character == character
    assert entry.note == "opened a pack"
    assert entry.date == timezone.localdate()


# ---------------------------------------------------------------------------
# coin_preview_row
# ---------------------------------------------------------------------------


class TestCoinPreviewRow:
    """Tests for coin_preview_row()."""

    def test_returns_none_for_item_without_range(self, club):
        """coin_preview_row returns None for an item with no coin range."""
        item = Item.objects.create(club=club, name="Sword", value_cp=100)
        assert coin_preview_row(item) is None

    def test_returns_none_for_non_container(self, club):
        """coin_preview_row returns None when coins_max_cp is None."""
        item = Item.objects.create(club=club, name="Sword", value_cp=100)
        assert coin_preview_row(item) is None

    def test_returns_row_for_coin_bag(self, club):
        """coin_preview_row returns a row with the formatted range."""
        bag = make_coin_bag(club, min_cp=500, max_cp=5000)
        row = coin_preview_row(bag)
        assert row is not None
        assert row.is_coins is True
        assert row.label == "5 gp to 50 gp"
        assert row.masked is False
        assert row.unknown is False
        assert row.chance_pct == 100
        assert row.item is None
        assert row.options == ()

    def test_returns_row_with_step(self, club):
        """coin_preview_row includes the step text when set."""
        bag = make_coin_bag(club, min_cp=0, max_cp=2500, round_cp=250)
        row = coin_preview_row(bag)
        assert row is not None
        assert "rounded to 2 gp 5 sp" in row.label

    def test_fixed_range_shows_one_amount(self, club):
        """coin_preview_row shows a single amount when min == max."""
        bag = make_coin_bag(club, min_cp=500, max_cp=500)
        row = coin_preview_row(bag)
        assert row is not None
        assert row.label == "5 gp"


# ---------------------------------------------------------------------------
# loot_preview with coin range
# ---------------------------------------------------------------------------


class TestLootPreviewWithCoinRange:
    """Tests for loot_preview() when the container has a coin range."""

    def test_coin_row_first_for_bag_with_slots(self, club):
        """loot_preview puts the coin row first when the bag has slots."""
        bag = make_coin_bag(club, min_cp=500, max_cp=5000)
        rope = Item.objects.create(club=club, name="Rope", value_cp=1)
        add_slot(bag, [(rope, 1, 1, 1)], chance_pct=100)

        rows = loot_preview(bag, viewer_can_see_unknown=True)
        assert len(rows) == 2
        assert rows[0].is_coins is True
        assert rows[0].label == "5 gp to 50 gp"
        assert rows[1].is_coins is False
        assert rows[1].label == "Rope"

    def test_bag_with_no_slots_returns_coin_row_only(self, club):
        """A coin bag with no slots returns exactly one row: the coin row."""
        bag = make_coin_bag(club, min_cp=500, max_cp=5000)
        rows = loot_preview(bag, viewer_can_see_unknown=True)
        assert len(rows) == 1
        assert rows[0].is_coins is True
        assert rows[0].label == "5 gp to 50 gp"

    def test_plain_container_unchanged(self, club):
        """A plain container without a coin range returns only slot rows."""
        container = make_container(club, name="Box")
        rope = Item.objects.create(club=club, name="Rope", value_cp=1)
        add_slot(container, [(rope, 1, 1, 1)], chance_pct=100)

        rows = loot_preview(container, viewer_can_see_unknown=True)
        assert len(rows) == 1
        assert rows[0].is_coins is False
        assert rows[0].label == "Rope"

    def test_non_container_unchanged(self, club):
        """A non-container item returns an empty list."""
        item = Item.objects.create(club=club, name="Sword", value_cp=100)
        rows = loot_preview(item, viewer_can_see_unknown=True)
        assert rows == []

    def test_coin_row_unmasked_while_slot_masked_for_player(self, club):
        """The coin row shows the range for a player while unknown slots are masked."""
        bag = make_coin_bag(club, min_cp=500, max_cp=5000)
        sealed_letter = Item.objects.create(club=club, name="Sealed letter", value_cp=1)
        add_slot(bag, [(sealed_letter, 1, 1, 1)], chance_pct=100, unknown=True)

        rows = loot_preview(bag, viewer_can_see_unknown=False)
        assert len(rows) == 2
        # Coin row is never masked.
        assert rows[0].is_coins is True
        assert rows[0].masked is False
        assert rows[0].label == "5 gp to 50 gp"
        # Slot row is masked.
        assert rows[1].masked is True
        assert rows[1].label == "???"

    def test_coin_row_same_label_for_gm_and_player(self, club):
        """The coin row label is identical for GM and player viewers."""
        bag = make_coin_bag(club, min_cp=500, max_cp=5000)
        rows_gm = loot_preview(bag, viewer_can_see_unknown=True)
        rows_player = loot_preview(bag, viewer_can_see_unknown=False)
        assert rows_gm[0].label == rows_player[0].label

    def test_prefetched_slots_path_yields_coin_row(self, club):
        """loot_preview yields the coin row when slots are prefetched."""
        bag = make_coin_bag(club, min_cp=500, max_cp=5000)
        rope = Item.objects.create(club=club, name="Rope", value_cp=1)
        add_slot(bag, [(rope, 1, 1, 1)], chance_pct=100)

        # Simulate prefetched_slots by setting the attribute.
        bag.prefetched_slots = list(bag.slots.all())
        rows = loot_preview(bag, viewer_can_see_unknown=True)
        assert len(rows) == 2
        assert rows[0].is_coins is True
        assert rows[0].label == "5 gp to 50 gp"

    def test_no_extra_queries_for_coin_row(self, club):
        """The coin row adds no database queries beyond the slot query."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        bag = make_coin_bag(club, min_cp=500, max_cp=5000)
        bag.prefetched_slots = []

        with CaptureQueriesContext(connection) as ctx:
            rows = loot_preview(bag, viewer_can_see_unknown=True)
        assert len(rows) == 1
        assert rows[0].is_coins is True
        # Coin row needs no query; prefetched_slots avoids the slot query too.
        assert len(ctx.captured_queries) == 0
