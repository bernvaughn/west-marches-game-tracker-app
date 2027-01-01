"""A session stays open for guest GMs until every listed table is wrapped up."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions import session_guests as sg
from play_sessions import tables
from play_sessions.models import (
    PlaySession,
    SessionAttendance,
    SessionGuestGM,
    SessionTable,
    SessionWrapup,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U_PR_")]


def _new_session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(hours=3)
    )


@pytest.fixture
def session(club):
    return _new_session(club)


@pytest.fixture
def guest(club, session, other_player):
    member = Membership.objects.get(club=club, user=other_player)
    return SessionGuestGM.objects.create(session=session, membership=member)


def _wrap(session, table, gm):
    return SessionWrapup.objects.create(session=session, table=table, created_by=gm)


def _gm_table(session, gm):
    return SessionTable.objects.create(session=session, gm=gm)


def _seat(session, table, character):
    return SessionAttendance.objects.create(
        session=session, character=character, played=True, table=table
    )


def _agree(club, session, user, expected):
    assert sg.is_open(session) is expected
    assert sg.is_session_guest(user, session) is expected
    assert (session in sg.guest_sessions(user, club)) is expected


def _roster(club, session):
    return reverse("play_tracker:roster", args=[club.slug, session.pk])


def _add_url(club, session):
    return reverse("play_sessions:session_guest_add", args=[club.slug, session.pk])


def test_one_of_two_wrapped_up_stays_open(
    club, session, guest, game_master, club_admin, player, other_player, login
):
    mine = _gm_table(session, game_master)
    _gm_table(session, club_admin)
    _wrap(session, mine, game_master)
    _agree(club, session, other_player, True)
    assert login(other_player).get(_roster(club, session)).status_code == 200
    gm_client = login(game_master)
    member = Membership.objects.get(club=club, user=player)
    assert (
        gm_client.post(_add_url(club, session), {"membership": str(member.pk)}).status_code == 302
    )
    named = SessionGuestGM.objects.get(session=session, membership=member)
    remove = reverse("play_sessions:session_guest_remove", args=[club.slug, session.pk, named.pk])
    assert gm_client.post(remove).status_code == 302
    assert not SessionGuestGM.objects.filter(pk=named.pk).exists()


def test_all_wrapped_up_ends_and_undo_returns(
    club, session, guest, game_master, club_admin, player, other_player, login
):
    first = _gm_table(session, game_master)
    second = _gm_table(session, club_admin)
    _wrap(session, first, game_master)
    last = _wrap(session, second, club_admin)
    _agree(club, session, other_player, False)
    assert login(other_player).get(_roster(club, session)).status_code == 403
    member = Membership.objects.get(club=club, user=player)
    add = login(game_master).post(_add_url(club, session), {"membership": str(member.pk)})
    assert add.status_code == 403
    last.undone_at = timezone.now()
    last.save()
    _agree(club, session, other_player, True)


def test_idle_club_table_does_not_count(
    club, session, guest, game_master, club_admin, other_player
):
    first = _gm_table(session, game_master)
    second = _gm_table(session, club_admin)
    _agree(club, session, other_player, True)
    _wrap(session, first, game_master)
    _agree(club, session, other_player, True)
    _wrap(session, second, club_admin)
    _agree(club, session, other_player, False)


def test_seated_club_table_counts(club, session, guest, game_master, character, other_player):
    table = _gm_table(session, game_master)
    club_table = tables.default_table(session)
    _seat(session, club_table, character)
    _wrap(session, table, game_master)
    _agree(club, session, other_player, True)
    _wrap(session, club_table, game_master)
    _agree(club, session, other_player, False)


@pytest.mark.parametrize("with_table", [True, False])
def test_club_table_only(club, session, guest, game_master, other_player, with_table):
    club_table = tables.default_table(session)
    _agree(club, session, other_player, True)
    _wrap(session, club_table if with_table else None, game_master)
    _agree(club, session, other_player, False)


def test_session_without_table_rows(club, session, guest, game_master, other_player):
    assert sg.guest_sessions(other_player, club) == [session]
    _wrap(session, None, game_master)
    assert sg.guest_sessions(other_player, club) == []
    assert not SessionTable.objects.filter(session=session).exists()


def test_table_added_later_reopens(club, session, guest, game_master, club_admin, other_player):
    first = _gm_table(session, game_master)
    _wrap(session, first, game_master)
    _agree(club, session, other_player, False)
    second = _gm_table(session, club_admin)
    _agree(club, session, other_player, True)
    _wrap(session, second, club_admin)
    _agree(club, session, other_player, False)


def test_canceled_session(club, session, guest, other_player):
    session.cancelled = True
    session.save()
    _agree(club, session, other_player, False)


def test_guest_sessions_query_count_is_flat(
    club, guest, game_master, other_player, django_assert_num_queries
):
    one = sg.guest_sessions(other_player, club)
    assert len(one) == 1
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as single:
        sg.guest_sessions(other_player, club)
    member = Membership.objects.get(club=club, user=other_player)
    for _ in range(2):
        extra = _new_session(club)
        SessionGuestGM.objects.create(session=extra, membership=member)
        _gm_table(extra, game_master)
    with django_assert_num_queries(len(single)):
        assert len(sg.guest_sessions(other_player, club)) == 3
