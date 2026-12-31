"""Tests for the Session day card on club home and the player dashboard (story U999)."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.features import set_feature
from accounts.models import Membership, User
from accounts.session_desk import build_session_day, session_day_session
from play_sessions.models import PlaySession, SessionAttendance, SessionTable, SessionWrapup
from play_sessions.tables import default_table

pytestmark = [pytest.mark.django_db, pytest.mark.story("U999")]

# Midday in the club's zone (UTC), so a session three hours back is still today.
# Pinning the clock keeps this test stable across midnight UTC, when "now - 3h"
# would fall on yesterday's date and the session card would fall off the day card.
MIDDAY = datetime(2027, 1, 15, 15, 0, tzinfo=UTC)


def _session(club, hours_from_now, title="Game night"):
    start = timezone.now() + timedelta(hours=hours_from_now)
    return PlaySession.objects.create(
        club=club, title=title, starts_at=start, ends_at=start + timedelta(hours=3)
    )


def _wrap(table, user):
    return SessionWrapup.objects.create(session=table.session, table=table, created_by=user)


def _home(login, user, club):
    return login(user).get(reverse("club_home", args=[club.slug])).content.decode()


def test_today_wins_over_older_open_session(club):
    _session(club, -24 * 5, "Old")
    today = _session(club, 0, "Today")
    assert session_day_session(club, timezone.now()) == today


def test_club_zone_decides_today(club):
    club.timezone = "Pacific/Auckland"
    club.save()
    now = timezone.now()
    local = now.astimezone(timezone.zoneinfo.ZoneInfo("Pacific/Auckland"))
    start = local.replace(hour=23, minute=0, second=0, microsecond=0)
    session = PlaySession.objects.create(club=club, title="Late", starts_at=start)
    assert session_day_session(club, now) == session


def test_fallback_skips_done_and_old(club, game_master):
    old = _session(club, -24 * 15, "Fifteen days")
    done = _session(club, -24 * 2, "Done one")
    open_ = _session(club, -24 * 4, "Open one")
    _wrap(default_table(done), game_master)
    assert session_day_session(club, timezone.now()) == open_
    _wrap(default_table(open_), game_master)
    assert session_day_session(club, timezone.now()) is None
    assert old.pk


@patch("django.utils.timezone.now", return_value=MIDDAY)
def test_steps_order_marks_and_links(_now, club, game_master, character):
    session = _session(club, -3)
    table = SessionTable.objects.create(session=session, gm=game_master)
    day = build_session_day(game_master, club, timezone.now())
    steps = day["mine"]["steps"]
    assert [s["label"] for s in steps] == ["Take attendance", "Wrap up", "Recap"]
    assert not any(s["done"] for s in steps)
    assert all(f"?table={table.pk}" in s["url"] for s in steps)
    SessionAttendance.objects.create(session=session, character=character, played=True, table=table)
    table.recap = "We won."
    table.save()
    _wrap(table, game_master)
    steps = build_session_day(game_master, club, timezone.now())["mine"]["steps"]
    assert all(s["done"] for s in steps)


def test_other_tables_and_add_my_table(club, game_master, club_admin):
    session = _session(club, 0)
    SessionTable.objects.create(session=session, gm=club_admin)
    day = build_session_day(game_master, club, timezone.now())
    assert day["mine"] is None
    assert day["add_table_url"] == day["session_url"]
    names = [o["gm_name"] for o in day["others"]]
    assert names == ["Admin"]
    assert {o["state_label"] for o in day["others"]} == {"Draft"}


def test_club_home_shows_card_above_after(club, game_master, club_admin, login):
    session = _session(club, 0)
    SessionTable.objects.create(session=session, gm=game_master)
    for user in (game_master, club_admin):
        html = _home(login, user, club)
        assert "Session day" in html
        assert html.index("Session day") < html.index("After the session")


def test_hidden_when_sessions_off_or_no_session(club, game_master, login):
    assert "Session day" not in _home(login, game_master, club)
    _session(club, 0)
    assert "Session day" in _home(login, game_master, club)
    set_feature(club, "sessions", False)
    club.refresh_from_db()
    assert "Session day" not in _home(login, game_master, club)


def test_dashboard_guest_gm_sees_card_player_does_not(club, player, character, other_player, login):
    session = _session(club, 0)
    table = SessionTable.objects.create(session=session, gm=player, gm_is_guest=True)
    url = reverse("accounts:player_dashboard", args=[club.slug])
    assert "Session day" in login(player).get(url).content.decode()
    assert "Session day" not in login(other_player).get(url).content.decode()
    _wrap(table, player)
    assert "Session day" not in login(player).get(url).content.decode()


@pytest.mark.story("U1450")
def test_card_links_to_seating_for_gm_not_guest(club, game_master):
    session = _session(club, 0)
    SessionTable.objects.create(session=session, gm=game_master, name="Alpha")
    day = build_session_day(game_master, club, timezone.now())
    assert day["seating_url"] == reverse("play_sessions:seating", args=[club.slug, session.pk])
    guest = User.objects.create_user("guest@example.com", password="pw", display_name="Guest")
    Membership.objects.create(user=guest, club=club)
    assert build_session_day(guest, club, timezone.now())["seating_url"] is None


@pytest.mark.story("U1452")
def test_idle_club_table_not_in_others(club, game_master, club_admin):
    session = _session(club, 0)
    SessionTable.objects.create(session=session, gm=club_admin)
    day = build_session_day(game_master, club, timezone.now())
    assert [o["gm_name"] for o in day["others"]] == ["Admin"]


@pytest.mark.story("U1452")
def test_lone_club_table_reads_any_gm_can_run_it(club, game_master):
    session = _session(club, 0)
    default_table(session)
    day = build_session_day(game_master, club, timezone.now())
    assert [o["gm_name"] for o in day["others"]] == ["Any GM can run it"]


@pytest.mark.story("U1452")
def test_own_table_is_mine_and_club_table_last(club, game_master, club_admin, character):
    session = _session(club, 0)
    SessionTable.objects.create(session=session, gm=club_admin)
    mine = SessionTable.objects.create(session=session, gm=game_master)
    SessionAttendance.objects.create(
        session=session, character=character, played=True, table=default_table(session)
    )
    day = build_session_day(game_master, club, timezone.now())
    assert day["mine"]["table"] == mine
    assert [o["gm_name"] for o in day["others"]] == ["Admin", "Any GM can run it"]


@pytest.mark.story("U1452")
def test_fallback_skips_session_with_only_idle_club_table_left(club, game_master):
    session = _session(club, -24 * 2)
    real = SessionTable.objects.create(session=session, gm=game_master)
    default_table(session)
    assert session_day_session(club, timezone.now()) == session
    _wrap(real, game_master)
    assert session_day_session(club, timezone.now()) is None


@pytest.mark.story("U2357")
def test_waiting_table_links_to_its_review_for_a_gm(club, game_master, club_admin, player):
    from play_sessions.models import TableUpdate

    session = _session(club, 0)
    table = SessionTable.objects.create(
        session=session, gm=club_admin, gm_is_guest=True, name="East ford"
    )
    update = TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=club_admin, payload={}
    )
    review = reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk])
    day = build_session_day(game_master, club, timezone.now())
    assert day["others"][0]["review_url"] == review
    assert day["others"][0]["state_label"] == "Ready to review"
    assert build_session_day(club_admin, club, timezone.now())["mine"]["review_url"] is None
    assert build_session_day(player, club, timezone.now())["others"][0]["review_url"] is None


def _guest_table_with_returned_update(club, player, game_master, note="Add the loot"):
    from play_sessions.models import TableUpdate
    from play_sessions.table_updates import send_back_update

    table = SessionTable.objects.create(session=_session(club, -1), gm=player, gm_is_guest=True)
    update = TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=player, payload={}
    )
    send_back_update(update, game_master, note)
    return table


@patch("django.utils.timezone.now", return_value=MIDDAY)
def test_sent_back_update_shows_badge_and_note(_now, club, player, character, game_master, login):
    _guest_table_with_returned_update(club, player, game_master)
    url = reverse("accounts:player_dashboard", args=[club.slug])
    body = login(player).get(url).content.decode()
    assert "Sent back" in body
    assert "Game master note: Add the loot" in body
    assert "Not done" not in body.split("Wrap up")[1].split("</li>")[0]


@patch("django.utils.timezone.now", return_value=MIDDAY)
def test_sent_again_clears_sent_back(_now, club, player, character, game_master, login):
    from play_sessions.models import TableUpdate

    table = _guest_table_with_returned_update(club, player, game_master)
    TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=player, payload={}
    )
    url = reverse("accounts:player_dashboard", args=[club.slug])
    body = login(player).get(url).content.decode()
    card = body.split('aria-label="Session day"')[1].split("</section>")[0]
    assert "Wrap up" in card
    assert "Sent back" not in card
    assert "Game master note" not in card


@patch("django.utils.timezone.now", return_value=MIDDAY)
def test_approved_update_drops_sent_back(_now, club, player, character, game_master, login):
    table = _guest_table_with_returned_update(club, player, game_master)
    _wrap(table, game_master)
    url = reverse("accounts:player_dashboard", args=[club.slug])
    assert "Sent back" not in login(player).get(url).content.decode()
