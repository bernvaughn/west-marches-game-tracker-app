"""Tests for opening a container (slice B)."""

import random

import pytest

from items.containers import roll_container
from items.models import ContainerOpening, Item
from items.opening import OpenError, open_container, opening_view_model
from items.tests.factories import add_slot, make_coin_bag, make_container
from ledger.models import LedgerEntry, LedgerLine
from ledger.services import Line, item_quantities, record

pytestmark = [pytest.mark.story("B"), pytest.mark.django_db]


class StubRNG:
    """Deterministic rng that consumes a pre-defined list of draws."""

    def __init__(self, draws):
        self.draws = list(draws)

    def randint(self, a, b):
        return self.draws.pop(0)

    def randrange(self, n):
        return self.draws.pop(0)


# ---------------------------------------------------------------------------
# open_container
# ---------------------------------------------------------------------------


def test_opened_entry_shape(club, character, diplomats_pack, club_admin):
    actor = club_admin
    record(character, "award", [Line(item=diplomats_pack, quantity=1)], actor=actor)
    roll = roll_container(diplomats_pack, rng=random.Random(42))
    before_entries = LedgerEntry.objects.count()
    before_openings = ContainerOpening.objects.count()

    opening = open_container(character, diplomats_pack, actor, rng=random.Random(42))

    assert isinstance(opening, ContainerOpening)
    assert opening.entry.pk is not None
    assert opening.entry.kind == "opened"
    assert opening.entry.character == character
    assert opening.entry.note == f"Opened {diplomats_pack.name}"
    assert opening.entry.created_by == actor
    assert opening.container == diplomats_pack
    assert opening.character == character
    assert opening.result == roll.as_result()

    lines = {line.item_id: line.quantity for line in opening.entry.lines.all()}
    assert lines[diplomats_pack.pk] == -1
    for item, qty in roll.lines.items():
        assert lines[item.pk] == qty
    assert len(lines) == 1 + len(roll.lines)  # container line plus one per rolled item
    assert not opening.entry.lines.filter(item__isnull=True).exists()  # no coin lines
    assert not opening.entry.lines.filter(coins__gt=0).exists()

    assert LedgerEntry.objects.count() == before_entries + 1
    assert ContainerOpening.objects.count() == before_openings + 1


def test_empty_roll_only_container_line(club, character, club_admin):
    rope = Item.objects.create(club=club, name="Rope", value_cp=1)
    container = make_container(club, name="Empty Box")
    add_slot(container, [(rope, 1, 1, 1)], chance_pct=1)
    record(character, "award", [Line(item=container, quantity=1)], actor=club_admin)

    roll = roll_container(container, rng=StubRNG([100]))
    assert not roll.slots[0].hit
    opening = open_container(character, container, club_admin, rng=StubRNG([100]))

    assert not opening.entry.lines.filter(quantity__gt=0).exists()
    lines = {line.item_id: line.quantity for line in opening.entry.lines.all()}
    assert lines == {container.pk: -1}
    assert opening.result == roll.as_result()


def test_inventory_after_open(club, character, diplomats_pack, club_admin):
    record(character, "award", [Line(item=diplomats_pack, quantity=1)], actor=club_admin)
    roll = roll_container(diplomats_pack, rng=random.Random(42))
    open_container(character, diplomats_pack, club_admin, rng=random.Random(42))

    quant = item_quantities(character)
    assert diplomats_pack.pk not in quant  # container consumed and absent
    for item, qty in roll.lines.items():
        assert quant[item.pk] == qty


def test_no_stock_raises_without_write(club, character, diplomats_pack, club_admin):
    before_e = LedgerEntry.objects.count()
    before_l = LedgerLine.objects.count()
    before_o = ContainerOpening.objects.count()

    with pytest.raises(OpenError):
        open_container(character, diplomats_pack, club_admin)

    assert LedgerEntry.objects.count() == before_e
    assert LedgerLine.objects.count() == before_l
    assert ContainerOpening.objects.count() == before_o


def test_non_container_refused(club, character, item, club_admin):
    before = LedgerEntry.objects.count()
    with pytest.raises(OpenError):
        open_container(character, item, club_admin)
    assert LedgerEntry.objects.count() == before
    assert ContainerOpening.objects.count() == 0


def test_cross_club_container_refused(club, character, other_club, club_admin):
    foreign = make_container(other_club, name="Foreign Box")
    before = LedgerEntry.objects.count()
    with pytest.raises(OpenError):
        open_container(character, foreign, club_admin)
    assert LedgerEntry.objects.count() == before
    assert ContainerOpening.objects.count() == 0


def test_container_without_slots_refused(club, character, club_admin):
    container = make_container(club, name="Empty Box")
    record(character, "award", [Line(item=container, quantity=1)], actor=club_admin)
    before_e = LedgerEntry.objects.count()
    before_l = LedgerLine.objects.count()
    before_o = ContainerOpening.objects.count()

    with pytest.raises(OpenError):
        open_container(character, container, club_admin)

    assert LedgerEntry.objects.count() == before_e
    assert LedgerLine.objects.count() == before_l
    assert ContainerOpening.objects.count() == before_o
    assert item_quantities(character).get(container.pk) == 1


def test_atomicity_rollback_on_create_failure(
    club, character, diplomats_pack, club_admin, monkeypatch
):
    record(character, "award", [Line(item=diplomats_pack, quantity=1)], actor=club_admin)
    before_e = LedgerEntry.objects.count()
    before_l = LedgerLine.objects.count()

    def boom(**kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(ContainerOpening.objects, "create", boom)
    with pytest.raises(RuntimeError, match="boom"):
        open_container(character, diplomats_pack, club_admin)

    assert LedgerEntry.objects.count() == before_e
    assert LedgerLine.objects.count() == before_l
    assert item_quantities(character).get(diplomats_pack.pk) == 1


def test_double_open_one_copy_fails(club, character, diplomats_pack, club_admin):
    record(character, "award", [Line(item=diplomats_pack, quantity=1)], actor=club_admin)
    open_container(character, diplomats_pack, club_admin, rng=random.Random(42))

    before_e = LedgerEntry.objects.count()
    before_o = ContainerOpening.objects.count()

    with pytest.raises(OpenError):
        open_container(character, diplomats_pack, club_admin, rng=random.Random(42))

    assert LedgerEntry.objects.count() == before_e
    assert ContainerOpening.objects.count() == before_o
    assert diplomats_pack.pk not in item_quantities(character)


def test_double_open_two_copies_both_succeed(club, character, diplomats_pack, club_admin):
    record(character, "award", [Line(item=diplomats_pack, quantity=2)], actor=club_admin)
    open_container(character, diplomats_pack, club_admin, rng=random.Random(42))
    open_container(character, diplomats_pack, club_admin, rng=random.Random(42))

    assert diplomats_pack.pk not in item_quantities(character)  # net 0
    assert LedgerEntry.objects.filter(kind="opened").count() == 2
    assert ContainerOpening.objects.count() == 2


# ---------------------------------------------------------------------------
# opening_view_model
# ---------------------------------------------------------------------------


def test_opening_view_model_merged_in_slot_order(club, character, club_admin):
    rope = Item.objects.create(club=club, name="Rope", value_cp=1)
    torch = Item.objects.create(club=club, name="Torch", value_cp=1)
    container = make_container(club, name="Box")
    add_slot(container, [(rope, 1, 1, 1)], position=0)
    add_slot(container, [(torch, 2, 2, 1)], position=1)
    add_slot(container, [(rope, 3, 3, 1)], position=2)
    record(character, "award", [Line(item=container, quantity=1)], actor=club_admin)
    opening = open_container(character, container, club_admin, rng=random.Random(1))

    rows = opening_view_model(opening)
    assert rows == [
        {"item": rope, "qty": 4},
        {"item": torch, "qty": 2},
    ]


# ---------------------------------------------------------------------------
# Coin bag tests (S1)
# ---------------------------------------------------------------------------


def test_coin_bag_without_slots_opens(club, character, club_admin):
    """A coin bag with no slots but a coin range opens with one coin line."""
    bag = make_coin_bag(club, min_cp=500, max_cp=5000)
    record(character, "award", [Line(item=bag, quantity=1)], actor=club_admin)
    before_e = LedgerEntry.objects.count()
    before_l = LedgerLine.objects.count()
    before_o = ContainerOpening.objects.count()

    opening = open_container(character, bag, club_admin, rng=random.Random(42))

    assert isinstance(opening, ContainerOpening)
    assert opening.entry.kind == "opened"
    assert opening.entry.character == character
    assert opening.container == bag
    assert opening.character == character
    assert opening.result == []
    assert opening.coins_cp > 0

    lines = list(opening.entry.lines.all().order_by("id"))
    assert lines[0].item == bag
    assert lines[0].quantity == -1
    coin_line = lines[-1]
    assert coin_line.item is None
    assert coin_line.quantity == 0
    assert coin_line.coins == opening.coins_cp
    assert len(lines) == 2  # container -1 plus one coin line

    assert LedgerEntry.objects.count() == before_e + 1
    assert LedgerLine.objects.count() == before_l + 2
    assert ContainerOpening.objects.count() == before_o + 1

    quant = item_quantities(character)
    assert bag.pk not in quant  # bag consumed
    assert quant.get(0, 0) == 0  # no item-based quantity for coins


def test_coin_bag_with_slots_and_coins(club, character, club_admin):
    """A bag with slots and a coin range gets item lines plus one coin line."""
    rope = Item.objects.create(club=club, name="Rope", value_cp=1)
    bag = make_coin_bag(club, min_cp=100, max_cp=200)
    add_slot(bag, [(rope, 1, 1, 1)], chance_pct=100)
    record(character, "award", [Line(item=bag, quantity=1)], actor=club_admin)

    opening = open_container(character, bag, club_admin, rng=random.Random(1))

    assert len(opening.result) == 1  # one slot outcome
    assert opening.result[0]["hit"] is True
    assert opening.result[0]["item_id"] == rope.pk
    assert opening.result[0]["qty"] == 1
    assert opening.coins_cp > 0

    lines = list(opening.entry.lines.all().order_by("id"))
    assert lines[0].item == bag
    assert lines[0].quantity == -1
    assert lines[1].item == rope
    assert lines[1].quantity == 1
    coin_line = lines[2]
    assert coin_line.item is None
    assert coin_line.quantity == 0
    assert coin_line.coins == opening.coins_cp
    assert len(lines) == 3


def test_coin_bag_step_rounds_to_multiple(club, character, club_admin):
    """A roll with a step rounds to a multiple of the step."""
    bag = make_coin_bag(club, min_cp=0, max_cp=1000, round_cp=2500)
    # round_cp=2500 > max=1000 means no candidates -> count == 0 -> 0 coins
    # Use a valid step instead
    bag = make_coin_bag(club, min_cp=0, max_cp=1000, round_cp=250)
    record(character, "award", [Line(item=bag, quantity=1)], actor=club_admin)

    # StubRNG randrange(4) returns 0 -> first candidate = 0
    opening = open_container(character, bag, club_admin, rng=StubRNG([0]))
    assert opening.coins_cp == 0

    # randrange(4) returns 2 -> 0 + 250 * 2 = 500
    record(character, "award", [Line(item=bag, quantity=1)], actor=club_admin)
    opening = open_container(character, bag, club_admin, rng=StubRNG([2]))
    assert opening.coins_cp == 500


def test_coin_bag_fixed_amount_draws_nothing(club, character, club_admin):
    """A fixed amount (min == max, no step) draws nothing from rng."""
    draws = []

    class CountingRNG:
        def randint(self, a, b):
            draws.append((a, b))
            return a

        def randrange(self, n):
            draws.append(("randrange", n))
            return 0

    bag = make_coin_bag(club, min_cp=500, max_cp=500)
    record(character, "award", [Line(item=bag, quantity=1)], actor=club_admin)

    rng = CountingRNG()
    opening = open_container(character, bag, club_admin, rng=rng)
    assert opening.coins_cp == 500
    assert draws == []  # no draw for fixed amount


def test_coin_bag_roll_0_cp_no_coin_line(club, character, club_admin):
    """A roll of 0 cp succeeds with no coin line."""
    bag = make_coin_bag(club, min_cp=0, max_cp=10)
    record(character, "award", [Line(item=bag, quantity=1)], actor=club_admin)
    before_e = LedgerEntry.objects.count()
    before_l = LedgerLine.objects.count()

    opening = open_container(character, bag, club_admin, rng=StubRNG([0]))

    assert opening.coins_cp == 0
    assert opening.entry.lines.filter(coins__gt=0).count() == 0  # no coin line
    assert opening.entry.lines.filter(item__isnull=True).count() == 0
    assert LedgerEntry.objects.count() == before_e + 1
    assert LedgerLine.objects.count() == before_l + 1  # only container -1


def test_coin_bag_neither_slots_nor_range_refused(club, character, club_admin):
    """A container with neither slots nor coin range is refused with no writes."""
    container = make_container(club, name="Empty Box")
    record(character, "award", [Line(item=container, quantity=1)], actor=club_admin)
    before_e = LedgerEntry.objects.count()
    before_l = LedgerLine.objects.count()
    before_o = ContainerOpening.objects.count()

    with pytest.raises(OpenError):
        open_container(character, container, club_admin)

    assert LedgerEntry.objects.count() == before_e
    assert LedgerLine.objects.count() == before_l
    assert ContainerOpening.objects.count() == before_o
    assert item_quantities(character).get(container.pk) == 1


def test_coin_bag_second_open_fails(club, character, club_admin):
    """Opening the same container copy twice fails with no extra write."""
    bag = make_coin_bag(club, min_cp=100, max_cp=200)
    record(character, "award", [Line(item=bag, quantity=1)], actor=club_admin)
    open_container(character, bag, club_admin, rng=random.Random(42))

    before_e = LedgerEntry.objects.count()
    before_l = LedgerLine.objects.count()
    before_o = ContainerOpening.objects.count()

    with pytest.raises(OpenError):
        open_container(character, bag, club_admin, rng=random.Random(42))

    assert LedgerEntry.objects.count() == before_e
    assert LedgerLine.objects.count() == before_l
    assert ContainerOpening.objects.count() == before_o


def test_coin_bag_old_row_no_coins(club, character, club_admin):
    """An old ContainerOpening row (coins_cp=0 default) shows no coins."""
    from ledger.models import LedgerEntry

    entry = LedgerEntry.objects.create(
        club=club,
        character=character,
        kind=LedgerEntry.Kind.OPENED,
        note="old opening",
    )
    bag = make_container(club, name="Old Box")
    opening = ContainerOpening.objects.create(
        entry=entry,
        container=bag,
        character=character,
        result=[],
        coins_cp=0,
    )

    assert opening.coins_cp == 0
    assert opening.entry.lines.filter(coins__gt=0).count() == 0


def test_roll_container_free_of_writes_with_range(club):
    """roll_container with a coin range issues no write queries."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    bag = make_coin_bag(club, min_cp=100, max_cp=1000)
    write_prefixes = ("INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "TRUNCATE")
    with CaptureQueriesContext(connection) as ctx:
        roll_container(bag, rng=random.Random(7))
    write_queries = [
        q["sql"]
        for q in ctx.captured_queries
        if q["sql"].lstrip().upper().startswith(write_prefixes)
    ]
    assert not write_queries, write_queries


def test_roll_coins_bounds(club):
    """Roll.coins stays within the configured min/max range."""
    bag = make_coin_bag(club, min_cp=100, max_cp=1000)
    seen = set()
    for seed in range(100):
        roll = roll_container(bag, rng=random.Random(seed))
        assert 100 <= roll.coins <= 1000
        seen.add(roll.coins)
    assert len(seen) > 1  # varied results


# ---------------------------------------------------------------------------
# Inventory lock tests (S3)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_open_container_locked_character_refused(
    club, locked_character, diplomats_pack, club_admin
):
    """A locked character cannot open a seeded pack."""
    # Award the container to the locked character
    from ledger.services import Line, record

    record(locked_character, "award", [Line(item=diplomats_pack, quantity=1)], actor=club_admin)

    with pytest.raises(OpenError) as exc_info:
        open_container(locked_character, diplomats_pack, club_admin)

    exc = exc_info.value
    assert "cannot trade yet" in str(exc)
    assert exc.url
    # URL points to the character sheet (claim step)
    assert "characters" in exc.url and str(locked_character.pk) in exc.url

    # No ledger entry or opening record created
    from items.models import ContainerOpening
    from ledger.models import LedgerEntry

    assert LedgerEntry.objects.filter(kind="opened", character=locked_character).count() == 0
    assert ContainerOpening.objects.filter(character=locked_character).count() == 0
    # Container still in inventory
    from ledger.services import item_quantities

    assert item_quantities(locked_character).get(diplomats_pack.pk) == 1


@pytest.mark.django_db
def test_open_container_locked_coin_bag_refused(club, locked_character, club_admin):
    """A locked character cannot open a coin bag."""
    from items.tests.factories import make_coin_bag
    from ledger.services import Line, record

    bag = make_coin_bag(club, min_cp=100, max_cp=500)
    record(locked_character, "award", [Line(item=bag, quantity=1)], actor=club_admin)

    with pytest.raises(OpenError) as exc_info:
        open_container(locked_character, bag, club_admin)

    exc = exc_info.value
    assert "cannot trade yet" in str(exc)
    assert exc.url

    from items.models import ContainerOpening
    from ledger.models import LedgerEntry
    from ledger.services import item_quantities

    assert LedgerEntry.objects.filter(kind="opened", character=locked_character).count() == 0
    assert ContainerOpening.objects.filter(character=locked_character).count() == 0
    assert item_quantities(locked_character).get(bag.pk) == 1


@pytest.mark.django_db
def test_open_container_locked_owner_refused(club, locked_character, diplomats_pack, player):
    """A locked character's owner cannot open a container."""
    from ledger.services import Line, record

    record(locked_character, "award", [Line(item=diplomats_pack, quantity=1)], actor=player)

    with pytest.raises(OpenError) as exc_info:
        open_container(locked_character, diplomats_pack, player)

    assert "cannot trade yet" in str(exc_info.value)


@pytest.mark.django_db
def test_open_container_locked_gm_refused(club, locked_character, diplomats_pack, game_master):
    """A GM cannot open a container for a locked character."""
    from ledger.services import Line, record

    record(locked_character, "award", [Line(item=diplomats_pack, quantity=1)], actor=game_master)

    with pytest.raises(OpenError) as exc_info:
        open_container(locked_character, diplomats_pack, game_master)

    assert "cannot trade yet" in str(exc_info.value)


@pytest.mark.django_db
def test_open_container_locked_admin_refused(club, locked_character, diplomats_pack, club_admin):
    """A club admin cannot open a container for a locked character."""
    from ledger.services import Line, record

    record(locked_character, "award", [Line(item=diplomats_pack, quantity=1)], actor=club_admin)

    with pytest.raises(OpenError) as exc_info:
        open_container(locked_character, diplomats_pack, club_admin)

    assert "cannot trade yet" in str(exc_info.value)


@pytest.mark.django_db
def test_open_container_unlocked_after_claim(club, locked_character, diplomats_pack, club_admin):
    """After claiming starting equipment, a character can open containers."""
    from ledger.services import Line, record

    record(locked_character, "award", [Line(item=diplomats_pack, quantity=1)], actor=club_admin)

    # Mark starting equipment as claimed
    locked_character.starting_equipment_claimed = True
    locked_character.save()

    opening = open_container(locked_character, diplomats_pack, club_admin)
    assert opening is not None
    assert opening.container == diplomats_pack


@pytest.mark.django_db
def test_open_container_unlocked_after_admin_mark_done(
    club, locked_character, diplomats_pack, club_admin
):
    """After admin marks starting items done, a character can open containers."""
    from ledger.services import Line, record

    record(locked_character, "award", [Line(item=diplomats_pack, quantity=1)], actor=club_admin)

    # Admin marks starting items done
    from django.utils import timezone

    locked_character.starting_items_marked_done_by = club_admin
    locked_character.starting_items_marked_done_at = timezone.now()
    locked_character.save()

    opening = open_container(locked_character, diplomats_pack, club_admin)
    assert opening is not None
    assert opening.container == diplomats_pack


@pytest.mark.django_db
def test_open_container_unlocked_default_character_still_works(
    club, character, diplomats_pack, club_admin
):
    """An unlocked default character can still open containers (regression test)."""
    from ledger.services import Line, record

    record(character, "award", [Line(item=diplomats_pack, quantity=1)], actor=club_admin)

    opening = open_container(character, diplomats_pack, club_admin)
    assert opening is not None
    assert opening.container == diplomats_pack
