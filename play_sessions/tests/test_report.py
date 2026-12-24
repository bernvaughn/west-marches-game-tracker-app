"""Tests for P7 (sheet history) and P8 (attendance report)."""

from datetime import UTC, date, datetime, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions.models import PlaySession, SessionAttendance
from play_sessions.report import parse_range, report_rows, sheet_history
from player_characters.models import Character
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db]


def _make_user(email):
    return User.objects.create_user(email=email, password="pass12345678")


def _make_club(timezone_name="America/New_York"):
    return Club.objects.create(name="Report Club", slug="report-club", timezone=timezone_name)


def _make_membership(user, club, is_admin=False, is_gm=False):
    return Membership.objects.create(
        user=user, club=club, is_club_admin=is_admin, is_game_master=is_gm
    )


def _make_character(name, club, owner):
    return Character.objects.create(name=name, club=club, owner=owner)


def _make_session(club, title, starts_at, cancelled=False, **kwargs):
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=starts_at,
        cancelled=cancelled,
        **kwargs,
    )


def _make_attendance(session, character, played=True):
    return SessionAttendance.objects.create(session=session, character=character, played=played)


# ---------------------------------------------------------------------------
# parse_range
# ---------------------------------------------------------------------------


def test_parse_range_blank():
    start, end, error = parse_range({}, None)
    assert start is None
    assert end is None
    assert error is None


def test_parse_range_start_and_end():
    start, end, error = parse_range({"start": "2024-01-01", "end": "2024-01-31"}, None)
    assert start.isoformat() == "2024-01-01"
    assert end.isoformat() == "2024-01-31"
    assert error is None


def test_parse_range_bad_date():
    start, end, error = parse_range({"start": "not-a-date"}, None)
    assert start is None
    assert end is None
    assert error is not None


def test_parse_range_end_before_start():
    start, end, error = parse_range({"start": "2024-02-01", "end": "2024-01-01"}, None)
    assert start is None
    assert end is None
    assert error is not None


# ---------------------------------------------------------------------------
# P8: report rows (character / player grouping)
# ---------------------------------------------------------------------------


def test_two_characters_one_player_count_once_for_player():
    club = _make_club()
    player_user = _make_user("player@test.com")
    player_mem = _make_membership(player_user, club)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)

    char_a = _make_character("Char A", club, player_mem)
    char_b = _make_character("Char B", club, player_mem)

    session = _make_session(club, "Session 1", timezone.now())
    _make_attendance(session, char_a, played=True)
    _make_attendance(session, char_b, played=True)

    characters, players = report_rows(club, None, None)

    assert len(characters) == 2
    assert {c["name"] for c in characters} == {"Char A", "Char B"}
    assert all(c["sessions"] == 1 for c in characters)
    assert len(players) == 1
    assert players[0]["sessions"] == 1  # player counts once for the session
    assert players[0]["name"] == player_user.display_name or player_user.email


def test_played_false_and_cancelled_never_count():
    club = _make_club()
    player_user = _make_user("player@test.com")
    player_mem = _make_membership(player_user, club)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)

    char = _make_character("Char", club, player_mem)

    played_session = _make_session(club, "Played", timezone.now())
    _make_attendance(played_session, char, played=True)

    absent_session = _make_session(club, "Absent", timezone.now() + timedelta(days=1))
    _make_attendance(absent_session, char, played=False)

    cancelled_session = _make_session(
        club, "Cancelled", timezone.now() + timedelta(days=2), cancelled=True
    )
    _make_attendance(cancelled_session, char, played=True)

    characters, players = report_rows(club, None, None)

    assert len(characters) == 1
    assert characters[0]["sessions"] == 1
    assert characters[0]["name"] == "Char"
    assert len(players) == 1
    assert players[0]["sessions"] == 1


# ---------------------------------------------------------------------------
# P8: date range filter (club-local, inclusive, DST safe)
# ---------------------------------------------------------------------------


def test_range_filter_inclusive_and_dst():
    club = _make_club("America/New_York")
    player_user = _make_user("player@test.com")
    player_mem = _make_membership(player_user, club)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)
    char = _make_character("Char", club, player_mem)

    # 2024-03-10 23:30 ET (EDT, UTC-4) = 2024-03-11 03:30 UTC
    end_day_session = _make_session(club, "End day", datetime(2024, 3, 11, 3, 30, tzinfo=UTC))
    # 2024-03-11 00:30 ET (EDT, UTC-4) = 2024-03-11 04:30 UTC
    next_day_session = _make_session(club, "Next day", datetime(2024, 3, 11, 4, 30, tzinfo=UTC))
    _make_attendance(end_day_session, char, played=True)
    _make_attendance(next_day_session, char, played=True)

    # Range end = 2024-03-10 (club-local). 23:30 ET on Mar 10 counts;
    # 00:30 ET on Mar 11 does not.
    start = date(2024, 3, 10)
    end = date(2024, 3, 10)
    characters, players = report_rows(club, start, end)

    assert len(characters) == 1
    assert characters[0]["sessions"] == 1


def test_range_filter_start_inclusive():
    club = _make_club("America/New_York")
    player_user = _make_user("player@test.com")
    player_mem = _make_membership(player_user, club)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)
    char = _make_character("Char", club, player_mem)

    session = _make_session(
        club, "Session", datetime(2024, 3, 10, 5, 0, tzinfo=UTC)
    )  # 2024-03-10 00:00 ET
    _make_attendance(session, char, played=True)

    start = date(2024, 3, 10)
    characters, _ = report_rows(club, start, None)
    assert characters[0]["sessions"] == 1


# ---------------------------------------------------------------------------
# P8: report view (admin only, CSV link, error alert)
# ---------------------------------------------------------------------------


def test_report_view_admin_200(client):
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    client.force_login(admin_user)

    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    assert b"Attendance report" in response.content


def test_report_view_player_403(client):
    club = _make_club()
    player_user = _make_user("player@test.com")
    _make_membership(player_user, club)
    client.force_login(player_user)

    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 403


def test_report_view_gm_200(client):
    club = _make_club()
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)
    client.force_login(gm_user)

    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200


def test_report_csv_gm_200(client):
    club = _make_club()
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)
    client.force_login(gm_user)

    response = client.get(reverse("play_sessions:report_csv", kwargs={"club_slug": club.slug}))
    assert response.status_code == 200


def test_report_link_shown_to_gm(client):
    club = _make_club()
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)
    client.force_login(gm_user)

    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(reverse("play_sessions:calendar", kwargs={"club_slug": club.slug}))
    assert f'href="{url}"' in response.content.decode()


def test_report_view_anonymous_redirect(client):
    club = _make_club()
    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 302
    assert "/accounts/login/" in response.url


def test_report_view_superuser_200(client):
    club = _make_club()
    su = _make_user("su@test.com")
    su.is_superuser = True
    su.save()
    client.force_login(su)

    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200


def test_report_view_another_club_hidden(client):
    club = _make_club()
    other_club = Club.objects.create(name="Other", slug="other-club")
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    player_user = _make_user("player@test.com")
    player_mem = _make_membership(player_user, other_club)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, other_club, is_gm=True)

    char = _make_character("Char", other_club, player_mem)
    session = _make_session(other_club, "Other Session", timezone.now())
    _make_attendance(session, char, played=True)

    client.force_login(admin_user)
    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    assert b"Other Session" not in response.content


def test_report_view_error_alert(client):
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    client.force_login(admin_user)

    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(url, {"start": "not-a-date"})
    assert response.status_code == 200
    assert b"Not a valid" in response.content


def test_report_filter_form_echoes_iso_dates(client):
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    client.force_login(admin_user)

    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    html = client.get(url).content.decode()
    assert 'value="None"' not in html

    html = client.get(url, {"start": "2026-01-05", "end": "2026-02-01"}).content.decode()
    assert 'value="2026-01-05"' in html
    assert 'value="2026-02-01"' in html
    assert 'value="None"' not in html

    html = client.get(url, {"start": "bad"}).content.decode()
    assert 'value="bad"' in html
    assert 'value="None"' not in html


# ---------------------------------------------------------------------------
# P8: CSV export
# ---------------------------------------------------------------------------


def test_csv_columns_and_rows(client):
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    player_user = _make_user("player@test.com")
    player_mem = _make_membership(player_user, club)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)

    char_a = _make_character("Char A", club, player_mem)
    char_b = _make_character("Char B", club, player_mem)
    session = _make_session(club, "Session 1", timezone.now())
    _make_attendance(session, char_a, played=True)
    _make_attendance(session, char_b, played=True)

    client.force_login(admin_user)
    url = reverse("play_sessions:report_csv", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    content = response.content.decode("utf-8")
    lines = content.strip().splitlines()
    assert lines[0] == "kind,name,player,sessions"
    kinds = {line.split(",")[0] for line in lines[1:]}
    assert "character" in kinds
    assert "player" in kinds


def test_csv_respects_filter(client):
    club = _make_club("America/New_York")
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    player_user = _make_user("player@test.com")
    player_mem = _make_membership(player_user, club)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)
    char = _make_character("Char", club, player_mem)

    session = _make_session(club, "Session", datetime(2024, 3, 11, 3, 30, tzinfo=UTC))
    _make_attendance(session, char, played=True)

    client.force_login(admin_user)
    url = reverse("play_sessions:report_csv", kwargs={"club_slug": club.slug})
    response = client.get(url, {"start": "2024-03-10", "end": "2024-03-10"})
    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "Char" in content


def test_csv_bad_date_400(client):
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    client.force_login(admin_user)

    url = reverse("play_sessions:report_csv", kwargs={"club_slug": club.slug})
    response = client.get(url, {"start": "bad"})
    assert response.status_code == 400


def test_csv_formula_injection_escaped(client):
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    player_user = _make_user("player@test.com")
    player_mem = _make_membership(player_user, club)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)

    char = _make_character("=EVIL", club, player_mem)
    session = _make_session(club, "Session", timezone.now())
    _make_attendance(session, char, played=True)

    client.force_login(admin_user)
    url = reverse("play_sessions:report_csv", kwargs={"club_slug": club.slug})
    response = client.get(url)
    content = response.content.decode("utf-8")
    assert "'=EVIL" in content


# ---------------------------------------------------------------------------
# P7: sheet history
# ---------------------------------------------------------------------------


def test_sheet_history_owner_gm_admin_same_rows(client):
    club = _make_club()
    owner_user = _make_user("owner@test.com")
    owner_mem = _make_membership(owner_user, club)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    char = _make_character("Char", club, owner_mem)
    gm_user2 = _make_user("gm2@test.com")
    _make_membership(gm_user2, club, is_gm=True)
    session = _make_session(club, "Session 1", timezone.now())
    _make_attendance(session, char, played=True)

    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": char.pk})

    for user in (owner_user, gm_user, admin_user):
        client.force_login(user)
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "Session 1" in content
        assert "Attendance history" in content


def test_sheet_history_private_fields_absent(client):
    club = _make_club()
    owner_user = _make_user("owner@test.com")
    owner_mem = _make_membership(owner_user, club)
    _make_membership(_make_user("admin@test.com"), club, is_admin=True)
    char = _make_character("Char", club, owner_mem)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)
    session = _make_session(
        club,
        "Session",
        timezone.now(),
        location="The Tavern",
        notes="Player notes",
        recap="We fought dragons",
        gm_notes="Secret GM notes",
    )
    _make_attendance(session, char, played=True)

    client.force_login(owner_user)
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": char.pk})
    response = client.get(url)
    content = response.content.decode()
    assert "The Tavern" not in content
    assert "Player notes" not in content
    assert "We fought dragons" not in content
    assert "Secret GM notes" not in content


def test_sheet_history_newest_first(client):
    club = _make_club()
    owner_user = _make_user("owner@test.com")
    owner_mem = _make_membership(owner_user, club)
    char = _make_character("Char", club, owner_mem)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)

    s1 = _make_session(club, "Old", timezone.now() - timedelta(days=2))
    s2 = _make_session(club, "New", timezone.now() - timedelta(days=1))
    _make_attendance(s1, char, played=True)
    _make_attendance(s2, char, played=True)

    client.force_login(owner_user)
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": char.pk})
    response = client.get(url)
    content = strip_tokens(response)
    new_pos = content.index("New")
    old_pos = content.index("Old")
    assert new_pos < old_pos


def test_sheet_history_empty_state(client):
    club = _make_club()
    owner_user = _make_user("owner@test.com")
    owner_mem = _make_membership(owner_user, club)
    char = _make_character("Char", club, owner_mem)

    client.force_login(owner_user)
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": char.pk})
    response = client.get(url)
    content = response.content.decode()
    assert "No sessions played yet" in content


def test_sheet_history_no_print_wrapper(client):
    club = _make_club()
    owner_user = _make_user("owner@test.com")
    owner_mem = _make_membership(owner_user, club)
    char = _make_character("Char", club, owner_mem)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)
    session = _make_session(club, "Session", timezone.now())
    _make_attendance(session, char, played=True)

    client.force_login(owner_user)
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": char.pk})
    response = client.get(url)
    content = response.content.decode()
    assert "no-print" in content
    assert 'data-sheet-section="attendance_history"' in content


def test_sheet_history_total_cap(client):
    club = _make_club()
    owner_user = _make_user("owner@test.com")
    owner_mem = _make_membership(owner_user, club)
    char = _make_character("Char", club, owner_mem)
    gm_user = _make_user("gm@test.com")
    _make_membership(gm_user, club, is_gm=True)

    for i in range(55):
        s = _make_session(club, f"Session {i}", timezone.now() - timedelta(days=i))
        _make_attendance(s, char, played=True)

    rows, total = sheet_history(char)
    assert total == 55
    assert len(rows) == 50


# ---------------------------------------------------------------------------
# P8: navigation
# ---------------------------------------------------------------------------


def test_nav_admin_sees_report_link(client):
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    client.force_login(admin_user)

    response = client.get(reverse("club_home", kwargs={"club_slug": club.slug}), follow=True)
    assert response.status_code == 200
    report_url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    assert report_url in response.content.decode()


def test_nav_player_no_report(client):
    club = _make_club()
    player_user = _make_user("player@test.com")
    _make_membership(player_user, club)
    client.force_login(player_user)

    response = client.get(reverse("club_home", kwargs={"club_slug": club.slug}), follow=True)
    assert response.status_code == 200
    report_url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    assert report_url not in response.content.decode()


@pytest.mark.story("U483")
@pytest.mark.parametrize("prefix", ["\t", "\r"])
def test_csv_tab_and_return_guarded(client, prefix):
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    player_mem = _make_membership(_make_user("player@test.com"), club)
    char = _make_character(f"{prefix}cmd", club, player_mem)
    session = _make_session(club, "Session", timezone.now())
    _make_attendance(session, char, played=True)

    client.force_login(admin_user)
    url = reverse("play_sessions:report_csv", kwargs={"club_slug": club.slug})
    content = client.get(url).content.decode("utf-8")
    assert f"'{prefix}cmd" in content


# ---------------------------------------------------------------------------
# U658: attendance report features
# ---------------------------------------------------------------------------


@pytest.mark.story("U658")
def test_labels_are_visible(client):
    """The From and To labels should be visible (no visually-hidden class)."""
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    _make_membership(admin_user, club, is_admin=True)
    client.force_login(admin_user)

    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200

    content = response.content.decode("utf-8")
    assert '<label class="form-label" for="report-start">From</label>' in content
    assert '<label class="form-label" for="report-end">To</label>' in content


@pytest.mark.story("U658")
def test_zero_row_for_character_with_no_attendance(client):
    """A character who never played should have a row with 0 sessions."""
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    admin_mem = _make_membership(admin_user, club, is_admin=True)
    client.force_login(admin_user)

    # Create a character with no sessions
    _make_character("Lonely", club, admin_mem)

    # Page shows a zero row with the character name and 0 in the sessions column
    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    page = response.content.decode("utf-8")
    # Check for the table row markup: character name and 0 sessions
    assert "<td>Lonely</td>" in page
    assert '<td class="num">0</td>' in page

    # report_rows returns zero sessions
    characters, _ = report_rows(club, None, None)
    lonely_row = next((r for r in characters if r["name"] == "Lonely"), None)
    assert lonely_row is not None
    assert lonely_row["sessions"] == 0

    # CSV has exact row
    csv_url = reverse("play_sessions:report_csv", kwargs={"club_slug": club.slug})
    response = client.get(csv_url)
    assert response.status_code == 200
    csv = response.content.decode("utf-8")
    lonely_line = next(
        (line for line in csv.strip().splitlines() if line.startswith("character,Lonely,")), None
    )
    assert lonely_line is not None
    assert lonely_line == "character,Lonely,admin@test.com,0"


@pytest.mark.story("U658")
def test_character_sorting_by_sessions_and_name(client):
    """Characters with more sessions should appear before those with fewer,
    and ties are sorted by name case-insensitively."""
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    admin_mem = _make_membership(admin_user, club, is_admin=True)
    client.force_login(admin_user)

    # Characters with sessions: Alpha plays 2, Beta plays 1
    char_a = _make_character("Alpha", club, admin_mem)
    char_b = _make_character("Beta", club, admin_mem)
    session_a = _make_session(club, "Session A", timezone.now())
    session_b = _make_session(club, "Session B", timezone.now())
    _make_attendance(session_a, char_a, played=True)
    _make_attendance(session_b, char_a, played=True)  # 2 sessions for Alpha
    _make_attendance(session_a, char_b, played=True)  # 1 session for Beta

    # Character with zero sessions
    _make_character("Zero", club, admin_mem)

    characters, _ = report_rows(club, None, None)

    # Extract names and session counts
    names_and_counts = [(r["name"], r["sessions"]) for r in characters]
    # Expected order: Alpha (2), Beta (1), Zero (0)
    expected = [("Alpha", 2), ("Beta", 1), ("Zero", 0)]
    assert names_and_counts == expected


@pytest.mark.story("U658")
def test_archived_character_exclusion_and_inclusion(client):
    """Archived characters are excluded if they have no sessions in range,
    but included if they have sessions in range."""
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    admin_mem = _make_membership(admin_user, club, is_admin=True)
    client.force_login(admin_user)

    # Create two characters: one active, one archived
    active_char = _make_character("Active", club, admin_mem)
    archived_char = _make_character("Archived", club, admin_mem)

    # Archive the archived character
    archived_char.archived_at = timezone.now()
    archived_char.save()

    # Sessions in range: Active plays once, Archived plays once (in range)
    session_in_range = _make_session(
        club, "In Range Session", datetime(2024, 6, 15, 12, 0, tzinfo=UTC)
    )
    _make_attendance(session_in_range, active_char, played=True)
    _make_attendance(session_in_range, archived_char, played=True)

    # Archived character also has an old session outside the range
    old_session = _make_session(club, "Old Session", datetime(2023, 6, 15, 12, 0, tzinfo=UTC))
    _make_attendance(old_session, archived_char, played=True)

    # With a date range of 2024, both appear: Active has play in range,
    # Archived also has play in range (the 2024 session)
    start_date = date(2024, 1, 1)
    end_date = date(2024, 12, 31)
    characters, _ = report_rows(club, start_date, end_date)

    active_row = next((r for r in characters if r["name"] == "Active"), None)
    archived_row = next((r for r in characters if r["name"] == "Archived"), None)

    assert active_row is not None
    assert active_row["sessions"] == 1
    assert archived_row is not None
    assert archived_row["sessions"] == 1


@pytest.mark.story("U658")
def test_archived_character_no_play_in_range(client):
    """Archived characters with no sessions in range should be excluded."""
    club = _make_club()
    admin_user = _make_user("admin@test.com")
    admin_mem = _make_membership(admin_user, club, is_admin=True)
    client.force_login(admin_user)

    # Create an archived character with no sessions in range
    archived_char = _make_character("Archived No Play", club, admin_mem)
    archived_char.archived_at = timezone.now()
    archived_char.save()

    # Create a session for Active character (in range)
    active_char = _make_character("Active", club, admin_mem)
    session_in_range = _make_session(
        club, "In Range Session", datetime(2024, 6, 15, 12, 0, tzinfo=UTC)
    )
    _make_attendance(session_in_range, active_char, played=True)

    # With a date range of 2024, Active appears but Archived No Play is excluded
    start_date = date(2024, 1, 1)
    end_date = date(2024, 12, 31)
    characters, _ = report_rows(club, start_date, end_date)

    active_row = next((r for r in characters if r["name"] == "Active"), None)
    archived_no_play_row = next((r for r in characters if r["name"] == "Archived No Play"), None)

    assert active_row is not None
    assert active_row["sessions"] == 1
    assert archived_no_play_row is None

    # Page HTML should not contain the archived character
    url = reverse("play_sessions:report", kwargs={"club_slug": club.slug})
    response = client.get(url, {"start": "2024-01-01", "end": "2024-12-31"})
    assert response.status_code == 200
    page = response.content.decode("utf-8")
    assert "Archived No Play" not in page

    # CSV should not contain the archived character
    csv_url = reverse("play_sessions:report_csv", kwargs={"club_slug": club.slug})
    response = client.get(csv_url, {"start": "2024-01-01", "end": "2024-12-31"})
    assert response.status_code == 200
    csv = response.content.decode("utf-8")
    assert "Archived No Play" not in csv
