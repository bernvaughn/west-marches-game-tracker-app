"""Open reward requests on the wrap-up screen."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from ledger.models import LedgerEntry
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance, SessionWrapup
from player_characters.models import Character
from player_items.models import PlayerNotice

pytestmark = [pytest.mark.django_db, pytest.mark.story("U707")]


@pytest.fixture(autouse=True)
def rsvp(character, played_session):
    PlayerRSVP.objects.create(session=played_session, member=character.owner, answer="yes")


@pytest.fixture
def url(club, played_session):
    return reverse("play_sessions:wrapup", args=[club.slug, played_session.pk])


def post_data(character, *ticked, **extra):
    data = {
        "once_token": "tok-w1",
        f"c{character.pk}-played": "on",
        f"c{character.pk}-xp": "",
        f"items_{character.pk}-TOTAL_FORMS": "1",
        f"items_{character.pk}-INITIAL_FORMS": "0",
        f"items_{character.pk}-MIN_NUM_FORMS": "0",
        f"items_{character.pk}-MAX_NUM_FORMS": "20",
        "reward_request": [str(pk) for pk in ticked],
    }
    data.update(extra)
    return data


def test_get_lists_open_requests_of_players(
    login, game_master, url, reward_request, make_reward_request, declined_request, club, player
):
    other_session = PlaySession.objects.create(
        club=club, title="Other", starts_at=reward_request.session.starts_at
    )
    make_reward_request(reward_request.character, other_session, coins=5)
    absent = Character.objects.create(
        club=club, owner=Membership.objects.get(user=player, club=club), name="Zed"
    )
    make_reward_request(absent, reward_request.session, coins=7)
    resp = login(game_master).get(url)
    assert resp.context["wrapup_requests"] == [reward_request]
    html = resp.content.decode()
    assert f'id="reward-request-{reward_request.pk}"' in html
    assert "checked" in html.split(f'id="reward-request-{reward_request.pk}"')[1][:40]
    assert "Silver locket" in html


def test_post_with_tick_adds_loot_and_handles(
    login, game_master, url, reward_request, character, item, played_session
):
    resp = login(game_master).post(
        url, post_data(character, reward_request.pk, **{f"c{character.pk}-coins_gp": "1"})
    )
    assert resp.status_code == 302, resp.context["form"].errors
    entry = LedgerEntry.objects.get(character=character, kind=LedgerEntry.Kind.AWARD)
    lines = list(entry.lines.all())
    assert sum(line.coins or 0 for line in lines) == 500 + 100
    assert any(line.item_id == item.pk and line.quantity == 2 for line in lines)
    reward_request.refresh_from_db()
    reward_request.message.refresh_from_db()
    assert reward_request.message.status == "handled"
    assert reward_request.wrapup == SessionWrapup.objects.get(session=played_session)
    assert reward_request.decided_by == game_master
    assert PlayerNotice.objects.count() == 1


def test_post_without_tick_leaves_request_open(login, game_master, url, reward_request, character):
    login(game_master).post(url, post_data(character))
    reward_request.message.refresh_from_db()
    assert reward_request.message.status == "open"
    assert not LedgerEntry.objects.filter(character=character).exists()
    assert PlayerNotice.objects.count() == 0


def test_refusals(
    login, game_master, url, reward_request, character, make_reward_request, club, player
):
    handled = make_reward_request(character, reward_request.session, status="handled", coins=9)
    other_session = PlaySession.objects.create(
        club=club, title="Other", starts_at=reward_request.session.starts_at
    )
    elsewhere = make_reward_request(character, other_session, coins=9)
    client = login(game_master)
    for bad in (handled, elsewhere):
        resp = client.post(url, post_data(character, reward_request.pk, bad.pk))
        assert resp.status_code == 200
        assert resp.context["form"].non_field_errors()
    resp = client.post(
        url, post_data(character, reward_request.pk, **{f"c{character.pk}-played": ""})
    )
    assert resp.status_code == 200
    assert not SessionWrapup.objects.exists()
    reward_request.message.refresh_from_db()
    assert reward_request.message.status == "open"


def test_undo_reopens(
    login, game_master, url, club, reward_request, make_reward_request, character
):
    SessionAttendance.objects.filter(character=character).update(played=True)
    client = login(game_master)
    client.post(url, post_data(character, reward_request.pk))
    reward_request.message.refresh_from_db()
    assert reward_request.message.status == "handled"
    untouched = make_reward_request(character, reward_request.session, coins=3)
    undo = reverse("play_sessions:wrapup_undo", args=[club.slug, reward_request.session.pk])
    client.post(undo, {"once_token": "tok-undo"})
    reward_request.refresh_from_db()
    reward_request.message.refresh_from_db()
    assert reward_request.message.status == "open"
    assert reward_request.wrapup is None and reward_request.decided_by is None
    assert reward_request.decided_at is None
    untouched.message.refresh_from_db()
    assert untouched.message.status == "open"
