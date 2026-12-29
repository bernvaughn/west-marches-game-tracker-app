from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from play_sessions import tables
from play_sessions.hooks_wrapup import wrapup_button, wrapup_status
from play_sessions.models import (
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
    TableUpdate,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U994")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=3)
    )


@pytest.fixture
def other_gm(club):
    user = User.objects.create_user("gm2@example.com", password="pw", display_name="GM Two")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    return user


def _add_url(club, session):
    return reverse("play_sessions:table_add", args=[club.slug, session.pk])


def _remove_url(club, session, table):
    return reverse("play_sessions:table_remove", args=[club.slug, session.pk, table.pk])


def _detail(client, club, session):
    url = reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    return client.get(url)


def _named_table(session, gm, name=""):
    return SessionTable.objects.create(session=session, gm=gm, name=name)


def _seat(session, character, table):
    return SessionAttendance.objects.create(
        session=session, character=character, played=True, table=table
    )


def test_gm_adds_table_with_blank_name(club, session, game_master, login):
    response = login(game_master).post(_add_url(club, session), {"name": ""})
    assert response.status_code == 302
    table = SessionTable.objects.get(session=session, gm=game_master)
    assert table.label == f"{game_master.display_name}'s table"
    assert table.created_by == game_master


def test_gm_adds_table_with_name(club, session, game_master, login):
    login(game_master).post(_add_url(club, session), {"name": "Dungeon of Doom"})
    assert SessionTable.objects.get(session=session, gm=game_master).name == "Dungeon of Doom"


def test_second_table_for_same_gm_is_refused(club, session, game_master, login):
    client = login(game_master)
    client.post(_add_url(club, session), {"name": "One"})
    client.post(_add_url(club, session), {"name": "Two"})
    assert SessionTable.objects.filter(session=session, gm=game_master).count() == 1


def test_club_admin_adds_table(club, session, club_admin, login):
    login(club_admin).post(_add_url(club, session), {})
    assert SessionTable.objects.filter(session=session, gm=club_admin).exists()


def test_player_cannot_add_table(club, session, player, login):
    response = login(player).post(_add_url(club, session), {"name": "x"})
    assert response.status_code == 403
    assert not SessionTable.objects.filter(session=session, gm=player).exists()


def test_cancelled_session_refuses_add(club, session, game_master, login):
    session.cancelled = True
    session.save()
    login(game_master).post(_add_url(club, session), {})
    assert not SessionTable.objects.filter(session=session, gm=game_master).exists()


def test_add_needs_post(club, session, game_master, login):
    assert login(game_master).get(_add_url(club, session)).status_code == 405


def test_owner_removes_empty_table(club, session, game_master, login):
    table = _named_table(session, game_master)
    login(game_master).post(_remove_url(club, session, table))
    assert not SessionTable.objects.filter(pk=table.pk).exists()


def test_club_admin_removes_table(club, session, game_master, club_admin, login):
    table = _named_table(session, game_master)
    login(club_admin).post(_remove_url(club, session, table))
    assert not SessionTable.objects.filter(pk=table.pk).exists()


def test_other_gm_cannot_remove(club, session, game_master, other_gm, login):
    table = _named_table(session, game_master)
    response = login(other_gm).post(_remove_url(club, session, table))
    assert response.status_code == 403
    assert SessionTable.objects.filter(pk=table.pk).exists()


def test_player_cannot_remove(club, session, game_master, player, login):
    table = _named_table(session, game_master)
    response = login(player).post(_remove_url(club, session, table))
    assert response.status_code == 403
    assert SessionTable.objects.filter(pk=table.pk).exists()


def test_remove_refused_with_seat(club, session, game_master, character, login):
    table = _named_table(session, game_master)
    _seat(session, character, table)
    login(game_master).post(_remove_url(club, session, table))
    assert SessionTable.objects.filter(pk=table.pk).exists()


def test_remove_refused_with_undone_wrapup(club, session, game_master, login):
    table = _named_table(session, game_master)
    SessionWrapup.objects.create(
        session=session, created_by=game_master, table=table, undone_at=timezone.now()
    )
    login(game_master).post(_remove_url(club, session, table))
    assert SessionTable.objects.filter(pk=table.pk).exists()


def test_remove_refused_with_pending_update(club, session, game_master, login):
    table = _named_table(session, game_master)
    TableUpdate.objects.create(table=table, status=TableUpdate.Status.PENDING)
    login(game_master).post(_remove_url(club, session, table))
    assert SessionTable.objects.filter(pk=table.pk).exists()


def test_default_table_cannot_be_removed(club, session, club_admin, login):
    table = tables.default_table(session)
    response = login(club_admin).post(_remove_url(club, session, table))
    assert response.status_code == 403
    assert SessionTable.objects.filter(pk=table.pk).exists()


def test_default_only_player_sees_nothing_new(club, session, player, login):
    html = _detail(login(player), club, session).content.decode()
    assert "section-tables" not in html
    assert not SessionTable.objects.filter(session=session).exists()


def test_default_only_gm_sees_only_add_form(club, session, game_master, login):
    html = _detail(login(game_master), club, session).content.decode()
    assert "section-tables" in html
    assert "Add my table" in html
    assert "Club table" not in html


def test_named_table_is_listed(club, session, game_master, player, character, login):
    table = _named_table(session, game_master, "Crypt")
    _seat(session, character, table)
    html = _detail(login(player), club, session).content.decode()
    assert "Crypt" in html
    assert game_master.display_name in html
    assert character.name in html
    assert "Draft" not in html
    assert f"?table={table.pk}" not in html
    assert "Add my table" not in html


def test_player_hides_empty_default_when_gm_table_exists(club, session, game_master, player, login):
    _named_table(session, game_master, "Crypt")
    html = _detail(login(player), club, session).content.decode()
    assert "Club table" not in html
    assert "Crypt" in html


def test_player_sees_default_with_seat(club, session, game_master, player, character, login):
    _named_table(session, game_master, "Crypt")
    _seat(session, character, tables.default_table(session))
    html = _detail(login(player), club, session).content.decode()
    assert "Club table" in html
    assert "Crypt" in html


def test_player_sees_default_with_untabled_seat(
    club, session, game_master, player, character, login
):
    _named_table(session, game_master, "Crypt")
    _seat(session, character, None)
    html = _detail(login(player), club, session).content.decode()
    assert "Club table" in html


@pytest.mark.story("U1452")
def test_gm_and_club_admin_hide_empty_default(
    club, session, game_master, club_admin, other_gm, login
):
    _named_table(session, other_gm, "Crypt")
    for user in (game_master, club_admin):
        html = _detail(login(user), club, session).content.decode()
        assert "Club table" not in html
        assert "Crypt" in html


@pytest.mark.story("U1452")
def test_own_table_first_and_club_table_last(
    club, session, game_master, other_gm, character, login
):
    _named_table(session, other_gm, "Crypt")
    _named_table(session, game_master, "Mine")
    _seat(session, character, tables.default_table(session))
    html = _detail(login(game_master), club, session).content.decode()
    assert html.index("Mine") < html.index("Crypt") < html.index("Club table")


@pytest.mark.story("U1452")
def test_club_table_with_seat_reads_any_gm_can_run_it(club, session, game_master, character, login):
    _named_table(session, game_master, "Crypt")
    _seat(session, character, tables.default_table(session))
    html = _detail(login(game_master), club, session).content.decode()
    assert "Any GM can run it" in html
    assert "GM: Any GM" not in html


@pytest.mark.story("U1452")
def test_gm_keeps_remove_on_own_empty_table(club, session, game_master, login):
    table = _named_table(session, game_master, "Crypt")
    html = _detail(login(game_master), club, session).content.decode()
    assert _remove_url(club, session, table) in html


def test_is_idle_default_true_when_empty_and_other_tables(club, session, game_master):
    default = tables.default_table(session)
    other = _named_table(session, game_master, "Crypt")
    assert tables.is_idle_default(default, [default, other])


def test_is_idle_default_false_when_default_is_only_table(club, session):
    default = tables.default_table(session)
    assert not tables.is_idle_default(default, [default])


def test_runner_sees_links_and_remove(club, session, game_master, other_gm, login):
    table = _named_table(session, game_master)
    html = _detail(login(game_master), club, session).content.decode()
    assert f"?table={table.pk}" in html
    assert "Take attendance" in html
    assert _remove_url(club, session, table) in html
    other_html = _detail(login(other_gm), club, session).content.decode()
    assert f"?table={table.pk}" not in other_html
    assert _remove_url(club, session, table) not in other_html


def test_wrapped_needs_every_seated_table_done(club, session, game_master, other_gm, player):
    from player_characters.models import Character

    owner = Membership.objects.get(user=player, club=club)
    one = Character.objects.create(club=club, owner=owner, name="One")
    two = Character.objects.create(club=club, owner=owner, name="Two")
    mine = _named_table(session, game_master)
    theirs = _named_table(session, other_gm)
    _seat(session, one, mine)
    _seat(session, two, theirs)
    SessionWrapup.objects.create(session=session, created_by=game_master, table=mine)
    assert wrapup_status(club, session)["wrapped"] is False
    SessionWrapup.objects.create(session=session, created_by=other_gm, table=theirs)
    assert wrapup_status(club, session)["wrapped"] is True


def test_untabled_wrapup_counts_for_default_table(club, session, game_master, character):
    _seat(session, character, None)
    assert wrapup_status(club, session)["wrapped"] is False
    SessionWrapup.objects.create(session=session, created_by=game_master)
    assert wrapup_status(club, session)["wrapped"] is True


def test_header_button_opens_overview(club, session, game_master, other_gm):
    mine = _named_table(session, game_master)
    now = timezone.now()
    button = wrapup_button(club, session, now, user=game_master)
    assert button["url"] == reverse("play_sessions:wrapup_tables", args=[club.slug, session.pk])
    assert button["wrapped"] is False
    SessionWrapup.objects.create(session=session, created_by=game_master, table=mine)
    assert wrapup_button(club, session, now, user=game_master)["wrapped"] is True
    plain = wrapup_button(club, session, now, user=other_gm)
    assert "?table=" not in plain["url"]


def test_session_page_header_button_uses_overview(club, session, game_master, login):
    _named_table(session, game_master)
    html = _detail(login(game_master), club, session).content.decode()
    assert "wrap-up/tables/" in html


def _guest_table_update(club, session, game_master, guest_user):
    table = SessionTable.objects.create(
        session=session, gm=guest_user, gm_is_guest=True, name="Cellar"
    )
    update = TableUpdate.objects.create(
        table=table,
        source=TableUpdate.Source.GUEST,
        proposed_by=guest_user,
        status=TableUpdate.Status.PENDING,
    )
    review = reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk])
    return table, review


def test_waiting_table_links_gm_to_review(club, session, game_master, other_gm, login):
    _, review = _guest_table_update(club, session, game_master, other_gm)
    html = _detail(login(game_master), club, session).content.decode()
    assert "Ready to review" in html
    assert "Review update" in html
    assert review in html


def test_waiting_table_sender_sees_another_gm(club, session, game_master, other_gm, login):
    _, review = _guest_table_update(club, session, game_master, other_gm)
    html = _detail(login(other_gm), club, session).content.decode()
    assert "Waiting for GM or a club admin" in html
    assert review not in html


def test_waiting_table_bystander_sees_reviewers(
    club, session, game_master, other_gm, player, login
):
    _guest_table_update(club, session, game_master, other_gm)
    html = _detail(login(player), club, session).content.decode()
    assert "Waiting for GM or a club admin" in html


def test_player_sees_no_draft_badge_for_one_or_two_tables(
    club, session, game_master, other_gm, player, character, login
):
    _seat(session, character, _named_table(session, game_master, "Crypt"))
    html = _detail(login(player), club, session).content.decode()
    assert "Crypt" in html and "Draft" not in html
    _named_table(session, other_gm, "Cellar")
    html = _detail(login(player), club, session).content.decode()
    assert "Cellar" in html and "Draft" not in html


def test_gm_still_sees_the_draft_badge(club, session, game_master, other_gm, character, login):
    _seat(session, character, _named_table(session, game_master, "Crypt"))
    html = _detail(login(game_master), club, session).content.decode()
    one = html.count("Draft")
    assert one >= 1
    _named_table(session, other_gm, "Cellar")
    html = _detail(login(game_master), club, session).content.decode()
    assert html.count("Draft") == one + 1
