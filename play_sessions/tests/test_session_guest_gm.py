"""A GM or club admin names a guest GM for a whole session."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions import session_guests as sg
from play_sessions.models import PlaySession, SessionGuestGM, SessionTable, SessionWrapup

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2437")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(hours=3)
    )


def _member(club, user):
    return Membership.objects.get(club=club, user=user)


def _add(club, session):
    return reverse("play_sessions:session_guest_add", args=[club.slug, session.pk])


def _remove(club, session, guest):
    return reverse("play_sessions:session_guest_remove", args=[club.slug, session.pk, guest.pk])


def _name(club, session, player):
    return SessionGuestGM.objects.create(session=session, membership=_member(club, player))


def test_gm_names_and_removes(club, session, game_master, player, login):
    client = login(game_master)
    member = _member(club, player)
    response = client.post(_add(club, session), {"membership": str(member.pk)})
    assert response.status_code == 302
    assert response.url.endswith("#section-tables")
    guest = SessionGuestGM.objects.get(session=session)
    assert guest.membership == member
    assert guest.added_by == game_master
    assert client.post(_remove(club, session, guest)).status_code == 302
    assert not SessionGuestGM.objects.exists()


def test_club_admin_names(club, session, club_admin, player, login):
    login(club_admin).post(_add(club, session), {"membership": str(_member(club, player).pk)})
    assert SessionGuestGM.objects.filter(session=session).count() == 1


def test_player_gets_403(club, session, player, login):
    client = login(player)
    member = _member(club, player)
    assert client.post(_add(club, session), {"membership": str(member.pk)}).status_code == 403
    guest = _name(club, session, player)
    assert client.post(_remove(club, session, guest)).status_code == 403
    assert SessionGuestGM.objects.count() == 1


def test_remove_unknown_is_404(club, session, game_master, login):
    assert (
        login(game_master).post(_remove(club, session, SessionGuestGM(pk=999))).status_code == 404
    )


def test_candidates_leave_out_gms_admins_and_named(club, session, game_master, club_admin, player):
    assert [m.user for m in sg.candidates(session)] == [player]
    _name(club, session, player)
    assert sg.candidates(session) == []


def test_card_shows_names_for_gm_only(club, session, game_master, player, login):
    _name(club, session, player)
    url = reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    page = login(game_master).get(url).content.decode()
    assert "Guest GMs for this session" in page
    assert "Add guest GM" not in page  # nobody left to add
    assert "Guest GMs for this session" not in login(player).get(url).content.decode()


def test_is_session_guest_lifecycle(club, session, game_master, player):
    other = PlaySession.objects.create(club=club, title="Other", starts_at=timezone.now())
    guest = _name(club, session, player)
    assert sg.is_session_guest(player, session)
    assert not sg.is_session_guest(player, other)
    assert not sg.is_session_guest(game_master, session)
    assert sg.guest_sessions(player, club) == [session]
    guest.delete()
    assert not sg.is_session_guest(player, session)


def test_wrapup_ends_access(club, session, game_master, player):
    _name(club, session, player)
    wrapup = SessionWrapup.objects.create(session=session, created_by=game_master)
    assert not sg.is_session_guest(player, session)
    assert sg.guest_sessions(player, club) == []
    wrapup.undone_at = timezone.now()
    wrapup.save()
    assert sg.is_session_guest(player, session)


def test_cancel_ends_access(club, session, player):
    _name(club, session, player)
    session.cancelled = True
    session.save()
    assert not sg.is_session_guest(player, session)
    assert sg.guest_sessions(player, club) == []


def test_naming_changes_no_flag_and_table_is_guest(club, session, game_master, player, login):
    member = _member(club, player)
    flags = (member.is_game_master, member.is_club_admin)
    client = login(game_master)
    client.post(_add(club, session), {"membership": str(member.pk)})
    member.refresh_from_db()
    assert (member.is_game_master, member.is_club_admin) == flags
    add = reverse("play_sessions:table_add", args=[club.slug, session.pk])
    client.post(add, {"runner": str(player.pk), "name": "Door"})
    assert SessionTable.objects.get(session=session, gm=player).gm_is_guest is True
