from datetime import timedelta

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.test import RequestFactory
from django.utils import timezone

from accounts.models import Membership, User
from agent_access.models import AgentConnection
from play_sessions import tables
from play_sessions.models import (
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
    TableUpdate,
)
from play_sessions.table_access import (
    can_finalize_table,
    can_run_table,
    guest_tables,
    table_runner_required,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U992")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(days=1)
    )


@pytest.fixture
def other_gm(club):
    user = User.objects.create_user("gm2@example.com", password="pw", display_name="GM Two")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    return user


def _wrapup(session, user, table=None, **kw):
    return SessionWrapup.objects.create(session=session, created_by=user, table=table, **kw)


def _fails(**kw):
    with pytest.raises(IntegrityError), transaction.atomic():
        SessionTable.objects.create(**kw)


# constraints


def test_second_default_table_fails(session):
    tables.default_table(session)
    _fails(session=session, is_default=True)


def test_second_table_for_one_gm_fails(session, game_master):
    SessionTable.objects.create(session=session, gm=game_master)
    _fails(session=session, gm=game_master)


def test_each_table_holds_an_active_wrapup(session, game_master, other_gm):
    a = SessionTable.objects.create(session=session, gm=game_master)
    b = SessionTable.objects.create(session=session, gm=other_gm)
    _wrapup(session, game_master, a)
    _wrapup(session, other_gm, b)
    with pytest.raises(IntegrityError), transaction.atomic():
        _wrapup(session, other_gm, a)


def test_one_untabled_wrapup_per_session(session, game_master):
    _wrapup(session, game_master)
    with pytest.raises(IntegrityError), transaction.atomic():
        _wrapup(session, game_master)


def test_undone_wrapup_frees_the_table(session, game_master):
    t = SessionTable.objects.create(session=session, gm=game_master)
    first = _wrapup(session, game_master, t)
    first.undone_at = timezone.now()
    first.save()
    _wrapup(session, game_master, t)


def test_one_pending_update_per_table(session):
    t = tables.default_table(session)
    TableUpdate.objects.create(table=t)
    with pytest.raises(IntegrityError), transaction.atomic():
        TableUpdate.objects.create(table=t)
    TableUpdate.objects.filter(table=t).update(status=TableUpdate.Status.RETURNED)
    TableUpdate.objects.create(table=t)


def test_update_idempotency_key(session, club, game_master):
    conn = AgentConnection.objects.create(user=game_master, club=club)
    t = tables.default_table(session)
    done = TableUpdate.Status.APPLIED
    TableUpdate.objects.create(table=t, connection=conn, idempotency_key="k", status=done)
    with pytest.raises(IntegrityError), transaction.atomic():
        TableUpdate.objects.create(table=t, connection=conn, idempotency_key="k", status=done)
    TableUpdate.objects.create(table=t, connection=conn, status=done)
    TableUpdate.objects.create(table=t, connection=conn, status=done)


# helpers


def test_default_table_twice_gives_one_row(session):
    assert tables.default_table(session) == tables.default_table(session)
    assert SessionTable.objects.filter(session=session).count() == 1


def test_tables_for_puts_default_first(session, game_master):
    SessionTable.objects.create(session=session, gm=game_master)
    result = list(tables.tables_for(session))
    assert result[0].is_default
    assert len(result) == 2


def test_my_table(session, game_master, other_gm):
    mine = SessionTable.objects.create(session=session, gm=game_master)
    assert tables.my_table(game_master, session) == mine
    assert tables.my_table(other_gm, session) is None


def test_seat_of(session, club, character, game_master):
    assert tables.seat_of(character, session) is None
    seat = SessionAttendance.objects.create(session=session, character=character, played=True)
    assert tables.seat_of(character, session).is_default
    t = SessionTable.objects.create(session=session, gm=game_master)
    seat.table = t
    seat.save()
    assert tables.seat_of(character, session) == t
    seat.played = False
    seat.save()
    assert tables.seat_of(character, session) is None


def test_table_characters_counts_null_table_as_default(session, character, game_master):
    SessionAttendance.objects.create(session=session, character=character, played=True)
    default = tables.default_table(session)
    other = SessionTable.objects.create(session=session, gm=game_master)
    assert list(tables.table_characters(default)) == [character]
    assert list(tables.table_characters(other)) == []


def test_table_link(session):
    t = tables.default_table(session)
    for name, part in [("attendance", "attendance"), ("wrapup", "wrap-up"), ("recap", "recap")]:
        url = tables.table_link(name, t)
        assert part in url
        assert url.endswith(f"?table={t.pk}")
    with pytest.raises(KeyError):
        tables.table_link("nope", t)


# state


def test_table_state(session, game_master):
    t = tables.default_table(session)
    assert tables.table_state(t) == tables.DRAFT
    update = TableUpdate.objects.create(table=t)
    assert tables.table_state(t) == tables.WAITING
    update.status = TableUpdate.Status.RETURNED
    update.save()
    assert tables.table_state(t) == tables.DRAFT
    wrapup = _wrapup(session, game_master, t)
    assert tables.table_state(t) == tables.DONE
    wrapup.undone_at = timezone.now()
    wrapup.save()
    assert tables.table_state(t) == tables.DRAFT


def test_untabled_wrapup_makes_default_table_done(session, game_master):
    t = tables.default_table(session)
    _wrapup(session, game_master)
    assert tables.table_state(t) == tables.DONE
    other = SessionTable.objects.create(session=session, gm=game_master)
    assert tables.table_state(other) == tables.DRAFT


# access


def test_run_table_rules(session, club, game_master, other_gm, club_admin, player):
    named = SessionTable.objects.create(session=session, gm=game_master)
    default = tables.default_table(session)
    assert can_run_table(game_master, named)
    assert not can_run_table(other_gm, named)
    assert can_run_table(club_admin, named)
    assert can_run_table(other_gm, default)
    assert not can_run_table(player, default)
    assert not can_run_table(player, named)
    assert not can_run_table(AnonymousUser(), default)


def test_demoted_gm_loses_table(session, game_master):
    t = SessionTable.objects.create(session=session, gm=game_master)
    Membership.objects.filter(user=game_master).update(is_game_master=False)
    assert not can_run_table(game_master, t)


def test_guest_runs_own_table_until_done(session, player, game_master):
    t = SessionTable.objects.create(session=session, gm=player, gm_is_guest=True)
    assert can_run_table(player, t)
    _wrapup(session, game_master, t)
    assert not can_run_table(player, t)


def test_guest_never_finalizes_and_a_gm_does(session, player, game_master, other_gm, club_admin):
    t = SessionTable.objects.create(session=session, gm=player, gm_is_guest=True)
    assert not can_finalize_table(player, t)
    assert can_finalize_table(other_gm, t)
    assert can_finalize_table(club_admin, t)
    named = SessionTable.objects.create(session=session, gm=game_master)
    assert can_finalize_table(game_master, named)
    assert not can_finalize_table(other_gm, named)


def test_guest_tables_lists_open_guest_tables(session, club, player, game_master):
    open_t = SessionTable.objects.create(session=session, gm=player, gm_is_guest=True)
    done_session = PlaySession.objects.create(club=club, title="Old", starts_at=timezone.now())
    done_t = SessionTable.objects.create(session=done_session, gm=player, gm_is_guest=True)
    _wrapup(done_session, game_master, done_t)
    gone = PlaySession.objects.create(
        club=club, title="Off", starts_at=timezone.now(), cancelled=True
    )
    SessionTable.objects.create(session=gone, gm=player, gm_is_guest=True)
    SessionTable.objects.create(session=gone, gm=game_master)
    assert list(guest_tables(player, club)) == [open_t]
    assert list(guest_tables(game_master, club)) == []


# decorator


def _call(user, club, session, query="", method="get"):
    @table_runner_required
    def view(request, club_slug, pk):
        return HttpResponse(str(request.table.pk))

    rf = RequestFactory()
    path = f"/x/?{query}" if query else "/x/"
    request = getattr(rf, method)(path)
    request.user = user
    request.club = club
    request.membership = Membership.objects.filter(user=user, club=club).first()
    return view(request, club.slug, session.pk)


def test_decorator_denies_a_player(session, club, player):
    with pytest.raises(PermissionDenied):
        _call(player, club, session)


def test_decorator_picks_given_own_and_default_table(session, club, game_master, other_gm):
    default = tables.default_table(session)
    assert _call(other_gm, club, session).content == str(default.pk).encode()
    mine = SessionTable.objects.create(session=session, gm=game_master)
    assert _call(game_master, club, session).content == str(mine.pk).encode()
    given = _call(game_master, club, session, f"table={default.pk}")
    assert given.content == str(default.pk).encode()


def test_decorator_rejects_table_of_another_session(session, club, game_master):
    other = PlaySession.objects.create(club=club, title="Other", starts_at=timezone.now())
    foreign = tables.default_table(other)
    with pytest.raises(Http404):
        _call(game_master, club, session, f"table={foreign.pk}")
