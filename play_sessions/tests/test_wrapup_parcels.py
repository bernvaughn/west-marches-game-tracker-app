"""One-time and shared loot parcels at the GM wrap-up."""

from datetime import UTC, datetime

import pytest
from django.urls import reverse

from accounts.models import Membership
from ledger.models import LootParcel
from ledger.parcels import parcels_for
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance, SessionWrapup
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2367")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


@pytest.fixture
def cast(club, session, player):
    m = Membership.objects.get(user=player, club=club)
    PlayerRSVP.objects.create(session=session, member=m, answer="yes")
    char = Character.objects.create(club=club, owner=m, name="Aria")
    SessionAttendance.objects.create(session=session, character=char, played=True)
    return char


@pytest.fixture
def url(club, session):
    return reverse("play_sessions:wrapup", args=[club.slug, session.pk])


@pytest.fixture
def once(club, game_master):
    return LootParcel.objects.create(
        club=club, name="Hoard", coins=100, one_time=True, created_by=game_master
    )


@pytest.fixture
def shared(club, game_master):
    return LootParcel.objects.create(
        club=club, name="Pile", coins=100, kind="shared", created_by=game_master
    )


def post(char, **extra):
    data = {
        "once_token": "tok1",
        f"c{char.pk}-played": "on",
        "recap": "Won.",
        f"items_{char.pk}-TOTAL_FORMS": "1",
        f"items_{char.pk}-INITIAL_FORMS": "0",
        f"items_{char.pk}-MIN_NUM_FORMS": "0",
        f"items_{char.pk}-MAX_NUM_FORMS": "20",
    }
    data.update(extra)
    return data


def test_shared_parcel_is_not_offered_or_prefilled(login, game_master, url, cast, shared):
    resp = login(game_master).get(url, {"parcel": shared.pk})
    assert shared not in resp.context["parcels"]
    assert resp.context["selected_parcel"] is None


def test_per_character_parcel_still_prefills(login, game_master, url, cast, club):
    p = LootParcel.objects.create(club=club, name="Plain", coins=100)
    resp = login(game_master).get(url, {"parcel": p.pk})
    assert p in resp.context["parcels"]
    assert resp.context["selected_parcel"] == p


def test_saving_marks_one_time_parcel_given_out(login, game_master, url, cast, once, session):
    client = login(game_master)
    assert once in client.get(url).context["parcels"]
    client.post(url, post(cast, parcel=once.pk))
    once.refresh_from_db()
    wrapup = SessionWrapup.objects.get(session=session)
    assert once.given_out_wrapup == wrapup
    assert wrapup.created_by == game_master
    assert once.is_given_out
    assert once not in parcels_for(once.club, one_time=True)


def test_second_use_is_refused_and_writes_nothing(
    login, game_master, url, cast, once, club, session
):
    login(game_master).post(url, post(cast, parcel=once.pk))
    other = PlaySession.objects.create(club=club, title="Two", starts_at=session.starts_at)
    other_url = reverse("play_sessions:wrapup", args=[club.slug, other.pk])
    login(game_master).post(other_url, post(cast, parcel=once.pk, once_token="tok2"))
    assert not SessionWrapup.objects.filter(session=other).exists()
    once.refresh_from_db()
    assert once.given_out_wrapup.session == session


def test_undo_frees_the_parcel(login, game_master, url, cast, once, club, session):
    client = login(game_master)
    client.post(url, post(cast, parcel=once.pk))
    undo = reverse("play_sessions:wrapup_undo", args=[club.slug, session.pk])
    client.post(undo, {"once_token": "undo1"})
    once.refresh_from_db()
    assert once.given_out_wrapup is None
    assert once in client.get(url).context["parcels"]


def test_guest_mode_picker_has_no_one_time_parcels(club, once):
    assert once not in parcels_for(club)
    assert once in parcels_for(club, one_time=True)
