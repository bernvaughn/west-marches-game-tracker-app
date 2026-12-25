"""A GM or club admin adds a table run by another GM or club admin."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from accounts.names import person_name
from play_sessions.models import PlaySession, SessionTable
from play_sessions.tables_forms import AddTableForm, gm_candidates

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1453")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(days=1)
    )


@pytest.fixture
def other_gm(club):
    user = User.objects.create_user("zed@example.com", password="pw", display_name="Zed")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    return user


def _add(club, session):
    return reverse("play_sessions:table_add", args=[club.slug, session.pk])


def test_gm_adds_table_for_another_gm(club, session, game_master, other_gm, login):
    response = login(game_master).post(_add(club, session), {"runner": str(other_gm.pk)})
    assert response.status_code == 302
    table = SessionTable.objects.get(session=session, gm=other_gm)
    assert table.gm_is_guest is False


def test_gm_adds_table_for_club_admin(club, session, game_master, club_admin, login):
    login(game_master).post(_add(club, session), {"runner": str(club_admin.pk)})
    table = SessionTable.objects.get(session=session, gm=club_admin)
    assert table.gm_is_guest is False


def test_runner_with_table_is_not_offered_and_forged_post_fails(
    club, session, game_master, other_gm, login
):
    SessionTable.objects.create(session=session, gm=other_gm)
    assert other_gm not in gm_candidates(session, game_master)
    login(game_master).post(_add(club, session), {"runner": str(other_gm.pk)})
    assert session.tables.filter(gm=other_gm).count() == 1


def test_acting_user_only_in_me(club, session, game_master, other_gm):
    form = AddTableForm(session=session, user=game_master)
    assert game_master not in gm_candidates(session, game_master)
    assert form.me_choices
    assert form.has_others


def test_help_text_on_session_page(club, session, game_master, other_gm, login):
    response = login(game_master).get(
        reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    )
    assert (
        "A club admin who is not a game master can also run a table." in response.content.decode()
    )


def test_blank_name_shows_email_name(club, session, game_master, login):
    user = User.objects.create_user("quinn@example.com", password="pw", display_name="")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    form = AddTableForm(session=session, user=game_master)
    labels = [label for _, opts in form.runner_groups for _, label in opts]
    assert "quinn" in labels
    table = SessionTable.objects.create(session=session, gm=user)
    assert table.label == "quinn's table"


def test_person_name():
    assert person_name(User(email="a@b.c", display_name="Ann")) == "Ann"
    assert person_name(User(email="bob@b.c", display_name="")) == "bob"
    assert person_name(User(email="", display_name="")) == "Member"
