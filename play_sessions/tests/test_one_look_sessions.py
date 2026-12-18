"""Session pages use the shared back link and empty state (One look E1)."""

from datetime import UTC

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions.models import PlaySession

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def setup():
    club = Club.objects.create(name="Look Club", slug="look-club", timezone="UTC")
    user = User.objects.create_user(email="admin@test.com", password="pass12345678")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    session = PlaySession.objects.create(
        club=club,
        title="Moon Hunt",
        starts_at=timezone.datetime(2030, 6, 15, 18, 0, tzinfo=UTC),
    )
    client = Client()
    client.force_login(user)
    return client, club, session


def _get(client, name, *args):
    response = client.get(reverse(f"play_sessions:{name}", args=args))
    assert response.status_code == 200
    return response.content.decode()


@pytest.mark.story("U639")
def test_back_links_use_shared_component(setup):
    client, club, session = setup
    calendar = reverse("play_sessions:calendar", args=[club.slug])
    detail = reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    board = reverse("play_sessions:rumour_board", args=[club.slug])
    cases = [
        (_get(client, "feed_reset_confirm", club.slug), calendar, "Back to Sessions"),
        (_get(client, "recap_edit", club.slug, session.pk), detail, "Back to Moon Hunt"),
        (_get(client, "attendance", club.slug, session.pk), detail, "Back to Moon Hunt"),
        (_get(client, "rumour_create", club.slug), board, "Back to rumour board"),
    ]
    for html, href, label in cases:
        assert 'class="wm-back-link no-print"' in html
        assert f'href="{href}"' in html
        assert f"<span>{label}</span>" in html


@pytest.mark.story("U660")
def test_attendance_empty_row_is_dashed_panel(setup):
    client, club, session = setup
    html = _get(client, "attendance", club.slug, session.pk)
    assert 'class="wm-data-empty"' in html
    assert 'colspan="5"' in html
    assert "alert-info" not in html
    session.starts_at = timezone.now() - timezone.timedelta(hours=1)
    session.save()
    html = _get(client, "attendance", club.slug, session.pk)
    assert 'colspan="6"' in html


@pytest.mark.story("U660")
def test_calendar_empty_is_compact_panel(setup):
    client, club, session = setup
    session.delete()
    html = _get(client, "calendar", club.slug)
    assert "wm-empty--compact" in html
    assert "No sessions are scheduled yet." in html


@pytest.mark.story("U660")
def test_session_pages_empty_lists_are_compact(setup):
    client, club, session = setup
    html = _get(client, "session_detail", club.slug, session.pk)
    assert "wm-empty--compact" in html
    assert "No recap yet." in html
