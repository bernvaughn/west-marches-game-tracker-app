"""Tests for wrap-up downtime prefill and loot "Done" badge (P24)."""

import re
from datetime import UTC
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from ledger.models import LedgerEntry
from play_sessions.models import PlaySession, SessionAttendance
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("P24")]


def _make_club_and_users():
    club = Club.objects.create(name="Wrap Club", slug="wrap-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    player_user = User.objects.create_user(email="player@test.com", password="pass12345678")
    player = Membership.objects.create(user=player_user, club=club)
    return club, gm, player


# Use a fixed "now" for all tests: 2024-06-02 (day after session ended)
FIXED_NOW = timezone.datetime(2024, 6, 2, 12, 0, tzinfo=UTC)


def _session_detail_url(club_slug, pk):
    return reverse("play_sessions:session_detail", kwargs={"club_slug": club_slug, "pk": pk})


def _points_url(club_slug):
    return reverse("downtime:points_award", kwargs={"club_slug": club_slug})


@pytest.fixture
def wrapup_club_and_session():
    club, gm, player = _make_club_and_users()
    # Session ended within 14 days (ended 2024-06-01, now is 2024-06-02)
    session = PlaySession.objects.create(
        club=club,
        title="Ended Session",
        starts_at=timezone.datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    return club, gm, player, session


def _gm_session_page(client, gm, session):
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(session.club.slug, session.pk)
        return client.get(url)


def _not_done_link(content, text):
    pattern = r'Not done</span>\s*<a href="[^"]*" class="wm-wrapup__link ms-2">' + text
    return re.search(pattern, content) is not None


def _loot_link_done(content):
    """The loot row shows a Done badge plus the link (ms-2 spacing)."""
    return 'class="wm-wrapup__link ms-2">Award loot</a>' in content


def _loot_link_plain(content):
    """The loot row shows a Not done badge plus the link."""
    return _not_done_link(content, "Award loot")


def _points_link_plain(content):
    """The points row shows a Not done badge plus the link."""
    return _not_done_link(content, "Award downtime points")


# --- Downtime prefill -------------------------------------------------------


def test_downtime_link_prefills_played_characters(client, wrapup_club_and_session):
    club, gm, player, session = wrapup_club_and_session
    char_a = Character.objects.create(name="Hero", club=club, owner=player)
    char_b = Character.objects.create(name="Sidekick", club=club, owner=player)
    char_c = Character.objects.create(name="Tagalong", club=club, owner=player)
    SessionAttendance.objects.create(
        session=session, character=char_a, played=True, confirmed_by=gm.user
    )
    SessionAttendance.objects.create(
        session=session, character=char_b, played=True, confirmed_by=gm.user
    )
    SessionAttendance.objects.create(
        session=session, character=char_c, played=False, confirmed_by=gm.user
    )
    response = _gm_session_page(client, gm, session)
    content = response.content.decode()
    expected = f"?characters={char_a.pk},{char_b.pk}"
    assert expected in content
    # The character who did not play is not in the list
    assert f"characters={char_c.pk}" not in content


def test_downtime_link_prefill_end_to_end(client, wrapup_club_and_session):
    club, gm, player, session = wrapup_club_and_session
    char_a = Character.objects.create(name="Hero", club=club, owner=player)
    char_b = Character.objects.create(name="Sidekick", club=club, owner=player)
    SessionAttendance.objects.create(
        session=session, character=char_a, played=True, confirmed_by=gm.user
    )
    SessionAttendance.objects.create(
        session=session, character=char_b, played=True, confirmed_by=gm.user
    )
    response = _gm_session_page(client, gm, session)
    content = response.content.decode()
    expected = f"?characters={char_a.pk},{char_b.pk}"
    assert expected in content
    # Extract the full downtime link and follow it
    import re

    match = re.search(r'href="([^"]*\?characters=[^"]*)"', content)
    assert match is not None, "downtime link with ?characters= not found"
    link = match.group(1)
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        points_response = client.get(link)
    form = points_response.context["form"]
    assert form.initial["characters"] == [char_a.pk, char_b.pk]


def test_downtime_link_plain_when_no_attendance(client, wrapup_club_and_session):
    club, gm, player, session = wrapup_club_and_session
    response = _gm_session_page(client, gm, session)
    content = response.content.decode()
    # No query string on the downtime link
    assert "?characters" not in content
    assert _points_url(club.slug) in content


# --- Loot "Done" badge -----------------------------------------------------


def _session_day(session):
    from play_sessions.core import to_club_local

    return to_club_local(session.club, session.starts_at).date()


def _make_award_entry(session, character, date=None):
    date = date or _session_day(session)
    return LedgerEntry.objects.create(
        club=session.club,
        character=character,
        date=date,
        kind=LedgerEntry.Kind.AWARD,
        note="Loot",
        created_by=gm_user_for(session),
    )


def gm_user_for(session):
    return session.club.memberships.filter(is_game_master=True).first().user


def test_loot_badge_off_when_no_entry(client, wrapup_club_and_session):
    club, gm, player, session = wrapup_club_and_session
    Character.objects.create(name="Hero", club=club, owner=player)
    response = _gm_session_page(client, gm, session)
    content = response.content.decode()
    assert _loot_link_plain(content)


def test_loot_badge_on_when_award_entry_on_session_day(client, wrapup_club_and_session):
    club, gm, player, session = wrapup_club_and_session
    char = Character.objects.create(name="Hero", club=club, owner=player)
    SessionAttendance.objects.create(
        session=session, character=char, played=True, confirmed_by=gm.user
    )
    _make_award_entry(session, char)
    response = _gm_session_page(client, gm, session)
    content = response.content.decode()
    assert _loot_link_done(content)


def test_loot_badge_off_when_entry_for_non_played_character(client, wrapup_club_and_session):
    club, gm, player, session = wrapup_club_and_session
    played_char = Character.objects.create(name="Hero", club=club, owner=player)
    non_played_char = Character.objects.create(name="Absent", club=club, owner=player)
    SessionAttendance.objects.create(
        session=session, character=played_char, played=True, confirmed_by=gm.user
    )
    SessionAttendance.objects.create(
        session=session, character=non_played_char, played=False, confirmed_by=gm.user
    )
    _make_award_entry(session, non_played_char)
    response = _gm_session_page(client, gm, session)
    content = response.content.decode()
    assert _loot_link_plain(content)


def test_loot_badge_off_when_entry_on_other_day(client, wrapup_club_and_session):
    club, gm, player, session = wrapup_club_and_session
    char = Character.objects.create(name="Hero", club=club, owner=player)
    SessionAttendance.objects.create(
        session=session, character=char, played=True, confirmed_by=gm.user
    )
    _make_award_entry(session, char, date=_session_day(session) - timezone.timedelta(days=1))
    response = _gm_session_page(client, gm, session)
    content = response.content.decode()
    assert _loot_link_plain(content)


def test_loot_badge_on_when_club_local_day_differs(client):
    club = Club.objects.create(
        name="Auckland Club", slug="auckland-club", timezone="Pacific/Auckland"
    )
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    player_user = User.objects.create_user(email="player@test.com", password="pass12345678")
    player = Membership.objects.create(user=player_user, club=club)
    # Starts 2024-06-01 18:00 UTC = 2024-06-02 06:00 NZST
    session = PlaySession.objects.create(
        club=club,
        title="Ended Session",
        starts_at=timezone.datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    char = Character.objects.create(name="Hero", club=club, owner=player)
    SessionAttendance.objects.create(
        session=session, character=char, played=True, confirmed_by=gm.user
    )
    # Local day is 2024-06-02; an entry on that day earns the badge
    LedgerEntry.objects.create(
        club=club,
        character=char,
        date=timezone.datetime(2024, 6, 2, tzinfo=UTC).date(),
        kind=LedgerEntry.Kind.AWARD,
        note="Loot",
        created_by=gm_user,
    )
    client.force_login(gm.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    content = response.content.decode()
    assert _loot_link_done(content)


# --- Points row has no badge ------------------------------------------------


def test_points_row_not_done(client, wrapup_club_and_session):
    club, gm, player, session = wrapup_club_and_session
    char = Character.objects.create(name="Hero", club=club, owner=player)
    SessionAttendance.objects.create(
        session=session, character=char, played=True, confirmed_by=gm.user
    )
    _make_award_entry(session, char)
    response = _gm_session_page(client, gm, session)
    content = response.content.decode()
    # Loot shows Done, points row shows Not done with its link
    assert _loot_link_done(content)
    assert _points_link_plain(content)


# --- Visibility -------------------------------------------------------------


def test_wrapup_not_visible_to_player(client, wrapup_club_and_session):
    club, gm, player, session = wrapup_club_and_session
    client.force_login(player.user)
    with patch("django.utils.timezone.now", return_value=FIXED_NOW):
        url = _session_detail_url(club.slug, session.pk)
        response = client.get(url)
    assert response.status_code == 200
    assert b"Wrap up" not in response.content
