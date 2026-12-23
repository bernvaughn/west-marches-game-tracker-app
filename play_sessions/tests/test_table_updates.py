from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Membership
from items.models import Item
from play_sessions.models import PlayerRSVP, PlaySession, SessionTable, SessionWrapup
from play_sessions.table_updates import PayloadError, payload_to_wrapup_data, validate_payload
from play_sessions.wrapup import save_wrapup
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U995")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Day", starts_at=timezone.now() + timedelta(days=1)
    )


@pytest.fixture
def table(session, game_master):
    return SessionTable.objects.create(session=session, gm=game_master)


@pytest.fixture
def aria(character):
    return character


@pytest.fixture
def bob(club, other_player):
    owner = Membership.objects.get(user=other_player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Bob")


def errors_of(payload, table, proposer):
    with pytest.raises(PayloadError) as exc:
        validate_payload(payload, table, proposer)
    return exc.value.errors


def test_good_payload_is_cleaned(table, game_master, aria, item):
    payload = {
        "played": [aria.pk, aria.pk],
        "characters": [
            {
                "character_id": aria.pk,
                "xp": 300,
                "points": None,
                "coins_cp": 500,
                "items": [{"item_id": item.pk, "quantity": 1, "junk": 1}],
                "junk": 2,
            }
        ],
        "recap": "Done.",
        "junk": 3,
    }
    assert validate_payload(payload, table, game_master) == {
        "played": [aria.pk],
        "characters": [
            {
                "character_id": aria.pk,
                "xp": 300,
                "coins_cp": 500,
                "items": [{"item_id": item.pk, "quantity": 1}],
            }
        ],
        "recap": "Done.",
    }


def test_empty_payload_is_good(table, game_master):
    assert validate_payload({}, table, game_master) == {
        "played": [],
        "characters": [],
        "recap": "",
    }


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"played": "x"},
        {"characters": {}},
        {"recap": 5},
        {"played": [True]},
        {"played": [1], "characters": [{"character_id": 1, "xp": "5"}]},
        {"characters": [{"character_id": True}]},
    ],
)
def test_bad_shape_is_refused(payload, table, game_master):
    assert errors_of(payload, table, game_master)


def test_other_club_and_missing_character_give_one_sentence(
    table, game_master, other_club, other_player
):
    foreign = Character.objects.create(
        club=other_club,
        owner=Membership.objects.create(user=other_player, club=other_club),
        name="Far",
    )
    a = errors_of({"played": [foreign.pk]}, table, game_master)
    b = errors_of({"played": [999999]}, table, game_master)
    assert a[0].replace(str(foreign.pk), "N") == b[0].replace("999999", "N")


def test_line_needs_played(table, game_master, aria):
    errs = errors_of({"characters": [{"character_id": aria.pk, "xp": 1}]}, table, game_master)
    assert "not in played" in errs[0]


def test_one_line_per_character(table, game_master, aria):
    payload = {
        "played": [aria.pk],
        "characters": [{"character_id": aria.pk}, {"character_id": aria.pk}],
    }
    assert "more than one line" in errors_of(payload, table, game_master)[0]


@pytest.mark.parametrize("field", ["xp", "points", "coins_cp", "quantity"])
@pytest.mark.parametrize("value", [0, -1])
def test_amount_must_be_positive(field, value, table, game_master, aria, item):
    line = {"character_id": aria.pk, "items": [{"item_id": item.pk, "quantity": 1}]}
    if field == "quantity":
        line["items"][0]["quantity"] = value
    else:
        line[field] = value
    errs = errors_of({"played": [aria.pk], "characters": [line]}, table, game_master)
    assert "positive" in errs[0]


def test_retired_item_is_refused(table, game_master, aria, club):
    old = Item.objects.create(club=club, name="Old", retired=True)
    line = {"character_id": aria.pk, "items": [{"item_id": old.pk, "quantity": 1}]}
    errs = errors_of({"played": [aria.pk], "characters": [line]}, table, game_master)
    assert "Item" in errs[0]


def test_other_club_item_is_refused(table, game_master, aria, other_club):
    far = Item.objects.create(club=other_club, name="Far")
    line = {"character_id": aria.pk, "items": [{"item_id": far.pk, "quantity": 1}]}
    errs = errors_of({"played": [aria.pk], "characters": [line]}, table, game_master)
    assert "Item" in errs[0]


def test_points_need_downtime(table, game_master, aria, club, club_features_off):
    club_features_off(club, "downtime")
    payload = {"played": [aria.pk], "characters": [{"character_id": aria.pk, "points": 1}]}
    assert "Downtime is off" in errors_of(payload, table, game_master)[0]


@pytest.mark.story("U1003")
def test_guest_cannot_reward_own_character(session, player, aria, bob):
    table = SessionTable.objects.create(session=session, gm=player, gm_is_guest=True)
    own = {"played": [aria.pk], "characters": [{"character_id": aria.pk, "xp": 5}]}
    assert "your own character" in errors_of(own, table, player)[0]
    assert validate_payload({"played": [aria.pk]}, table, player)["played"] == [aria.pk]
    other = {"played": [bob.pk], "characters": [{"character_id": bob.pk, "xp": 5}]}
    assert validate_payload(other, table, player)


def test_every_problem_is_listed(table, game_master, aria):
    payload = {
        "played": [aria.pk],
        "characters": [{"character_id": aria.pk, "xp": 0, "coins_cp": -5}],
    }
    assert len(errors_of(payload, table, game_master)) == 2


def test_to_wrapup_data(table, game_master, aria, bob, item, django_assert_num_queries):
    payload = {
        "played": [aria.pk, bob.pk],
        "characters": [
            {
                "character_id": aria.pk,
                "xp": 10,
                "points": 2,
                "coins_cp": 50,
                "items": [{"item_id": item.pk, "quantity": 3}],
            }
        ],
        "recap": "Hi",
    }
    cleaned = validate_payload(payload, table, game_master)
    with django_assert_num_queries(2):
        data = payload_to_wrapup_data(cleaned, table)
    assert data.played == {aria: True, bob: True}
    assert data.xp == {aria: 10}
    assert data.points == {aria: 2}
    assert [(ln.coins, ln.item, ln.quantity) for ln in data.loot[aria]] == [
        (50, None, 0),
        (0, item, 3),
    ]
    assert data.recap == "Hi"
    assert data.map_credits == []


def test_round_trip_saves(table, session, game_master, player, aria, item):
    PlayerRSVP.objects.create(
        session=session, member=player.memberships.get(club=session.club), answer="yes"
    )
    payload = {
        "played": [aria.pk],
        "characters": [{"character_id": aria.pk, "xp": 10, "coins_cp": 5}],
        "recap": "Ok",
    }
    data = payload_to_wrapup_data(validate_payload(payload, table, game_master), table)
    wrapup = save_wrapup(session, game_master, data)
    assert isinstance(wrapup, SessionWrapup)
    assert wrapup.undone_at is None
