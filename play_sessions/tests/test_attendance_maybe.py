"""A Maybe member seated at attendance keeps the answer; early saves are noted (U1451)."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from play_sessions import tables
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance
from play_sessions.services_attendance import set_player_rsvp
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1451")]

NOTE = "Save attendance only after play."


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=3)
    )


@pytest.fixture
def maybe(club, session, game_master):
    user = User.objects.create_user("maybe@test.com", password="pw", display_name="Maybe")
    member = Membership.objects.create(user=user, club=club)
    char = Character.objects.create(name="Mabel", club=club, owner=member)
    set_player_rsvp(session, member, PlayerRSVP.Answer.MAYBE, game_master)
    return member, char


def _table_url(club, session):
    table = tables.default_table(session)
    return reverse("play_sessions:attendance", args=[club.slug, session.pk]) + f"?table={table.pk}"


def _seating_url(club, session):
    return reverse("play_sessions:seating", args=[club.slug, session.pk])


def _answer(session, member):
    return PlayerRSVP.objects.get(session=session, member=member).answer


def test_add_maybe_keeps_answer_and_lists_row(login, club, session, game_master, maybe):
    member, char = maybe
    client = login(game_master)
    url = _table_url(club, session)
    assert client.post(url, {"add_member": member.pk}).status_code == 302
    assert _answer(session, member) == PlayerRSVP.Answer.MAYBE
    response = client.get(url)
    rows = response.context["rows"]
    assert [r["member"] for r in rows] == [member]
    assert rows[0]["answer_label"] == "Maybe"
    assert rows[0]["characters"][0]["checked"] is False
    assert member.pk not in {m.pk for m in response.context["form"].fields["add_member"].queryset}


def test_save_keeps_seated_maybe_listed_on_a_new_login(login, club, session, game_master, maybe):
    member, char = maybe
    client = login(game_master)
    url = _table_url(club, session)
    client.post(url, {"add_member": member.pk})
    client.post(url, {f"members-{member.pk}": [char.pk]})
    assert SessionAttendance.objects.get(session=session, character=char).played is True
    assert _answer(session, member) == PlayerRSVP.Answer.MAYBE

    other = Client()
    other.force_login(game_master)
    rows = other.get(url).context["rows"]
    assert [r["member"] for r in rows] == [member]
    assert rows[0]["characters"][0]["checked"] is True
    other.post(url, {"confirm_empty": "1"})
    assert SessionAttendance.objects.get(session=session, character=char).played is False


def test_added_maybe_saved_without_tick_is_not_kept(login, club, session, game_master, maybe):
    member, char = maybe
    client = login(game_master)
    url = _table_url(club, session)
    client.post(url, {"add_member": member.pk})
    client.post(url, {"confirm_empty": "1"})
    assert not SessionAttendance.objects.filter(session=session, played=True).exists()
    assert client.get(url).context["rows"] == []


def test_mark_all_does_not_tick_added_maybe(login, club, session, game_master, maybe):
    member, char = maybe
    client = login(game_master)
    url = _table_url(club, session)
    client.post(url, {"add_member": member.pk})
    response = client.post(url, {"mark_all": "1"})
    assert response.context["rows"][0]["characters"][0]["checked"] is False


def test_seating_keeps_maybe_answer(login, club, session, game_master, maybe):
    member, char = maybe
    table = tables.default_table(session)
    client = login(game_master)
    url = _seating_url(club, session)
    client.post(url, {"add_member": member.pk})
    assert _answer(session, member) == PlayerRSVP.Answer.MAYBE
    response = client.post(url, {"came": [str(char.pk)], f"table-{char.pk}": table.pk})
    assert response.status_code == 302
    assert SessionAttendance.objects.get(session=session, character=char).played is True
    assert _answer(session, member) == PlayerRSVP.Answer.MAYBE
    rows, _ = client.get(url).context["rows"], None
    assert rows[0]["answer_label"] == "Maybe"


def test_early_note_on_both_pages_and_save_still_works(login, club, game_master, maybe):
    future = PlaySession.objects.create(
        club=club, title="Soon", starts_at=timezone.now() + timedelta(days=1)
    )
    member, char = maybe
    set_player_rsvp(future, member, PlayerRSVP.Answer.YES, game_master)
    client = login(game_master)
    table = tables.default_table(future)
    assert NOTE in client.get(_table_url(club, future)).content.decode()
    assert NOTE in client.get(_seating_url(club, future)).content.decode()
    client.post(_table_url(club, future), {f"members-{member.pk}": [char.pk]})
    assert SessionAttendance.objects.filter(session=future, played=True).count() == 1
    client.post(_seating_url(club, future), {"came": [], f"table-{char.pk}": ""})
    assert table is not None


def test_no_early_note_for_a_started_session(login, club, session, game_master, maybe):
    client = login(game_master)
    assert NOTE not in client.get(_table_url(club, session)).content.decode()
    assert NOTE not in client.get(_seating_url(club, session)).content.decode()
