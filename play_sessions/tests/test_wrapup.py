"""Tests for wrap-up feature (P21)."""

from datetime import UTC, timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from ledger.models import LedgerEntry
from play_sessions import core
from play_sessions.hooks_wrapup import wrapup_session, wrapup_status
from play_sessions.models import PlaySession, SessionAttendance
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("P21")]


def _make_club_and_users():
    club = Club.objects.create(name="Wrap Club", slug="wrap-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    admin_user = User.objects.create_user(email="admin@test.com", password="pass12345678")
    admin = Membership.objects.create(user=admin_user, club=club, is_club_admin=True)
    player_user = User.objects.create_user(email="player@test.com", password="pass12345678")
    player = Membership.objects.create(user=player_user, club=club)
    other_user = User.objects.create_user(email="other@test.com", password="pass12345678")
    other = Membership.objects.create(user=other_user, club=club)
    return club, gm, admin, player, other


# Use a fixed "now" for all tests: 2024-06-02 (day after session ended)
FIXED_NOW = timezone.datetime(2024, 6, 2, 12, 0, tzinfo=UTC)


def _session_detail_url(club_slug, pk):
    return reverse("play_sessions:session_detail", kwargs={"club_slug": club_slug, "pk": pk})


def _club_home_url(club_slug):
    return reverse("club_home", kwargs={"club_slug": club_slug})


@pytest.fixture
def wrapup_club_and_session():
    club, gm, admin, player, other = _make_club_and_users()
    # Session ended within 14 days (ended 2024-06-01, now is 2024-06-02)
    session = PlaySession.objects.create(
        club=club,
        title="Ended Session",
        starts_at=timezone.datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    Character.objects.create(name="Hero", club=club, owner=player)
    Character.objects.create(name="Sidekick", club=club, owner=other)
    return club, gm, admin, player, other, session


def test_wrapup_session_with_ends_at(wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    result = wrapup_session(club, FIXED_NOW)
    assert result == session


def test_wrapup_session_without_ends_at(wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    session.ends_at = None
    session.save()
    result = wrapup_session(club, FIXED_NOW)
    assert result == session


def test_wrapup_session_14_day_edge():
    club = Club.objects.create(name="Edge Club", slug="edge-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    # Session ended on 2024-06-01 22:00
    session = PlaySession.objects.create(
        club=club,
        title="Edge Session",
        starts_at=timezone.datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    # 14 days later at 12:00 is still within 14 days (22:00 is the cutoff)
    now_within = timezone.datetime(2024, 6, 15, 12, 0, tzinfo=UTC)
    result = wrapup_session(club, now_within)
    assert result == session

    # 14 days later at 23:00 is past the cutoff
    now_past = timezone.datetime(2024, 6, 15, 23, 0, tzinfo=UTC)
    result = wrapup_session(club, now_past)
    assert result is None


def test_wrapup_session_future_session_excluded():
    club = Club.objects.create(name="Future Club", slug="future-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    PlaySession.objects.create(
        club=club,
        title="Future Session",
        starts_at=timezone.datetime(2030, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2030, 6, 1, 22, 0, tzinfo=UTC),
    )
    now = timezone.datetime(2024, 6, 1, 12, 0, tzinfo=UTC)
    result = wrapup_session(club, now)
    assert result is None


def test_wrapup_session_cancelled_excluded():
    club = Club.objects.create(name="Cancelled Club", slug="cancelled-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    PlaySession.objects.create(
        club=club,
        title="Cancelled Session",
        starts_at=timezone.datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
        cancelled=True,
    )
    now = timezone.datetime(2024, 6, 2, 12, 0, tzinfo=UTC)
    result = wrapup_session(club, now)
    assert result is None


def test_wrapup_session_older_when_newer_exists():
    club = Club.objects.create(name="Multi Club", slug="multi-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    # Older session
    PlaySession.objects.create(
        club=club,
        title="Old Session",
        starts_at=timezone.datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    # Newer session (ended later)
    new = PlaySession.objects.create(
        club=club,
        title="New Session",
        starts_at=timezone.datetime(2024, 6, 5, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 5, 22, 0, tzinfo=UTC),
    )
    now = timezone.datetime(2024, 6, 6, 12, 0, tzinfo=UTC)
    result = wrapup_session(club, now)
    assert result == new


# Session page visibility tests


def test_wrapup_visible_to_gm(client, wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    assert response.status_code == 200
    assert b"Wrap up" in response.content


def test_wrapup_visible_to_club_admin(client, wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    client.force_login(admin.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    assert response.status_code == 200
    assert b"Wrap up" in response.content


def test_wrapup_not_visible_to_player(client, wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    client.force_login(player.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    assert response.status_code == 200
    assert b"section-wrapup" not in response.content


def test_wrapup_not_visible_on_future_session(client):
    club = Club.objects.create(name="Future Club", slug="future-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    session = PlaySession.objects.create(
        club=club,
        title="Future Session",
        starts_at=timezone.datetime(2030, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2030, 6, 1, 22, 0, tzinfo=UTC),
    )
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    assert b"section-wrapup" not in response.content


def test_wrapup_not_visible_on_cancelled_session(client):
    club = Club.objects.create(name="Cancelled Club", slug="cancelled-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    session = PlaySession.objects.create(
        club=club,
        title="Cancelled Session",
        starts_at=timezone.datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
        cancelled=True,
    )
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    assert b"section-wrapup" not in response.content


def test_wrapup_not_visible_over_14_days(client):
    club = Club.objects.create(name="Old Club", slug="old-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    session = PlaySession.objects.create(
        club=club,
        title="Old Session",
        starts_at=timezone.datetime(2024, 5, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 5, 1, 22, 0, tzinfo=UTC),
    )
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    assert b"section-wrapup" not in response.content


def test_wrapup_not_visible_on_older_session_when_newer_exists(client):
    club = Club.objects.create(name="Multi Club", slug="multi-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    # Older session
    old = PlaySession.objects.create(
        club=club,
        title="Old Session",
        starts_at=timezone.datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    # Newer session (ended later)
    new = PlaySession.objects.create(
        club=club,
        title="New Session",
        starts_at=timezone.datetime(2024, 6, 5, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 5, 22, 0, tzinfo=UTC),
    )
    client.force_login(gm.user)
    now = timezone.datetime(2024, 6, 6, 12, 0, tzinfo=UTC)
    with patch("django.utils.timezone.now", return_value=now):
        # On the older session page, wrapup should not show
        url = _session_detail_url(club.slug, old.pk)
        response = client.get(url)
        assert b"section-wrapup" not in response.content
        # On the newer session page, wrapup should show
        url = _session_detail_url(club.slug, new.pk)
        response = client.get(url)
        assert b"Wrap up" in response.content


# Status tests


def test_wrapup_attendance_recap_not_done(client, wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    content = response.content.decode()
    assert "Not done" in content
    assert "Take attendance" in content
    assert "Write recap" in content


def test_wrapup_attendance_done(client, wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    char = Character.objects.get(name="Hero")
    SessionAttendance.objects.create(
        session=session, character=char, played=True, confirmed_by=gm.user
    )
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    content = response.content.decode()
    assert "Done" in content
    assert "Review attendance" in content


def test_wrapup_recap_done(client, wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    session.recap = "Great session!"
    session.save()
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    content = response.content.decode()
    assert "Done" in content
    assert "Edit recap" in content


# Links tests


def test_wrapup_links_present(client, wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    content = response.content.decode()
    # Award loot link with session param
    assert f"?session={session.pk}" in content
    # Downtime points link
    assert "downtime:points_award" in content or "Downtime points" in content


# Session desk tests


def test_session_desk_award_loot_has_session_param(client, wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _club_home_url(club.slug)
        response = client.get(url)
    content = response.content.decode()
    assert f"?session={session.pk}" in content


def test_session_desk_award_loot_plain_when_no_wrapup_session(client):
    club = Club.objects.create(name="No Wrap Club", slug="no-wrap-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _club_home_url(club.slug)
        response = client.get(url)
    content = response.content.decode()
    # Should not have session param
    assert "?session=" not in content
    assert "Award Loot to Party" in content


def test_session_desk_award_loot_plain_when_session_over_14_days(client):
    club = Club.objects.create(name="Old Club", slug="old-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    PlaySession.objects.create(
        club=club,
        title="Old Session",
        starts_at=timezone.datetime(2024, 5, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 5, 1, 22, 0, tzinfo=UTC),
    )
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _club_home_url(club.slug)
        response = client.get(url)
    content = response.content.decode()
    # Should not have session param
    assert "?session=" not in content


# wrapup_status unit tests (P26)


@pytest.mark.story("P26")
def test_wrapup_status_returns_rows_with_links(wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    status = wrapup_status(club, session)
    assert status["done_count"] == 0
    # Newsletter and downtime are on: attendance, recap, loot, newsletter, points
    assert status["total"] == 5
    assert status["all_done"] is False
    rows = status["rows"]
    assert [row["key"] for row in rows] == ["attendance", "recap", "loot", "newsletter", "points"]
    assert rows[0]["done"] is False
    assert rows[0]["label"] == "Attendance confirmed"
    assert rows[0]["link_done"] == "Review attendance"
    assert rows[0]["link_todo"] == "Take attendance"
    assert rows[0]["url"] == reverse(
        "play_sessions:attendance", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    assert rows[1]["done"] is False
    assert rows[1]["label"] == "Recap written"
    assert rows[1]["link_done"] == "Edit recap"
    assert rows[1]["link_todo"] == "Write recap"
    assert rows[1]["url"] == reverse(
        "play_sessions:recap_edit", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    assert rows[2]["done"] is False
    assert rows[2]["label"] == "Award loot"
    assert rows[2]["link_done"] == "Award loot"
    assert rows[2]["link_todo"] == "Award loot"
    # Newsletter row
    assert rows[3]["done"] is False
    assert rows[3]["label"] == "Newsletter published"
    assert rows[3]["link_done"] == "Edit post-session issue"
    assert rows[3]["link_todo"] == "Publish post-session issue"
    assert rows[3]["url"] == reverse(
        "newsletter:post_edit", kwargs={"club_slug": club.slug, "session_pk": session.pk}
    )
    # Points row (index 4)
    assert rows[4]["done"] is False  # no points given yet
    assert rows[4]["label"] == "Downtime points"
    assert rows[4]["link_todo"] == "Award downtime points"
    assert (
        status["bulk_award_url"]
        == reverse("characters:bulk_award", args=[club.slug]) + f"?session={session.pk}"
    )
    assert status["downtime_url"] == reverse("downtime:points_award", args=[club.slug])


@pytest.mark.story("P26")
def test_wrapup_status_done_counts(wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    char = Character.objects.get(name="Hero")
    SessionAttendance.objects.create(
        session=session, character=char, played=True, confirmed_by=gm.user
    )
    session.recap = "Great session!"
    session.save()
    session_day = core.to_club_local(club, session.starts_at).date()
    LedgerEntry.objects.create(
        club=club, character=char, date=session_day, kind=LedgerEntry.Kind.AWARD, created_by=gm.user
    )
    status = wrapup_status(club, session)
    # done_count is 3 (attendance, recap, loot) - newsletter is not done
    assert status["done_count"] == 3
    # total is 5 (attendance, recap, loot, newsletter, points)
    assert status["total"] == 5
    # all_done is False because newsletter is not done
    assert status["all_done"] is False
    assert all(row["done"] for row in status["rows"][:3])
    # Newsletter row (index 3) is not done
    assert status["rows"][3]["done"] is False
    # Points row (index 4) is not done
    assert status["rows"][4]["done"] is False


@pytest.mark.story("P26")
def test_wrapup_status_downtime_url_prefilled_with_played_characters(wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    hero = Character.objects.get(name="Hero")
    sidekick = Character.objects.get(name="Sidekick")
    SessionAttendance.objects.create(
        session=session, character=hero, played=True, confirmed_by=gm.user
    )
    SessionAttendance.objects.create(
        session=session, character=sidekick, played=False, confirmed_by=gm.user
    )
    status = wrapup_status(club, session)
    assert f"?characters={hero.pk}" in status["downtime_url"]
    # Points row is now at index 4 (newsletter at index 3)
    assert f"?characters={hero.pk}" in status["rows"][4]["url"]
    assert str(sidekick.pk) not in status["downtime_url"]


@pytest.mark.story("P26")
def test_wrapup_status_loot_done_needs_award_on_session_day(wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    char = Character.objects.get(name="Hero")
    SessionAttendance.objects.create(
        session=session, character=char, played=True, confirmed_by=gm.user
    )
    status = wrapup_status(club, session)
    assert status["rows"][2]["done"] is False
    # Award on a different day does not count.
    other_day = core.to_club_local(club, session.starts_at).date() + timedelta(days=1)
    LedgerEntry.objects.create(
        club=club, character=char, date=other_day, kind=LedgerEntry.Kind.AWARD, created_by=gm.user
    )
    status = wrapup_status(club, session)
    assert status["rows"][2]["done"] is False
    # Award on the session day counts.
    session_day = core.to_club_local(club, session.starts_at).date()
    LedgerEntry.objects.create(
        club=club, character=char, date=session_day, kind=LedgerEntry.Kind.AWARD, created_by=gm.user
    )
    status = wrapup_status(club, session)
    assert status["rows"][2]["done"] is True


@pytest.mark.story("P26")
def test_session_page_and_desk_share_wrapup_status(client, wrapup_club_and_session):
    """Both callers go through wrapup_status: the mock sees two calls."""
    club, gm, admin, player, other, session = wrapup_club_and_session
    char = Character.objects.get(name="Hero")
    SessionAttendance.objects.create(
        session=session, character=char, played=True, confirmed_by=gm.user
    )
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        with patch("play_sessions.hooks_wrapup.wrapup_status", wraps=wrapup_status) as mocked:
            session_resp = client.get(_session_detail_url(club.slug, session.pk))
            desk_resp = client.get(_club_home_url(club.slug))
    assert session_resp.status_code == 200
    assert desk_resp.status_code == 200
    assert mocked.call_count == 2
    # Both pages show the same done state.
    assert b"Review attendance" in session_resp.content
    assert b"Review attendance" in desk_resp.content


@pytest.mark.story("U577")
def test_active_wrapup_marks_rows_done_and_undone_does_not(wrapup_club_and_session):
    from django.utils import timezone

    from play_sessions.hooks_wrapup import wrapup_status
    from play_sessions.models import SessionWrapup

    club, gm, admin, player, other, session = wrapup_club_and_session
    before = wrapup_status(club, session)
    assert not before["rows"][0]["done"]
    wrap = SessionWrapup.objects.create(session=session, created_by=gm.user)
    keys = {"attendance", "recap", "loot", "points"}
    after = wrapup_status(club, session)
    assert {r["key"] for r in after["rows"] if r["done"] is True} >= keys
    assert after["wrapup_url"]
    wrap.undone_at = timezone.now()
    wrap.save()
    again = wrapup_status(club, session)
    assert not again["rows"][0]["done"]
    assert [r["done"] for r in again["rows"] if r["key"] == "points"] == [False]


@pytest.mark.story("U647")
def test_header_button_for_managers_not_players(client, wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        for member, expected in ((gm, True), (admin, True), (player, False)):
            client.force_login(member.user)
            html = client.get(_session_detail_url(club.slug, session.pk)).content.decode()
            assert ("Wrap up this session" in html) is expected


@pytest.mark.story("U647")
def test_header_button_hidden_for_future_and_cancelled(client, wrapup_club_and_session):
    club, gm, admin, player, other, session = wrapup_club_and_session
    client.force_login(gm.user)
    future = PlaySession.objects.create(
        club=club, title="Future", starts_at=FIXED_NOW + timezone.timedelta(days=3)
    )
    session.cancelled = True
    session.save()
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        for s in (future, session):
            html = client.get(_session_detail_url(club.slug, s.pk)).content.decode()
            assert "Wrap up this session" not in html


@pytest.mark.story("U647")
def test_header_button_label_after_wrapup_and_section_has_no_button(
    client, wrapup_club_and_session
):
    from play_sessions.models import SessionWrapup

    club, gm, admin, player, other, session = wrapup_club_and_session
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        html = client.get(_session_detail_url(club.slug, session.pk)).content.decode()
        assert html.count("Wrap up this session") == 1
        SessionWrapup.objects.create(session=session, created_by=gm.user)
        html = client.get(_session_detail_url(club.slug, session.pk)).content.decode()
    assert "See wrap-up" in html
    assert "Wrap up this session" not in html
