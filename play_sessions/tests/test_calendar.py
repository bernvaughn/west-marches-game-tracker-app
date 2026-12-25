"""Tests for the session calendar, next-session block and calendar feed (P3)."""

import calendar as cal_module
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions import calendar as calendar_helpers
from play_sessions import core
from play_sessions.calendar import month_grid, next_session, parse_month
from play_sessions.feed import build_ics, get_or_create_token
from play_sessions.models import PlayerRSVP, PlaySession, SessionSettings
from player_characters.models import Character
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("P3")]


@pytest.fixture
def mid_month_now():
    """Freeze time to a mid-month instant (2027-06-10 12:00 UTC).

    This prevents month-boundary flakiness when tests create sessions at
    timezone.now() + timedelta(days=N) and assert on the current month.
    """
    fixed = datetime(2027, 6, 10, 12, 0, tzinfo=UTC)
    with patch("django.utils.timezone.now", return_value=fixed):
        yield


def _session(
    club,
    title,
    starts_at,
    ends_at=None,
    cancelled=False,
    location="",
    notes="",
    recap="",
    gm_notes="",
):
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=starts_at,
        ends_at=ends_at,
        cancelled=cancelled,
        location=location,
        notes=notes,
        recap=recap,
        gm_notes=gm_notes,
    )


def test_parse_month_bad_input_falls_back_to_today():
    today = datetime(2025, 6, 10).date()
    assert parse_month(None, today) == (2025, 6)
    assert parse_month("not-a-month", today) == (2025, 6)
    assert parse_month("9999-13", today) == (2025, 6)
    assert parse_month("2025-07", today) == (2025, 7)


def test_month_grid_groups_by_club_zone_day(club, game_master):
    """23:30 and 00:30 club time land on different club-local days."""
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)

    # 23:30 NY on June 15 = June 16 03:30 UTC -> club-local date June 15
    _session(
        club,
        "Late night",
        timezone.datetime(2025, 6, 16, 3, 30, tzinfo=UTC),
    )
    # 00:30 NY on June 16 = June 16 04:30 UTC -> club-local date June 16
    _session(
        club,
        "After midnight",
        timezone.datetime(2025, 6, 16, 4, 30, tzinfo=UTC),
    )

    grid = month_grid(club, 2025, 6, datetime(2025, 6, 10).date())
    by_date = {day["date"]: day["sessions"] for week in grid["weeks"] for day in week}
    june_15 = [s.title for s in by_date.get(datetime(2025, 6, 15).date(), [])]
    june_16 = [s.title for s in by_date.get(datetime(2025, 6, 16).date(), [])]
    assert "Late night" in june_15
    assert "After midnight" in june_16


def test_month_grid_excludes_other_club(club, game_master):
    other_club = Club.objects.create(name="Other Club", slug="other-club")
    club.timezone = "UTC"
    club.save()
    other_club.timezone = "UTC"
    other_club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "Club A", timezone.datetime(2025, 6, 15, 20, 0, tzinfo=UTC))
    _session(other_club, "Club B", timezone.datetime(2025, 6, 15, 20, 0, tzinfo=UTC))

    grid = month_grid(club, 2025, 6, datetime(2025, 6, 10).date())
    titles = [s.title for week in grid["weeks"] for day in week for s in day["sessions"]]
    assert "Club A" in titles
    assert "Club B" not in titles


def test_month_grid_dst_week(club, game_master):
    """Sessions group by club-local date across a DST transition (Nov 2024, US)."""
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)

    # Nov 3 2024 01:30 NY (DST fall-back, fold=0) = Nov 3 05:30 UTC
    _session(club, "Fall back", timezone.datetime(2024, 11, 3, 5, 30, tzinfo=UTC))
    # Nov 10 2024 14:00 NY (EST, UTC-5) = Nov 10 19:00 UTC
    _session(club, "Std time", timezone.datetime(2024, 11, 10, 19, 0, tzinfo=UTC))

    grid = month_grid(club, 2024, 11, datetime(2024, 11, 10).date())
    by_date = {day["date"]: day["sessions"] for week in grid["weeks"] for day in week}
    nov_3 = [s.title for s in by_date.get(datetime(2024, 11, 3).date(), [])]
    nov_10 = [s.title for s in by_date.get(datetime(2024, 11, 10).date(), [])]
    assert "Fall back" in nov_3
    assert "Std time" in nov_10


def test_next_session_skips_cancelled_and_past(club, game_master):
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    now = timezone.now()

    _session(club, "Cancelled", now + timedelta(days=1), cancelled=True)
    _session(club, "Past", now - timedelta(days=2))
    _session(club, "Upcoming", now + timedelta(days=3))

    result = next_session(club, now)
    assert result is not None
    assert result["title"] == "Upcoming"
    assert result["yes_count"] == 0

    PlaySession.objects.filter(club=club).delete()
    assert next_session(club, now) is None


def test_next_session_is_club_scoped(club, game_master):
    now = timezone.now()
    Membership.objects.get(user=game_master, club=club)
    other_club = Club.objects.create(name="Other Club", slug="other-club")
    other_club.timezone = "UTC"
    other_club.save()
    _session(club, "Club A", now + timedelta(days=1))
    _session(other_club, "Club B", now + timedelta(days=1))
    assert next_session(club, now)["title"] == "Club A"


@pytest.mark.usefixtures("mid_month_now")
def test_yes_count_counts_only_yes(club, game_master, player, other_player):
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    owner = Membership.objects.get(user=player, club=club)
    other_owner = Membership.objects.get(user=other_player, club=club)
    Character.objects.create(club=club, owner=owner, name="C1")
    Character.objects.create(club=club, owner=other_owner, name="C2")

    session = _session(club, "RSVP session", timezone.now() + timedelta(days=1))
    PlayerRSVP.objects.create(
        session=session, member=owner, answer=PlayerRSVP.Answer.YES, answered_by=player
    )
    PlayerRSVP.objects.create(
        session=session,
        member=other_owner,
        answer=PlayerRSVP.Answer.MAYBE,
        answered_by=other_player,
    )

    grid = month_grid(
        club, timezone.localdate().year, timezone.localdate().month, timezone.localdate()
    )
    for week in grid["weeks"]:
        for day in week:
            for s in day["sessions"]:
                if s.pk == session.pk:
                    assert s.yes_count == 1
                    return
    pytest.fail("Session not found in grid")


def test_ics_content(club, game_master):
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    session = _session(
        club,
        "Title, with ; semi \\ backslash\nand newline",
        timezone.datetime(2024, 6, 15, 22, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 16, 1, 0, tzinfo=UTC),
        location="The Tavern",
        notes="Bring dice,\nand snacks",
        recap="secret recap",
        gm_notes="secret gm notes",
    )
    ics = build_ics(club, timezone.datetime(2024, 6, 20, 12, 0, tzinfo=UTC))

    # CRLF line ends
    assert "\r\n" in ics
    assert ics.endswith("\r\n")

    # UTC DTSTART / DTEND
    assert "DTSTART:20240615T220000Z" in ics
    assert "DTEND:20240616T010000Z" in ics

    # Escaping of , ; \ and newline in title/notes
    assert r"Title\, with \; semi \\ backslash\nand newline" in ics
    assert "Bring dice\\,\\nand snacks" in ics

    # recap / gm_notes never in the feed
    assert "secret recap" not in ics
    assert "secret gm notes" not in ics

    # STATUS
    assert "STATUS:CONFIRMED" in ics

    # Calendar properties
    assert "BEGIN:VCALENDAR" in ics
    assert "VERSION:2.0" in ics
    assert "CALSCALE:GREGORIAN" in ics
    assert f"X-WR-CALNAME:{club.name}" in ics
    assert f"UID:play-session-{session.pk}@{club.slug}" in ics


def test_ics_cancelled_status(club, game_master):
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(
        club,
        "Cancelled session",
        timezone.datetime(2024, 6, 15, 22, 0, tzinfo=UTC),
        cancelled=True,
    )
    ics = build_ics(club, timezone.datetime(2024, 6, 20, 12, 0, tzinfo=UTC))
    assert "STATUS:CANCELLED" in ics


def test_ics_contains_no_game_master(club, game_master):
    """The calendar ICS feed does not contain game master references."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "Test Session", timezone.now() + timedelta(days=1))
    ics = build_ics(club, timezone.now() + timedelta(days=2))
    assert "Game master" not in ics
    assert "game master" not in ics


def test_ics_line_folding(club, game_master):
    """Every physical line folds at 75 octets."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "A" * 200, timezone.datetime(2024, 6, 15, 22, 0, tzinfo=UTC))
    ics = build_ics(club, timezone.datetime(2024, 6, 20, 12, 0, tzinfo=UTC))
    for raw in ics.split("\r\n"):
        if raw:
            assert len(raw.encode("utf-8")) <= 75, raw


def test_ics_has_daily_refresh_hint(club, game_master):
    """The ICS feed includes REFRESH-INTERVAL and X-PUBLISHED-TTL for daily refresh."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "Test Session", timezone.datetime(2024, 6, 15, 22, 0, tzinfo=UTC))
    ics = build_ics(club, timezone.datetime(2024, 6, 20, 12, 0, tzinfo=UTC))

    lines = ics.split("\r\n")

    # Both lines appear exactly once
    assert lines.count("REFRESH-INTERVAL;VALUE=DURATION:P1D") == 1
    assert lines.count("X-PUBLISHED-TTL:P1D") == 1

    # Find positions
    x_wr_calname_idx = next(i for i, line in enumerate(lines) if line.startswith("X-WR-CALNAME:"))
    vevent_idx = next(i for i, line in enumerate(lines) if line == "BEGIN:VEVENT")
    refresh_idx = lines.index("REFRESH-INTERVAL;VALUE=DURATION:P1D")
    ttl_idx = lines.index("X-PUBLISHED-TTL:P1D")

    # Both after X-WR-CALNAME and before first BEGIN:VEVENT
    assert refresh_idx > x_wr_calname_idx
    assert ttl_idx > x_wr_calname_idx
    assert refresh_idx < vevent_idx
    assert ttl_idx < vevent_idx

    # CRLF line ends and folding under 75 octets
    assert ics.endswith("\r\n")
    for raw in lines:
        if raw:
            assert len(raw.encode("utf-8")) <= 75, raw
    assert "\n" not in ics.replace("\r\n", "")

    # Empty club (no sessions) still has the lines
    PlaySession.objects.filter(club=club).delete()
    ics_empty = build_ics(club, timezone.datetime(2024, 6, 20, 12, 0, tzinfo=UTC))
    lines_empty = ics_empty.split("\r\n")
    assert lines_empty.count("REFRESH-INTERVAL;VALUE=DURATION:P1D") == 1
    assert lines_empty.count("X-PUBLISHED-TTL:P1D") == 1


def test_public_feed_logged_out(client, club, game_master):
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "Public session", timezone.now() + timedelta(days=1))
    token = get_or_create_token(club)
    response = Client().get(reverse("play_sessions_public:feed", args=[token]))
    assert response.status_code == 200
    assert response["Content-Type"] == "text/calendar; charset=utf-8"
    assert "private" in response["Cache-Control"]
    assert b"Public session" in response.content


def test_public_feed_wrong_token_404(client):
    assert client.get(reverse("play_sessions_public:feed", args=["wrong-token"])).status_code == 404


def test_public_feed_empty_token_404(client):
    # An empty token cannot match the slug converter, so it routes to 404.
    assert client.get("/sessions/feed/.ics").status_code == 404


def test_feed_token_created_once_and_stable(club, game_master):
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "S", timezone.now() + timedelta(days=1))
    t1 = get_or_create_token(club)
    t2 = get_or_create_token(club)
    assert t1 == t2
    assert len(t1) == 43  # token_urlsafe(32)


def test_feed_token_unique_per_club(club):
    other_club = Club.objects.create(name="Other Club", slug="other-club")
    t1 = get_or_create_token(club)
    t2 = get_or_create_token(other_club)
    assert t1 != t2


def test_feed_reset_admin_invalidates(client, club, game_master, club_admin):
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "S", timezone.now() + timedelta(days=1))
    token = get_or_create_token(club)
    feed_url = reverse("play_sessions_public:feed", args=[token])
    assert client.get(feed_url).status_code == 200

    client.force_login(club_admin)
    reset_url = reverse("play_sessions:feed_reset", kwargs={"club_slug": club.slug})
    # GET is refused
    assert client.get(reset_url).status_code == 405
    # POST resets
    r = client.post(reset_url)
    assert r.status_code in (301, 302)
    # Old token now 404
    assert client.get(feed_url).status_code == 404
    # New token works
    new_token = get_or_create_token(club)
    assert new_token != token
    assert client.get(reverse("play_sessions_public:feed", args=[new_token])).status_code == 200


def test_feed_reset_non_admin_forbidden(client, club, game_master, player):
    reset_url = reverse("play_sessions:feed_reset", kwargs={"club_slug": club.slug})
    client.force_login(player)
    assert client.post(reset_url).status_code == 403
    client.force_login(game_master)
    assert client.post(reset_url).status_code == 403


def test_calendar_page_shows_grid_and_list(client, club, game_master):
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "Grid session", timezone.now() + timedelta(days=1))
    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Grid session" in content
    # Both grid and list are present (hidden by CSS class only)
    assert "d-none d-md-block" in content
    assert "d-md-none" in content
    # Feed link present
    assert "Add to calendar" in content
    assert "webcal://" in content


def test_calendar_prev_next_month_links(client, club, game_master):
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "S", timezone.now() + timedelta(days=1))
    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)
    content = response.content.decode()
    assert "?month=" in content
    # Bad month falls back to current month (page still 200)
    assert client.get(url + "?month=not-a-month").status_code == 200


def test_nav_sessions_present_for_member(client, club, player, game_master):
    client.force_login(player)
    Membership.objects.get(user=game_master, club=club)
    session = _session(club, "S", timezone.now() + timedelta(days=1))
    url = reverse("play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk})
    response = client.get(url)
    assert response.status_code == 200
    assert "Sessions" in response.content.decode()


def test_club_home_next_session_block_gm_and_admin(client, club, game_master, club_admin):
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "Coming up", timezone.now() + timedelta(days=2))
    for user in (game_master, club_admin):
        client.force_login(user)
        response = client.get(reverse("club_home", kwargs={"club_slug": club.slug}))
        assert response.status_code == 200, f"{user.email} club_home"
        assert "Coming up" in response.content.decode()
        client.logout()


def test_club_home_player_redirect_unchanged(client, club, player):
    client.force_login(player)
    response = client.get(reverse("club_home", kwargs={"club_slug": club.slug}))
    assert response.status_code == 302
    assert response.url == reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug})


def test_player_dashboard_next_session_card(client, club, player, character):
    club.timezone = "UTC"
    club.save()
    gm = Membership.objects.filter(club=club, is_game_master=True).first()
    if gm is None:
        gm_user = User.objects.create_user(email="gm2@test.com", password="pw", display_name="Gm2")
        gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    _session(club, "Dashboard session", timezone.now() + timedelta(days=2))
    client.force_login(player)
    response = client.get(reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug}))
    assert response.status_code == 200
    assert "Dashboard session" in response.content.decode()


def _gm_membership(club):
    gm = Membership.objects.filter(club=club, is_game_master=True).first()
    if gm is None:
        gm_user = User.objects.create_user(email="gm@test.com", password="pw", display_name="Gm")
        gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    return gm


def test_player_dashboard_shows_upcoming_list_up_to_three(client, club, player, character):
    club.timezone = "UTC"
    club.save()
    _gm_membership(club)
    today = timezone.now()
    _session(club, "Session One", today + timedelta(days=1))
    _session(club, "Session Two", today + timedelta(days=2))
    _session(club, "Session Three", today + timedelta(days=3))
    client.force_login(player)
    response = client.get(reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug}))
    assert response.status_code == 200
    content = response.content.decode()
    for title in ("Session One", "Session Two", "Session Three"):
        assert title in content
    assert reverse("play_sessions:calendar", kwargs={"club_slug": club.slug}) in content


def test_player_dashboard_shows_fewer_than_three_and_empty(client, club, player, character):
    club.timezone = "UTC"
    club.save()
    _gm_membership(club)
    _session(club, "Lone session", timezone.now() + timedelta(days=1))
    client.force_login(player)
    response = client.get(reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug}))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Lone session" in content
    assert "No sessions are scheduled yet." not in content

    PlaySession.objects.filter(club=club).delete()
    response = client.get(reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug}))
    content = response.content.decode()
    assert "No sessions are scheduled yet." in content


def test_player_dashboard_cancelled_marked_no_answer_badge(client, club, player, character):
    club.timezone = "UTC"
    club.save()
    _gm_membership(club)
    player_membership = Membership.objects.get(user=player, club=club)
    cancelled = _session(
        club,
        "Cancelled session",
        timezone.now() + timedelta(days=1),
        cancelled=True,
    )
    PlayerRSVP.objects.create(session=cancelled, member=player_membership, answer="yes")
    client.force_login(player)
    response = client.get(reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug}))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Cancelled session" in content
    assert "Cancelled" in content
    assert "You: Yes" not in content


def test_dashboard_list_matches_upcoming_sessions_query(client, club, player, character):
    """Dashboard list uses the shared query: same order, is_next and when_text."""
    club.timezone = "UTC"
    club.save()
    _gm_membership(club)
    membership = Membership.objects.get(user=player, club=club)
    today = timezone.now()
    s_one = _session(club, "Session One", today + timedelta(days=1))
    s_two = _session(club, "Session Two", today + timedelta(days=3))
    _session(club, "Session Three", today + timedelta(days=5))

    from play_sessions.upcoming import upcoming_sessions

    data = upcoming_sessions(club, today, membership, 3)
    rows = data["sessions"]
    assert [r["id"] for r in rows] == [s_one.pk, s_two.pk, rows[2]["id"]]
    assert rows[0]["is_next"] is True
    assert rows[0]["when_text"] == "tomorrow"
    assert rows[1]["is_next"] is False
    assert rows[1]["when_text"] is None

    client.force_login(player)
    response = client.get(reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug}))
    assert response.status_code == 200
    content = response.content.decode()
    # Same order as the shared query, first non-cancelled row is "Next".
    assert content.index("Session One") < content.index("Session Two")
    assert "Next" in content
    assert "tomorrow" in content


def test_club_home_shows_upcoming_list_gm_and_admin(client, club, game_master, club_admin):
    club.timezone = "UTC"
    club.save()
    _gm_membership(club)
    _session(club, "Club home session", timezone.now() + timedelta(days=2))
    calendar_url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    for user in (game_master, club_admin):
        client.force_login(user)
        response = client.get(reverse("club_home", kwargs={"club_slug": club.slug}))
        assert response.status_code == 200, f"{user.email} club_home"
        content = response.content.decode()
        assert "Club home session" in content
        assert calendar_url in content
        client.logout()


def test_isolation_club_b_not_in_club_a(client, club, game_master):
    club.timezone = "UTC"
    club.save()
    other_club = Club.objects.create(name="Other Club", slug="other-club")
    other_club.timezone = "UTC"
    other_club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "Club A session", timezone.now() + timedelta(days=1))
    _session(other_club, "Club B session", timezone.now() + timedelta(days=1))

    client.force_login(game_master)
    # Club A page
    a = client.get(reverse("play_sessions:calendar", kwargs={"club_slug": club.slug}))
    assert "Club A session" in a.content.decode()
    assert "Club B session" not in a.content.decode()
    # Club A feed only has Club A events
    token = get_or_create_token(club)
    feed = client.get(reverse("play_sessions_public:feed", args=[token]))
    assert b"Club A session" in feed.content
    assert b"Club B session" not in feed.content
    # Another club's ?month= leaks nothing
    b = client.get(
        reverse("play_sessions:calendar", kwargs={"club_slug": club.slug}) + "?month=2025-01"
    )
    assert b.status_code == 200


def test_ics_crlf_notes_do_not_leak_bare_cr(club, game_master):
    """Browser textareas submit CRLF; the .ics must not carry a stray CR."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(
        club,
        "Crlf",
        datetime(2024, 6, 15, 22, 0, tzinfo=UTC),
        notes="line1\r\nline2\rline3",
    )
    ics = build_ics(club, datetime(2024, 6, 20, 12, 0, tzinfo=UTC))
    assert "line1\\nline2\\nline3" in ics.replace("\r\n ", "")
    # Every CR is part of a CRLF pair.
    assert ics.count("\r") == ics.count("\r\n")
    assert "\r" not in ics.replace("\r\n", "")


def test_feed_reset_before_any_calendar_view(client, club, club_admin):
    """Reset must not 500 when no SessionSettings row exists yet."""
    from play_sessions.models import SessionSettings

    assert not SessionSettings.objects.filter(club=club).exists()
    client.force_login(club_admin)
    reset_url = reverse("play_sessions:feed_reset", kwargs={"club_slug": club.slug})
    assert client.post(reset_url).status_code in (301, 302)
    token = SessionSettings.objects.get(club=club).feed_token
    assert token
    assert client.get(reverse("play_sessions_public:feed", args=[token])).status_code == 200


def test_calendar_month_nav_outside_grid_and_full_width(client, club, player):
    """Month nav shows at every width (not inside the d-none grid); list is not a side column."""
    client.force_login(player)
    r = client.get(reverse("play_sessions:calendar", kwargs={"club_slug": club.slug}))
    html = r.content.decode()
    nav_pos = html.index("sessions-nav")
    grid_pos = html.index("sessions-grid")
    assert nav_pos < grid_pos
    assert "d-none d-md-block" in html
    assert "col-md-4" not in html


# S1: Sessions page "Coming up" list tests (P18)
_NY = ZoneInfo("America/New_York")


def _ny(date_obj, hour, minute=0):
    """Aware UTC datetime for the given America/New_York local wall time on a date."""
    return datetime(
        date_obj.year, date_obj.month, date_obj.day, hour, minute, tzinfo=_NY
    ).astimezone(UTC)


def _membership(club, email, **flags):
    user = User.objects.create_user(email=email, password="pass12345678")
    return Membership.objects.create(user=user, club=club, **flags)


def _session_s1(club, starts_at, ends_at=None, title="Session", cancelled=False):
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=starts_at,
        ends_at=ends_at,
        cancelled=cancelled,
    )


def test_calendar_coming_up_list_renders_above_grid(client, club, game_master):
    """The coming-up list renders above the month grid with next 5 sessions."""
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    now = timezone.now()

    _session_s1(club, starts_at=now + timedelta(hours=2), title="S1")
    _session_s1(club, starts_at=now + timedelta(days=1), title="S2")
    _session_s1(club, starts_at=now + timedelta(days=2), title="S3")
    _session_s1(club, starts_at=now + timedelta(days=3), title="S4")
    _session_s1(club, starts_at=now + timedelta(days=4), title="S5")
    _session_s1(club, starts_at=now + timedelta(days=5), title="S6")

    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    content = strip_tokens(response.content.decode())
    # Coming up list appears before the grid
    coming_up_pos = content.index("coming-up")
    grid_pos = content.index("sessions-grid")
    assert coming_up_pos < grid_pos
    # All 5 sessions (limit 5) appear in coming-up list
    coming_up_end = content.index("</section>", coming_up_pos)  # end of coming-up section
    coming_up_section = content[coming_up_pos:coming_up_end]
    for i in range(1, 6):
        assert f"S{i}" in coming_up_section
    # 6th session not in coming-up list (capped at 5)
    assert "S6" not in coming_up_section


def _club_today(club):
    """Club-local date for right now."""
    return core.to_club_local(club, timezone.now()).date()


def _month_noon(club, year, month):
    """Noon club-local on day 15 of the given month, as an aware UTC datetime.

    Day 15 exists in every month and noon never falls in a DST gap, so the
    result is always in the requested month no matter how long the current
    month is.
    """
    return datetime(year, month, 15, 12, 0, tzinfo=core.club_zone(club)).astimezone(UTC)


def _next_month_15(club):
    """Noon club-local on the 15th of next month, as an aware UTC datetime.

    Always in the next month, even when today is the 1st of a 31-day month.
    """
    today = _club_today(club)
    if today.month == 12:
        return _month_noon(club, today.year + 1, 1)
    return _month_noon(club, today.year, today.month + 1)


def test_calendar_coming_up_identical_across_month_nav(client, club, game_master):
    """The coming-up list is identical regardless of which month the calendar shows."""
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    now = timezone.now()

    soon = now + timedelta(days=3)
    later = _next_month_15(club)
    _session_s1(club, starts_at=soon, title="Soon session")
    _session_s1(club, starts_at=later, title="Later session")

    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    # View the current month
    r1 = client.get(url)
    # View the month of the soon session
    r2 = client.get(url + f"?month={soon:%Y-%m}")
    # View the month of the later session
    r3 = client.get(url + f"?month={later:%Y-%m}")

    # Coming up list should be identical in all three responses
    for r in [r1, r2, r3]:
        assert r.status_code == 200
    assert "Soon session" in r1.content.decode()
    assert "Soon session" in r2.content.decode()
    assert "Soon session" in r3.content.decode()
    assert "Later session" in r1.content.decode()
    assert "Later session" in r2.content.decode()
    assert "Later session" in r3.content.decode()


def test_calendar_coming_up_cancelled_marked_and_no_answer_badge(client, club, game_master, player):
    """Cancelled sessions are marked 'Cancelled' with muted styling and no answer badge."""
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    membership = _membership(club, "player@test.com")
    now = timezone.now()

    cancelled = _session_s1(
        club,
        starts_at=now + timedelta(days=2),
        title="Cancelled session",
        cancelled=True,
    )
    _session_s1(club, starts_at=now + timedelta(days=3), title="Normal session")
    PlayerRSVP.objects.create(session=cancelled, member=membership, answer="yes")

    client.force_login(player)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)

    assert response.status_code == 200
    content = response.content.decode()
    assert "Cancelled" in content
    assert "coming-up-row--cancelled" in content
    # No 'You: Yes' badge for cancelled session
    assert "You: Yes" not in content


def test_calendar_coming_up_first_non_cancelled_has_next_badge(client, club, game_master, player):
    """First non-cancelled row has 'Next' badge and when_text."""
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _membership(club, "player@test.com")
    now = timezone.now()

    cancelled_first = now + timedelta(days=1)
    tomorrow = now + timedelta(days=2)
    _session_s1(club, starts_at=cancelled_first, title="Cancelled first", cancelled=True)
    _session_s1(club, starts_at=tomorrow, title="Tomorrow session")

    client.force_login(player)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)

    assert response.status_code == 200
    content = response.content.decode()
    assert "Tomorrow session" in content
    assert "Next" in content
    assert "tomorrow" in content.lower()
    # Cancelled first session should NOT have Next badge
    assert content.index("Cancelled first") < content.index("Tomorrow session")


def test_calendar_coming_up_show_month_link_appears_when_different_month(client, club, game_master):
    """Show that month link appears only when first upcoming session is in a different month."""
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    now = timezone.now()

    # Get the current month in the club's timezone
    from play_sessions import core

    core.club_zone(club)
    now_local = core.to_club_local(club, now)
    current_month_start = now_local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    current_month_end = (current_month_start.replace(day=28) + timedelta(days=4)).replace(
        day=1
    ) - timedelta(seconds=1)

    # First session is in a different month (the 15th of next month always is)
    next_month = _next_month_15(club)
    next_month_local = core.to_club_local(club, next_month)
    expected_label = f"{cal_module.month_name[next_month_local.month]} {next_month_local.year}"
    _session_s1(club, starts_at=next_month, title="Next month session")

    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)

    assert response.status_code == 200
    content = response.content.decode()
    # The link names the month it opens
    assert f"Show {expected_label}" in content
    assert "Show that month" not in content
    assert response.context["month_link_label"] == expected_label

    # Now add a session in the current month (use a date in the current month)
    # Find a date in the current month that's in the future
    days_until_end = (current_month_end.date() - now_local.date()).days
    if days_until_end > 1:
        # There's room in the current month
        offset = min(5, days_until_end - 1)
        session_in_current_month = now + timedelta(days=offset)
    else:
        # Current month is ending. "Upcoming" counts from the start of the club-local
        # day, so a session at "now" is upcoming and always in the current month.
        session_in_current_month = now

    _session_s1(club, starts_at=session_in_current_month, title="This month session")

    response = client.get(url)
    content = response.content.decode()
    # First upcoming is now in current month, so no show-month link
    assert "Show that month" not in content


def _show_month_link_navigates(client, club, game_master):
    """Body of the month-link navigation test; runs under whatever now is."""
    next_month = _next_month_15(club)
    next_month_local = core.to_club_local(club, next_month)
    month_param = f"{next_month_local.year}-{next_month_local.month:02d}"
    expected_label = f"{cal_module.month_name[next_month_local.month]} {next_month_local.year}"
    _session_s1(club, starts_at=next_month, title="Next month session")

    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    # The link names the month it opens and links to that month
    assert f"Show {expected_label}" in content
    assert f'href="?month={month_param}"' in content
    # Following the link moves the calendar to that month
    response = client.get(url + "?month=" + month_param)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Next month session" in content


def test_calendar_coming_up_show_month_link_navigates_to_that_month(client, club, game_master):
    """Clicking 'Show that month' moves the calendar to that month."""
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _show_month_link_navigates(client, club, game_master)


@pytest.mark.parametrize(
    "frozen_now",
    [
        timezone.datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        timezone.datetime(2026, 12, 31, 12, 0, tzinfo=UTC),
        timezone.datetime(2026, 1, 31, 12, 0, tzinfo=UTC),
        timezone.datetime(2026, 2, 28, 12, 0, tzinfo=UTC),
        timezone.datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
    ],
    ids=[
        "2026-12-01",
        "2026-12-31",
        "2026-01-31",
        "2026-02-28",
        "2026-03-01",
    ],
)
def test_calendar_coming_up_show_month_link_navigates_frozen_dates(
    client, club, game_master, frozen_now
):
    """The month link works on the 1st/last day of any month (regression for PR 737)."""
    club.timezone = "America/New_York"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    with patch("django.utils.timezone.now", return_value=frozen_now):
        _show_month_link_navigates(client, club, game_master)


@pytest.mark.story("P3")
def test_calendar_feed_input_has_accessible_name(client, club, game_master):
    """The feed address box has an accessible name and stays readonly."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    client.force_login(game_master)
    response = client.get(reverse("play_sessions:calendar", kwargs={"club_slug": club.slug}))
    assert response.status_code == 200
    content = response.content.decode()
    assert 'aria-label="Calendar feed link"' in content
    assert "readonly" in content
    assert "data-select-on-focus" in content
    assert "<textarea" in content
    assert "/sessions/feed/" in content
    assert '<input type="text" aria-label="Calendar feed link"' not in content


def test_calendar_month_nav_links_keep_aria_labels(client, club, game_master):
    """The previous/next month arrows keep their accessible names."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    client.force_login(game_master)
    response = client.get(reverse("play_sessions:calendar", kwargs={"club_slug": club.slug}))
    assert response.status_code == 200
    content = response.content.decode()
    assert 'aria-label="Previous month"' in content
    assert 'aria-label="Next month"' in content


def test_sessions_css_gives_phone_nav_links_44px_tap_target():
    """sessions.css gives the month arrows a 44 px phone tap target."""
    css = (settings.BASE_DIR / "static/css/sessions.css").read_text()
    assert "@media (max-width: 575.98px)" in css
    assert "min-width: 44px" in css
    assert "min-height: 44px" in css


def _add_links(content):
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    return [
        a
        for a in soup.find_all("a")
        if a.get("href", "").split("?")[0].endswith("/sessions/new/")
        and "wm-menu-link" not in a.get("class", [])
    ]


def test_calendar_empty_state_has_exactly_one_add_session_button(
    client, club, game_master, club_admin, player
):
    """GM and admin see one 'Add session' button in the empty state; a player sees none."""
    club.timezone = "UTC"
    club.save()
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})

    client.force_login(player)
    content = client.get(url).content.decode()
    assert "No sessions are scheduled yet." in content
    assert _add_links(content) == []

    for user in (game_master, club_admin):
        client.force_login(user)
        content = client.get(url).content.decode()
        assert "No sessions are scheduled yet." in content
        links = [a for a in _add_links(content) if "?date=" not in a["href"]]
        assert len(links) == 1
        assert "Add session" in links[0].get_text()
        assert "Add a session" not in content


def test_calendar_add_session_button_shows_with_sessions(client, club, game_master, player):
    club.timezone = "UTC"
    club.save()
    PlaySession.objects.create(
        club=club,
        title="Booked",
        starts_at=timezone.now() + timedelta(days=2),
        ends_at=timezone.now() + timedelta(days=2, hours=3),
    )
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    client.force_login(game_master)
    content = client.get(url).content.decode()
    plain = [a for a in _add_links(content) if "?date=" not in a["href"]]
    assert len(plain) == 1
    assert "Add session" in plain[0].get_text()

    client.force_login(player)
    assert _add_links(client.get(url).content.decode()) == []


def test_calendar_day_numbers_link_for_today_and_future_only(client, club, game_master, player):
    club.timezone = "UTC"
    club.save()
    now = timezone.now()
    today = core.to_club_local(club, now).date()
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    session = PlaySession.objects.create(
        club=club,
        title="Grid session",
        starts_at=now + timedelta(days=1),
        ends_at=now + timedelta(days=1, hours=2),
    )

    client.force_login(game_master)
    content = client.get(url).content.decode()
    hrefs = {a["href"]: a.get("aria-label") for a in _add_links(content)}
    label = f"Add session on {today.day} {today:%B %Y}"
    assert hrefs[f"/c/{club.slug}/sessions/new/?date={today.isoformat()}"] == label
    future = today + timedelta(days=1)
    assert f"?date={future.isoformat()}" in "".join(hrefs)
    past = today - timedelta(days=1)
    assert f"?date={past.isoformat()}" not in "".join(hrefs)
    assert f"/sessions/{session.pk}/" in content

    client.force_login(player)
    content = client.get(url).content.decode()
    assert "?date=" not in content
    assert f"/sessions/{session.pk}/" in content


def test_calendar_coming_up_club_scoped_other_clubs_excluded(client, club, game_master):
    """Coming up list only shows sessions from the current club."""
    club.timezone = "UTC"
    club.save()
    other_club = Club.objects.create(name="Other Club", slug="other-club")
    other_club.timezone = "UTC"
    other_club.save()
    Membership.objects.get(user=game_master, club=club)
    _membership(other_club, "gm2@test.com", is_game_master=True)
    now = timezone.now()

    _session_s1(club, starts_at=now + timedelta(days=1), title="Our session")
    _session_s1(other_club, starts_at=now + timedelta(days=1), title="Their session")

    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)

    assert response.status_code == 200
    content = response.content.decode()
    assert "Our session" in content
    assert "Their session" not in content


def test_calendar_coming_up_capped_at_five(client, club, game_master):
    """Coming up list is capped at 5 sessions."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    now = timezone.now()

    for i in range(7):
        _session_s1(club, starts_at=now + timedelta(days=i + 1), title=f"S{i + 1}")

    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)

    assert response.status_code == 200
    content = strip_tokens(response.content.decode())
    # Check only the coming-up section
    coming_up_pos = content.index("coming-up")
    coming_up_end = content.index("</section>", coming_up_pos)
    coming_up_section = content[coming_up_pos:coming_up_end]
    # First 5 sessions appear
    for i in range(1, 6):
        assert f"S{i}" in coming_up_section
    # Sessions 6 and 7 do not
    assert "S6" not in coming_up_section
    assert "S7" not in coming_up_section


def test_player_dashboard_loads_sessions_css_and_card(client, club, player, character):
    """The dashboard list needs sessions.css and sits inside a card with a link inside it."""
    club.timezone = "UTC"
    club.save()
    _gm_membership(club)
    _session(club, "Styled session", timezone.now() + timedelta(days=2))
    client.force_login(player)
    response = client.get(reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug}))
    html = response.content.decode()
    assert "css/sessions.css" in html
    card_start = html.index("coming-up-list")
    card_open = html.rindex("wm-dashboard-section", 0, card_start)
    link = html.index("View all sessions", card_start)
    # No second heading: the card header carries it.
    assert html.count('class="coming-up-heading"') == 0
    assert card_open < card_start < link


def test_club_home_loads_sessions_css(client, club, game_master):
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    _session(club, "Desk session", timezone.now() + timedelta(days=2))
    client.force_login(game_master)
    response = client.get(reverse("club_home", kwargs={"club_slug": club.slug}))
    html = response.content.decode()
    assert "css/sessions.css" in html
    assert "coming-up-row" in html


@pytest.mark.usefixtures("mid_month_now")
def test_calendar_month_list_excludes_coming_up(client, club, game_master):
    """Sessions in the "Upcoming" block do not repeat in the phone month list."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    now = timezone.now()

    _session_s1(club, starts_at=now + timedelta(days=1), title="The Sunless Cellar")
    _session_s1(club, starts_at=now + timedelta(days=2), title="The Whispering Caves")

    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()

    coming_up_start = content.index("coming-up")
    coming_up_end = content.index("</section>", coming_up_start)
    coming_up_section = content[coming_up_start:coming_up_end]
    assert coming_up_section.count("The Sunless Cellar") == 1
    assert coming_up_section.count("The Whispering Caves") == 1

    list_start = content.index("sessions-list")
    list_end = content.index("</div>", list_start)
    list_section = content[list_start:list_end]
    assert "The Sunless Cellar" not in list_section
    assert "The Whispering Caves" not in list_section

    grid_start = content.index("sessions-grid")
    grid_section = content[grid_start:]
    assert "The Sunless Cellar" in grid_section
    assert "The Whispering Caves" in grid_section


@pytest.mark.usefixtures("mid_month_now")
def test_calendar_month_list_shows_6th_session(client, club, game_master):
    """A session beyond the coming-up limit of 5 still appears in the month list."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    now = timezone.now()

    for i in range(1, 7):
        _session_s1(club, starts_at=now + timedelta(days=i), title=f"S{i}")

    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()

    list_start = content.index("sessions-list")
    list_end = content.index("</div>", list_start)
    list_section = content[list_start:list_end]
    assert "S6" in list_section
    for i in range(1, 6):
        assert f"S{i}" not in list_section


def test_calendar_month_list_shows_past_session_in_other_month(client, club, game_master):
    """A past session in a non-current month still appears in the month list."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)

    past = timezone.datetime(2026, 1, 15, 14, 0, tzinfo=UTC)
    _session_s1(club, starts_at=past, title="Old session")

    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url + "?month=2026-01")
    assert response.status_code == 200
    content = response.content.decode()

    list_start = content.index("sessions-list")
    list_end = content.index("</div>", list_start)
    list_section = content[list_start:list_end]
    assert "Old session" in list_section


@pytest.mark.usefixtures("mid_month_now")
def test_calendar_month_list_empty_when_all_in_coming_up(client, club, game_master):
    """When all sessions of the month are in coming_up, list says 'No other sessions this month.'"""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    now = timezone.now()

    _session_s1(club, starts_at=now + timedelta(days=1), title="Solo session")

    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()

    list_start = content.index("sessions-list")
    list_end = content.index("</div>", list_start)
    list_section = content[list_start:list_end]
    assert "No other sessions this month." in list_section


@pytest.mark.usefixtures("mid_month_now")
def test_upcoming_list_exclude_ids_unit(club, game_master):
    """Unit test: upcoming_list drops sessions whose pks are in exclude_ids."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    today = core.to_club_local(club, timezone.now()).date()
    year, month = today.year, today.month

    s1 = _session_s1(club, starts_at=timezone.now() + timedelta(days=1), title="Excluded")
    _session_s1(club, starts_at=timezone.now() + timedelta(days=2), title="Shown")

    result = calendar_helpers.upcoming_list(club, year, month, today, exclude_ids={s1.pk})
    dates_titles = []
    for day in result:
        for s in day["sessions"]:
            dates_titles.append(s.title)
    assert "Excluded" not in dates_titles
    assert "Shown" in dates_titles

    result_all = calendar_helpers.upcoming_list(club, year, month, today)
    dates_titles_all = []
    for day in result_all:
        for s in day["sessions"]:
            dates_titles_all.append(s.title)
    assert "Excluded" in dates_titles_all
    assert "Shown" in dates_titles_all


def test_calendar_feed_card_uses_shared_components(client, club, game_master):
    """The Calendar feed card uses card_open/card_close and an h2 heading."""
    club.timezone = "UTC"
    club.save()
    Membership.objects.get(user=game_master, club=club)
    client.force_login(game_master)
    response = client.get(reverse("play_sessions:calendar", kwargs={"club_slug": club.slug}))
    assert response.status_code == 200
    content = response.content.decode()
    # card_open with title="Calendar feed" renders h2.wm-card-title
    assert '<h2 class="wm-card-title">Calendar feed</h2>' in content
    # No raw Bootstrap card markup
    assert 'class="card mb-3"' not in content
    assert '<h5 class="card-title">Calendar feed</h5>' not in content
    assert "wm-card" in content


@pytest.mark.story("U1020")
def test_public_feed_archived_club_404_then_restored_200(club):
    token = get_or_create_token(club)
    url = reverse("play_sessions_public:feed", args=[token])
    club.archived_at = timezone.now()
    club.save()
    assert Client().get(url).status_code == 404
    club.archived_at = None
    club.save()
    assert Client().get(url).status_code == 200


@pytest.mark.story("U991")
@pytest.mark.usefixtures("mid_month_now")
def test_calendar_names_club_zone_not_utc(client, club, game_master):
    club.timezone = "America/New_York"
    club.save()
    _session(club, "Zone session", datetime(2027, 6, 15, 23, 0, tzinfo=UTC))
    client.force_login(game_master)
    SessionSettings.objects.create(club=club, feed_token="feed-token-for-test")
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    content = strip_tokens(client.get(url).content.decode())
    assert "Times are in America/New_York." in content
    assert "UTC" not in content
    assert 'data-club-zone="America/New_York"' in content
    assert "<time" in content
    assert (
        "Subscribe to this club's sessions in your calendar app. "
        "Your calendar app shows each session in your own time." in " ".join(content.split())
    )


@pytest.mark.story("U991")
@pytest.mark.usefixtures("mid_month_now")
def test_calendar_bad_zone_says_utc_fallback(client, club, game_master):
    club.timezone = "Not/AZone"
    club.save()
    client.force_login(game_master)
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    content = client.get(url).content.decode()
    assert f"Times are in {settings.TIME_ZONE}." in content


@pytest.mark.story("U991")
def test_ics_has_no_your_time_text(club, game_master):
    _session(club, "Feed", datetime(2027, 6, 15, 23, 0, tzinfo=UTC))
    ics = build_ics(club, datetime(2027, 6, 1, tzinfo=UTC))
    assert "your time" not in ics


@pytest.mark.story("U1461")
@pytest.mark.usefixtures("mid_month_now")
def test_phone_list_shows_past_session_of_current_month(client, club, game_master):
    club.timezone = "UTC"
    club.save()
    past = datetime(2027, 6, 3, 18, 0, tzinfo=UTC)
    later = datetime(2027, 6, 12, 18, 0, tzinfo=UTC)
    _session_s1(club, starts_at=past, title="Old Barrow Run")
    _session_s1(club, starts_at=later, title="Frozen Keep Dive")

    client.force_login(game_master)
    response = client.get(reverse("play_sessions:calendar", kwargs={"club_slug": club.slug}))
    content = response.content.decode()

    list_start = content.index('class="sessions-list')
    list_section = content[list_start:]
    assert list_section.count("Old Barrow Run") == 1
    assert "wm-badge" in list_section
    assert "Past" in list_section
    assert "Frozen Keep Dive" not in list_section
    coming_up = content[content.index("coming-up") : list_start]
    assert "Frozen Keep Dive" in coming_up
    assert "Old Barrow Run" not in coming_up.split("sessions-grid")[0]


@pytest.mark.story("U1461")
def test_upcoming_list_marks_past_sessions_in_date_order(club):
    club.timezone = "UTC"
    club.save()
    today = datetime(2027, 6, 10, 12, 0, tzinfo=UTC).date()
    _session_s1(club, datetime(2027, 6, 12, 18, 0, tzinfo=UTC), title="Later")
    _session_s1(club, datetime(2027, 6, 3, 18, 0, tzinfo=UTC), title="Early")
    _session_s1(
        club,
        datetime(2027, 6, 9, 22, 0, tzinfo=UTC),
        ends_at=datetime(2027, 6, 10, 2, 0, tzinfo=UTC),
        title="Overnight",
    )
    _session_s1(club, datetime(2027, 6, 10, 9, 0, tzinfo=UTC), title="Today")

    days = calendar_helpers.upcoming_list(club, 2027, 6, today)
    flags = {s.title: s.is_past for d in days for s in d["sessions"]}
    assert flags == {"Early": True, "Overnight": False, "Today": False, "Later": False}
    dates = [d["date"] for d in days]
    assert dates == sorted(dates)


@pytest.mark.story("U1461")
def test_upcoming_list_marks_earlier_month_sessions_past(club):
    club.timezone = "UTC"
    club.save()
    _session_s1(club, datetime(2027, 5, 3, 18, 0, tzinfo=UTC), title="May")
    days = calendar_helpers.upcoming_list(club, 2027, 5, datetime(2027, 6, 10).date())
    assert days[0]["sessions"][0].is_past is True
