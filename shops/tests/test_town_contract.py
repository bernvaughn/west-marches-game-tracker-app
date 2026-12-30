"""Tests for the Town street contract (Round 46): one ordered set of places.

Covers U253 (a shops-only club renders exactly as before, shop positions and
filler unchanged, hidden places leave no blank lot), U243/U244 (new places
append at the end of the street order) and U247/U248 (the fixed fixtures).
"""

import importlib
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from django.db import IntegrityError
from django.utils import timezone

from accounts.features import set_feature
from downtime.models import DowntimeAction
from quests.models import Quest, QuestCompletion
from shops.models import Rotation, Shop, TownFixture
from shops.town import (
    FILLER_SHAPES,
    KIND_ORDER,
    KINDS,
    Lot,
    kind_feature_agrees_with_street_kinds,
    town_fixtures,
    town_lots,
    town_places,
)
from shops.views.browse import open_shops, street_lots

pytestmark = [pytest.mark.django_db, pytest.mark.story("U253")]


def open_shop(club, name, position):
    shop = Shop.objects.create(club=club, name=name, street_position=position)
    rotation, _ = Rotation.objects.get_or_create(
        club=club, name="Always", defaults={"open_date": date(2000, 1, 1)}
    )
    rotation.shops.add(shop)
    return shop


def shops_only_club(club):
    """Turn every non-shop street kind off, so only shops can show."""
    for key in ("quests", "downtime", "map", "graveyard"):
        set_feature(club, key, False)
    club.refresh_from_db()


def lot_sequence(lots):
    """Normalize town lots to the same (place, stall, shape) tuples street_lots gives."""
    return [
        (lot.place.obj if lot.place is not None else None, lot.stall, lot.shape) for lot in lots
    ]


def street_sequence(lots):
    return [(lot["shop"], lot["stall"], lot["shape"]) for lot in lots]


# --- Parity: a shops-only club renders exactly as today (U253) ---


@pytest.mark.parametrize(
    "positions,min_gap,max_gap,stall_gap",
    [
        ([0, 1, 2], 0, 2, 1),
        ([0, 5, 9], 0, 2, 1),
        ([3, 0, 7, 1], 1, 3, 2),
        ([0, 2, 4], 2, 4, 0),
        ([9], 0, 2, 1),
    ],
)
def test_town_lots_matches_street_lots_for_shops_only_club(
    club, positions, min_gap, max_gap, stall_gap
):
    today = timezone.localdate()
    shops_only_club(club)
    for p in positions:
        open_shop(club, f"Shop {p}", p)
    stalls = [SimpleNamespace(name="Stall A"), SimpleNamespace(name="Stall B")]
    places = town_places(club, today)
    assert {p.kind for p in places if p.visible} == {"shop"}
    got = lot_sequence(
        town_lots(places, stalls, min_gap=min_gap, max_gap=max_gap, stall_gap=stall_gap)
    )
    want = street_sequence(
        street_lots(
            list(open_shops(club, today)),
            stalls,
            min_gap=min_gap,
            max_gap=max_gap,
            stall_gap=stall_gap,
        )
    )
    assert got == want


def test_closed_shop_keeps_todays_gap(club):
    """A shop hidden as closed is not subtracted from the gap (U253)."""
    today = timezone.localdate()
    shops_only_club(club)
    open_shop(club, "A", 0)
    Shop.objects.create(club=club, name="Closed", street_position=1)  # no open rotation
    open_shop(club, "C", 3)
    places = town_places(club, today)
    lots = town_lots(places, min_gap=0, max_gap=3)
    kinds = [lot.place.name if lot.place else None for lot in lots[:4]]
    assert kinds == ["A", None, None, "C"]
    # Same as the shops-only street with only the open shops.
    want = street_sequence(street_lots(list(open_shops(club, today)), min_gap=0, max_gap=3))
    assert lot_sequence(lots) == want


# --- Hidden places leave no blank lot ---


def test_hidden_quest_leaves_no_blank_lot(club):
    today = timezone.localdate()
    open_shop(club, "A", 0)
    quest = Quest.objects.create(club=club, name="Future", start_date=today + timedelta(days=1))
    assert quest.street_position == 1
    open_shop(club, "B", 3)
    places = town_places(club, today)
    reasons = {(p.kind, p.name): p.hidden_reason for p in places}
    assert reasons[("quest", "Future")] == "upcoming"
    lots = town_lots(places, min_gap=1, max_gap=3)
    kinds = [lot.place.name if lot.place else None for lot in lots]
    # Without the hidden quest the gap would be 2 blanks; the quest subtracts one.
    assert kinds[:3] == ["A", None, "B"]


def test_full_quest_leaves_no_blank_lot(club, character):
    today = timezone.localdate()
    open_shop(club, "A", 0)
    quest = Quest.objects.create(club=club, name="Limited", max_completions=1)
    QuestCompletion.objects.create(quest=quest, character=character, date=today)
    open_shop(club, "B", 3)
    places = town_places(club, today)
    assert next(p for p in places if p.kind == "quest").hidden_reason == "full"
    lots = town_lots(places, min_gap=1, max_gap=3)
    kinds = [lot.place.name if lot.place else None for lot in lots]
    assert kinds[:3] == ["A", None, "B"]


def test_ended_action_leaves_no_blank_lot(club):
    today = timezone.localdate()
    open_shop(club, "A", 0)
    DowntimeAction.objects.create(club=club, name="Old", end_date=today - timedelta(days=1))
    open_shop(club, "B", 3)
    places = town_places(club, today)
    assert next(p for p in places if p.kind == "downtime").hidden_reason == "ended"
    lots = town_lots(places, min_gap=1, max_gap=3)
    kinds = [lot.place.name if lot.place else None for lot in lots]
    assert kinds[:3] == ["A", None, "B"]


def test_feature_off_kind_leaves_no_blank_lot(club):
    open_shop(club, "A", 0)
    Quest.objects.create(club=club, name="Hidden by toggle")
    open_shop(club, "B", 3)
    set_feature(club, "quests", False)
    club.refresh_from_db()
    places = town_places(club, timezone.localdate())
    assert next(p for p in places if p.kind == "quest").hidden_reason == "feature_off"
    lots = town_lots(places, min_gap=1, max_gap=3)
    kinds = [lot.place.name if lot.place else None for lot in lots]
    assert kinds[:3] == ["A", None, "B"]


def test_shops_feature_off_gives_no_blank_lots(club):
    open_shop(club, "A", 0)
    open_shop(club, "B", 5)
    shops_only_club(club)
    set_feature(club, "shops", False)
    club.refresh_from_db()
    places = town_places(club, timezone.localdate())
    assert all(not p.visible for p in places)
    assert town_lots(places) == []


def test_hidden_fixture_leaves_no_blank_lot(club):
    open_shop(club, "A", 0)
    cartographer = TownFixture.objects.create(club=club, kind="cartographer", street_position=1)
    open_shop(club, "B", 3)
    set_feature(club, "map", False)
    club.refresh_from_db()
    places = town_places(club, timezone.localdate())
    assert next(p for p in places if p.kind == "cartographer").hidden_reason == "feature_off"
    lots = town_lots(places, min_gap=1, max_gap=3)
    kinds = [lot.place.name if lot.place else None for lot in lots]
    assert kinds[:3] == ["A", None, "B"]
    assert cartographer.pk is not None


# --- New places append at the end of the street order (U243/U244) ---


def test_new_quest_and_action_append_after_last_place(club, other_club):
    shop = open_shop(club, "Shop", 3)
    quest = Quest.objects.create(club=club, name="Q")
    action = DowntimeAction.objects.create(club=club, name="D")
    assert (shop.street_position, quest.street_position, action.street_position) == (3, 4, 5)
    fixtures = town_fixtures(club)
    assert [f.street_position for f in fixtures] == [6, 7]
    # Another club's places never leak into this club's number space.
    other_quest = Quest.objects.create(club=other_club, name="Elsewhere")
    assert other_quest.street_position == 0
    assert Quest.objects.get(pk=quest.pk).street_position == 4


def test_explicit_position_wins(club):
    open_shop(club, "Shop", 0)
    quest = Quest.objects.create(club=club, name="Q", street_position=9)
    assert quest.street_position == 9
    action = DowntimeAction.objects.create(club=club, name="D")
    assert action.street_position == 10


def test_first_place_in_empty_club_gets_zero(other_club):
    quest = Quest.objects.create(club=other_club, name="First")
    assert quest.street_position == 0


# --- Fixtures (U247/U248) ---


@pytest.mark.story("U247")
def test_town_fixtures_creates_both_once(club):
    fixtures = town_fixtures(club)
    assert [f.kind for f in fixtures] == ["cartographer", "graveyard"]
    assert [f.building for f in fixtures] == ["tower", "chapel"]
    again = town_fixtures(club)
    assert [f.pk for f in again] == [f.pk for f in fixtures]
    assert TownFixture.objects.for_club(club).count() == 2


@pytest.mark.story("U248")
def test_town_fixture_unique_per_club_and_kind(club):
    town_fixtures(club)
    with pytest.raises(IntegrityError):
        TownFixture.objects.create(club=club, kind="cartographer")


# --- Registry and dom ids ---


def test_kind_registry_agrees_with_street_kinds():
    assert kind_feature_agrees_with_street_kinds()
    assert KIND_ORDER == (
        "shop",
        "quest",
        "downtime",
        "goal",
        "cartographer",
        "graveyard",
        "stall",
    )
    assert KINDS["quest"].default_building == "guild_hall"
    assert KINDS["downtime"].default_building == "inn"
    assert KINDS["cartographer"].default_building == "tower"
    assert KINDS["graveyard"].default_building == "chapel"


def test_dom_ids(club):
    shop = open_shop(club, "A", 0)
    quest = Quest.objects.create(club=club, name="Q")
    places = {p.name: p for p in town_places(club, timezone.localdate())}
    assert places["A"].dom_id == f"town-shop-{shop.pk}"
    assert places["Q"].dom_id == f"town-quest-{quest.pk}"
    assert places["Cartographer"].dom_id == "town-cartographer"
    assert places["Graveyard"].dom_id == "town-graveyard"
    lots = town_lots(list(places.values()))
    assert all(isinstance(lot, Lot) for lot in lots)
    assert lots[0].dom_id == f"town-shop-{shop.pk}"
    blank = next(lot for lot in lots if lot.is_blank)
    assert blank.dom_id == "" and blank.kind == ""
    assert FILLER_SHAPES[0] == "inn" and len(FILLER_SHAPES) == 10


# --- Data migration keeps shop positions and appends the rest (U253) ---


def _run_data_migration():
    module = importlib.import_module("shops.migrations.0010_town_street_positions")
    from django.apps import apps

    module.assign_town_positions(apps, None)


def test_data_migration_keeps_shop_positions_and_appends(club, other_club):
    # Pre-migration rows: shops with odd positions, quests/actions at the
    # default 0 (bulk_create bypasses the new save() append rule).
    shops = [
        Shop.objects.create(club=club, name="Zed", street_position=5),
        Shop.objects.create(club=club, name="Amy", street_position=0),
        Shop.objects.create(club=club, name="Mid", street_position=2),
    ]
    before = {s.pk: s.street_position for s in shops}
    Quest.objects.bulk_create(
        [
            Quest(club=club, name="beta quest"),
            Quest(club=club, name="Alpha quest"),
            Quest(club=club, name="Gamma quest"),
        ]
    )
    DowntimeAction.objects.bulk_create(
        [
            DowntimeAction(club=club, name="zebra action"),
            DowntimeAction(club=club, name="ant action"),
        ]
    )
    Quest.objects.bulk_create([Quest(club=other_club, name="Lone")])

    _run_data_migration()

    assert {s.pk: s.street_position for s in Shop.objects.for_club(club)} == before
    quests = list(Quest.objects.for_club(club).order_by("street_position"))
    assert [q.name for q in quests] == ["Alpha quest", "beta quest", "Gamma quest"]
    assert [q.street_position for q in quests] == [6, 7, 8]
    actions = list(DowntimeAction.objects.for_club(club).order_by("street_position"))
    assert [a.name for a in actions] == ["ant action", "zebra action"]
    assert [a.street_position for a in actions] == [9, 10]
    fixtures = list(TownFixture.objects.for_club(club).order_by("street_position"))
    assert [(f.kind, f.building, f.street_position) for f in fixtures] == [
        ("cartographer", "tower", 11),
        ("graveyard", "chapel", 12),
    ]
    # A club with no shops starts at 0.
    assert Quest.objects.get(club=other_club, name="Lone").street_position == 0
    assert [
        (f.kind, f.street_position)
        for f in TownFixture.objects.for_club(other_club).order_by("street_position")
    ] == [("cartographer", 1), ("graveyard", 2)]


def test_town_places_marks_visibility(club):
    today = timezone.localdate()
    open_shop(club, "Open", 0)
    Shop.objects.create(club=club, name="Shut", street_position=1)
    Quest.objects.create(club=club, name="Live")
    Quest.objects.create(club=club, name="Soon", start_date=today + timedelta(days=2))
    DowntimeAction.objects.create(club=club, name="Action")
    places = {p.name: p for p in town_places(club, today)}
    assert places["Open"].visible and places["Open"].hidden_reason == ""
    assert not places["Shut"].visible and places["Shut"].hidden_reason == "closed"
    assert places["Live"].visible
    assert not places["Soon"].visible and places["Soon"].hidden_reason == "upcoming"
    assert places["Action"].visible
    assert places["Cartographer"].visible and places["Graveyard"].visible
    assert places["Cartographer"].building == "tower"
    assert places["Graveyard"].building == "chapel"
