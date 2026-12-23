"""A GM or club admin names a guest GM for one table, and the guest runs only that table."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from play_sessions import tables
from play_sessions.models import PlaySession, SessionTable, SessionWrapup
from play_sessions.tables_forms import guest_candidates

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1003")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=3)
    )


def _add(club, session):
    return reverse("play_sessions:table_add", args=[club.slug, session.pk])


def _guest_url(club, session, table):
    return reverse("play_sessions:table_guest", args=[club.slug, session.pk, table.pk])


def _remove(club, session, table):
    return reverse("play_sessions:table_remove", args=[club.slug, session.pk, table.pk])


def _page(name, club, session, table):
    url = reverse(f"play_sessions:{name}", args=[club.slug, session.pk])
    return f"{url}?table={table.pk}"


def _guest_table(session, player, name="Guest table"):
    return SessionTable.objects.create(session=session, gm=player, gm_is_guest=True, name=name)


def _done(session, user, table):
    SessionWrapup.objects.create(session=session, created_by=user, table=table)


def test_gm_names_a_guest(club, session, game_master, player, login):
    response = login(game_master).post(_add(club, session), {"runner": str(player.pk), "name": "T"})
    assert response.status_code == 302
    table = SessionTable.objects.get(session=session, gm=player)
    assert table.gm_is_guest is True
    assert table.created_by == game_master


def test_club_admin_names_a_guest(club, session, club_admin, player, login):
    login(club_admin).post(_add(club, session), {"runner": str(player.pk)})
    assert SessionTable.objects.get(session=session, gm=player).gm_is_guest is True


def test_gm_can_name_a_guest_after_running_their_own_table(
    club, session, game_master, player, login
):
    client = login(game_master)
    client.post(_add(club, session), {"runner": "me"})
    client.post(_add(club, session), {"runner": str(player.pk)})
    assert SessionTable.objects.filter(session=session, gm=game_master, gm_is_guest=False).exists()
    assert SessionTable.objects.filter(session=session, gm=player, gm_is_guest=True).exists()


def test_player_cannot_name_a_guest(club, session, player, other_player, login):
    response = login(player).post(_add(club, session), {"runner": str(other_player.pk)})
    assert response.status_code == 403
    assert not SessionTable.objects.filter(session=session, gm=other_player).exists()


def test_bad_runners_are_refused(club, session, game_master, club_admin, player, login):
    outsider = User.objects.create_user("out@example.com", password="pw", display_name="Out")
    left = User.objects.create_user("left@example.com", password="pw", display_name="Left")
    Membership.objects.create(user=left, club=club, deactivated_at=timezone.now())
    SessionTable.objects.create(session=session, gm=player, gm_is_guest=True)
    client = login(game_master)
    for who in (outsider, left, game_master, club_admin, player):
        client.post(_add(club, session), {"runner": str(who.pk)})
    assert not SessionTable.objects.filter(session=session, gm__in=[outsider, left]).exists()
    assert SessionTable.objects.filter(session=session, gm__isnull=False).count() == 1


def test_candidates_leave_out_gms_admins_and_players_with_a_table(
    club, session, game_master, club_admin, player, other_player
):
    assert list(guest_candidates(session)) == sorted(
        [player, other_player], key=lambda u: (u.display_name, u.pk)
    )
    _guest_table(session, player)
    assert list(guest_candidates(session)) == [other_player]


def test_add_form_shows_who_runs_it(club, session, game_master, player, login):
    html = (
        login(game_master)
        .get(reverse("play_sessions:session_detail", args=[club.slug, session.pk]))
        .content.decode()
    )
    assert "Who runs it?" in html
    assert f'value="{player.pk}"' in html


def test_change_guest(club, session, game_master, player, other_player, login):
    table = _guest_table(session, player)
    login(game_master).post(_guest_url(club, session, table), {"guest": str(other_player.pk)})
    table.refresh_from_db()
    assert (table.gm, table.gm_is_guest) == (other_player, True)


def test_save_guest_with_the_same_guest_keeps_them(club, session, game_master, player, login):
    table = _guest_table(session, player)
    response = login(game_master).post(
        _guest_url(club, session, table), {"guest": str(player.pk)}, follow=True
    )
    assert "Pick a player" not in response.content.decode()
    table.refresh_from_db()
    assert (table.gm, table.gm_is_guest) == (player, True)


def test_remove_guest_hands_the_table_over(club, session, game_master, player, login):
    table = _guest_table(session, player)
    login(game_master).post(_guest_url(club, session, table), {"guest": ""})
    table.refresh_from_db()
    assert (table.gm, table.gm_is_guest) == (game_master, False)


def test_player_cannot_change_guest(club, session, player, other_player, login):
    table = _guest_table(session, player)
    response = login(player).post(_guest_url(club, session, table), {"guest": ""})
    assert response.status_code == 403
    response = login(other_player).post(_guest_url(club, session, table), {"guest": ""})
    assert response.status_code == 403
    table.refresh_from_db()
    assert table.gm == player


def test_change_refused_when_done(club, session, game_master, player, other_player, login):
    table = _guest_table(session, player)
    _done(session, game_master, table)
    login(game_master).post(_guest_url(club, session, table), {"guest": str(other_player.pk)})
    table.refresh_from_db()
    assert table.gm == player


def test_guest_cannot_remove_the_table(club, session, player, login):
    table = _guest_table(session, player)
    assert login(player).post(_remove(club, session, table)).status_code == 403
    assert SessionTable.objects.filter(pk=table.pk).exists()


def test_gm_removes_an_empty_guest_table(club, session, game_master, player, login):
    table = _guest_table(session, player)
    login(game_master).post(_remove(club, session, table))
    assert not SessionTable.objects.filter(pk=table.pk).exists()


def test_guest_sees_links_for_own_table_only(club, session, game_master, player, login):
    own = _guest_table(session, player)
    other = SessionTable.objects.create(session=session, gm=game_master, name="Other")
    html = (
        login(player)
        .get(reverse("play_sessions:session_detail", args=[club.slug, session.pk]))
        .content.decode()
    )
    assert "Your table" in html
    assert tables.table_link("attendance", own).replace("&", "&amp;") in html
    assert tables.table_link("wrapup", own) in html
    assert tables.table_link("recap", own) in html
    assert tables.table_link("attendance", other) not in html
    assert "Save guest" not in html


@pytest.mark.parametrize("name", ["attendance", "wrapup", "recap_edit"])
def test_guest_reaches_own_table_and_not_another(name, club, session, game_master, player, login):
    own = _guest_table(session, player)
    other = SessionTable.objects.create(session=session, gm=game_master, name="Other")
    client = login(player)
    assert client.get(_page(name, club, session, own)).status_code == 200
    assert client.get(_page(name, club, session, other)).status_code == 403


def test_guest_loses_the_table_when_it_is_done(club, session, game_master, player, login):
    table = _guest_table(session, player)
    _done(session, game_master, table)
    client = login(player)
    assert client.get(_page("attendance", club, session, table)).status_code == 403
    assert client.get(_page("recap_edit", club, session, table)).status_code == 403
    assert client.post(_page("wrapup", club, session, table)).status_code == 403
    response = client.get(_page("wrapup", club, session, table))
    assert response.status_code == 200
    assert response.context["mode"] == "read_only"
    assert 'type="submit"' not in response.content.decode().split("<main", 1)[-1]
