"""The wrap-up page folds each character's extras."""

import re
from datetime import UTC, datetime

import pytest
from django.urls import reverse

from accounts.models import Membership, Message
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance
from player_characters.models import Character
from rewards.models import RewardRequest, RewardRequestLine

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2336")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


@pytest.fixture
def cast(club, session, player, other_player):
    chars = []
    for user, name in ((player, "Aria"), (other_player, "Bram")):
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        char = Character.objects.create(club=club, owner=m, name=name)
        SessionAttendance.objects.create(session=session, character=char, played=True)
        chars.append(char)
    return chars


@pytest.fixture
def url(club, session):
    return reverse("play_sessions:wrapup", args=[club.slug, session.pk])


def post_data(cast, **extra):
    data = {"once_token": "tok-f1"}
    for char in cast:
        data[f"c{char.pk}-played"] = "on"
        data[f"items_{char.pk}-TOTAL_FORMS"] = "1"
        data[f"items_{char.pk}-INITIAL_FORMS"] = "0"
        data[f"items_{char.pk}-MIN_NUM_FORMS"] = "0"
        data[f"items_{char.pk}-MAX_NUM_FORMS"] = "20"
    data.update(extra)
    return data


def folds(resp):
    """Map character pk to (is_open, summary text) for each fold on the page."""
    html = resp.content.decode()
    found = {}
    for block in html.split('data-wrapup-row="')[1:]:
        pk = int(block.split('"', 1)[0])
        tag = re.search(r"<details[^>]*data-wrapup-fold[^>]*>", block).group(0)
        text = re.search(r"data-wrapup-extras>([^<]*)<", block).group(1)
        found[pk] = (" open" in tag, text)
    return found


def make_request(club, char, session, **fields):
    message = Message.objects.create(
        club=club,
        sender=char.owner,
        character=char,
        body="Rewards earned in play.",
        kind=Message.Kind.REWARD_REQUEST,
        status=Message.Status.OPEN,
    )
    return RewardRequest.objects.create(
        club=club, message=message, character=char, session=session, **fields
    )


def test_blank_rows_start_closed(login, game_master, url, cast):
    resp = login(game_master).get(url)
    state = folds(resp)
    assert state == {c.pk: (False, "no extras") for c in cast}
    html = resp.content.decode()
    assert "Add another item" in html
    assert f'name="items_{cast[0].pk}-TOTAL_FORMS" value="1"' in html


def test_value_opens_only_its_row(login, game_master, url, cast):
    a, b = cast
    resp = login(game_master).post(url, post_data(cast, **{f"c{a.pk}-xp": "-1"}))
    state = folds(resp)
    assert state[a.pk][0] is True
    assert state[b.pk] == (False, "no extras")


def test_value_summary(login, game_master, url, cast):
    a, _ = cast
    data = post_data(cast, **{f"c{a.pk}-coins_gp": "2", "recap": ""})
    data[f"c{a.pk}-xp"] = "-5"
    resp = login(game_master).post(url, data)
    assert folds(resp)[a.pk] == (True, "+2 gp")


def test_item_error_opens_row(login, game_master, url, cast, item):
    a, b = cast
    data = post_data(
        cast, **{f"items_{a.pk}-0-item": str(item.pk), f"items_{a.pk}-0-quantity": "0"}
    )
    resp = login(game_master).post(url, data)
    state = folds(resp)
    assert state[a.pk] == (True, "1 item")
    assert state[b.pk][0] is False


def test_ticked_request_opens_row(login, game_master, url, club, session, cast):
    a, b = cast
    make_request(club, a, session, ask_loot=True, coins=100)
    resp = login(game_master).get(url)
    state = folds(resp)
    assert state[a.pk][0] is True
    assert state[b.pk][0] is False


def test_unticked_request_keeps_row_closed(login, game_master, url, club, session, cast, item):
    a, b = cast
    make_request(club, a, session, ask_loot=True, coins=100)
    data = post_data(
        cast, **{f"items_{b.pk}-0-item": str(item.pk), f"items_{b.pk}-0-quantity": "0"}
    )
    state = folds(login(game_master).post(url, data))
    assert state[a.pk] == (False, "no extras")
    assert state[b.pk][0] is True


def test_closed_fold_values_still_save(login, game_master, url, cast):
    a, _ = cast
    resp = login(game_master).post(url, post_data(cast, **{f"c{a.pk}-xp": "40"}))
    assert resp.status_code == 302
    a.refresh_from_db()
    assert a.xp == 40


def test_parcel_prefill_opens_with_summary(login, game_master, url, club, cast):
    from ledger.models import LootParcel

    parcel = LootParcel.objects.create(club=club, name="Cave", coins=500)
    resp = login(game_master).get(url, {"parcel": parcel.pk})
    assert set(folds(resp).values()) == {(True, "+5 gp")}


def test_result_line_merges_repeated_items(login, game_master, url, club, session, cast, item):
    from items.models import Item

    a, _ = cast
    pelt = Item.objects.create(club=club, name="Wolf pelt")
    req = make_request(club, a, session, ask_loot=True)
    RewardRequestLine.objects.create(request=req, item=item, quantity=2)
    data = post_data(
        cast,
        **{
            f"items_{a.pk}-TOTAL_FORMS": "2",
            f"items_{a.pk}-0-item": str(item.pk),
            f"items_{a.pk}-0-quantity": "1",
            f"items_{a.pk}-1-item": str(pelt.pk),
            f"items_{a.pk}-1-quantity": "1",
            "reward_request": [str(req.pk)],
        },
    )
    client = login(game_master)
    assert client.post(url, data).status_code == 302
    html = client.get(url).content.decode()
    plain = re.sub(r"\s+", " ", html.replace("&times;", "×"))
    assert f"3 × {item.name}" in plain
    assert plain.count(f"× {item.name}") == 1
    assert "1 × Wolf pelt" in plain
