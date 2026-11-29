"""Tests for back links and date format on session pages (P1)."""

from datetime import UTC

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions.models import PlaySession

pytestmark = [pytest.mark.django_db, pytest.mark.story("P1")]


@pytest.fixture
def gm_client_with_club():
    """Create a club, GM user, and logged-in client."""
    club = Club.objects.create(name="Test Club", slug="test-club", timezone="America/New_York")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)

    from django.test import Client

    client = Client()
    client.force_login(gm_user)
    return client, club, gm_membership


def test_new_session_page_has_back_link_and_cancel(gm_client_with_club):
    """New session page shows 'Back to Sessions' link and Cancel button."""
    client, club, gm_membership = gm_client_with_club
    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    response = client.get(url)

    assert response.status_code == 200
    content = response.content.decode()

    # Check back link exists with correct URL and label
    calendar_url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    assert f'href="{calendar_url}"' in content
    assert "Back to Sessions" in content
    assert "wm-back-link" in content

    # Check Cancel button exists (form_layout.html includes it when cancel_url is set)
    assert f'href="{calendar_url}"' in content
    assert ">Cancel<" in content


def test_session_detail_has_back_link_and_short_date_format(gm_client_with_club):
    """Session detail page shows 'Back to Sessions' link and uses l, j M Y date format."""
    client, club, gm_membership = gm_client_with_club

    # Create a session on Nov 26, 2026 (Thursday) at 19:00 UTC
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.datetime(2026, 11, 26, 19, 0, tzinfo=UTC),
        game_master=gm_membership,
    )

    url = reverse("play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk})
    response = client.get(url)

    assert response.status_code == 200
    content = response.content.decode()

    # Check back link exists with correct URL and label
    calendar_url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug})
    assert f'href="{calendar_url}"' in content
    assert "Back to Sessions" in content
    assert "wm-back-link" in content

    # Check date format: "Thursday, 26 Nov 2026" (not "November")
    assert "Thursday, 26 Nov 2026" in content
    assert "Thursday, November 26, 2026" not in content


def test_dashboard_last_session_uses_short_date_format(gm_client_with_club):
    """Dashboard 'Last session' card uses l, j M Y date format."""
    from player_characters.models import Character

    client, club, gm_membership = gm_client_with_club

    # Create a player with character
    player_user = User.objects.create_user(email="player@test.com", password="pass12345678")
    player_membership = Membership.objects.create(user=player_user, club=club)
    character = Character.objects.create(name="Hero", club=club, owner=player_membership)

    # Create an ended session on Nov 26, 2026
    session = PlaySession.objects.create(
        club=club,
        title="Past Session",
        starts_at=timezone.datetime(2026, 11, 26, 19, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2026, 11, 26, 23, 0, tzinfo=UTC),
        game_master=gm_membership,
        recap="Session recap",
    )
    from play_sessions.models import SessionAttendance

    SessionAttendance.objects.create(session=session, character=character, played=True)

    # Login as player
    client.force_login(player_user)

    # Mock timezone.now to be after the session
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(timezone, "now", lambda: timezone.datetime(2026, 11, 27, 12, 0, tzinfo=UTC))
        url = reverse("accounts:player_dashboard", args=[club.slug])
        response = client.get(url)

    assert response.status_code == 200
    content = response.content.decode()

    # Check date format in dashboard card: "Thursday, 26 Nov 2026"
    assert "Thursday, 26 Nov 2026" in content
    assert "Thursday, November 26, 2026" not in content


def test_edit_session_page_has_back_link_to_detail(gm_client_with_club):
    """Edit session page shows 'Back to session' link pointing to detail page."""
    client, club, gm_membership = gm_client_with_club

    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.datetime(2026, 11, 26, 19, 0, tzinfo=UTC),
        game_master=gm_membership,
    )

    url = reverse("play_sessions:session_edit", kwargs={"club_slug": club.slug, "pk": session.pk})
    response = client.get(url)

    assert response.status_code == 200
    content = response.content.decode()

    # Check back link points to session detail, label is "Back to session"
    detail_url = reverse(
        "play_sessions:session_detail",
        kwargs={"club_slug": club.slug, "pk": session.pk},
    )
    assert f'href="{detail_url}"' in content
    assert "Back to session" in content
    assert "wm-back-link" in content
