from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.approvals import pending_approvals
from accounts.models import Membership
from accounts.session_desk import build_session_day
from conftest import _member
from play_sessions.approvals import pending_table_updates
from play_sessions.models import PlaySession, SessionTable, TableUpdate
from play_sessions.table_access import state_label

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1072")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(minutes=5)
    )


@pytest.fixture
def riley(club):
    return _member(club, "riley@example.com", "Riley", is_game_master=True)


@pytest.fixture
def sam(club):
    return _member(club, "sam@example.com", "Sam", is_game_master=True)


def _update(table, by):
    return TableUpdate.objects.create(table=table, proposed_by=by, status="pending")


def test_default_table_gm_can_review(session, riley, sam):
    table = SessionTable.objects.create(session=session, is_default=True)
    _update(table, riley)
    assert state_label(sam, table) == "Ready to review"


def test_named_table_proposer_leaves_only_admin(session, riley, sam):
    table = SessionTable.objects.create(session=session, name="Cellar", gm=riley)
    _update(table, riley)
    assert state_label(sam, table) == "Waiting for a club admin"


def test_named_table_names_owner(session, riley, sam, player):
    table = SessionTable.objects.create(session=session, name="Cellar", gm=riley)
    _update(table, player)
    assert state_label(sam, table) == "Waiting for Riley or a club admin"


def test_guest_table_names_two_then_a_gm(club, session, riley, sam, player):
    guest = _member(club, "g@example.com", "Guest")
    table = SessionTable.objects.create(session=session, name="X", gm=guest, gm_is_guest=True)
    _update(table, guest)
    assert state_label(player, table) == "Waiting for Riley, Sam or a club admin"
    _member(club, "t@example.com", "Third", is_game_master=True)
    assert state_label(player, table) == "Waiting for a GM or a club admin"


def test_same_label_on_page_card_and_wrapup(club, session, riley, sam, login):
    table = SessionTable.objects.create(session=session, name="Cellar", gm=riley)
    _update(table, None)
    want = "Waiting for Riley or a club admin"
    client = login(sam)
    page = client.get(
        reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    ).content.decode()
    assert want in page
    wrap = client.get(
        reverse("play_sessions:wrapup", args=[club.slug, session.pk]) + f"?table={table.pk}"
    )
    assert want in wrap.content.decode()
    card = build_session_day(sam, club, timezone.now())
    assert want in [o["state_label"] for o in card["others"]]


def test_provider_counts_by_access(club, session, riley, sam, player, club_admin, rf):
    default = SessionTable.objects.create(session=session, is_default=True)
    named = SessionTable.objects.create(session=session, name="Cellar", gm=riley)
    _update(default, player)
    _update(named, player)

    def run(user):
        request = rf.get("/")
        request.user, request.club = user, club
        request.membership = Membership.objects.get(user=user, club=club)
        return pending_table_updates(request)

    assert run(sam)[1] == 1
    assert run(riley)[1] == 2
    assert run(club_admin)[1] == 2
    assert run(player) is None
    assert run(sam)[2].endswith(f"/{default.updates.first().pk}/")
    request = rf.get("/")
    request.user, request.club = riley, club
    request.membership = Membership.objects.get(user=riley, club=club)
    assert any(item[0] == "Table updates" for item in pending_approvals(request))
