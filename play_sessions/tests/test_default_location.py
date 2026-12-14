"""Tests for the club default session location (U319)."""

from datetime import date, time

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions.models import PlaySession, SessionSettings
from play_sessions.services import create_sessions

pytestmark = [pytest.mark.django_db, pytest.mark.story("U319")]


@pytest.fixture
def club():
    return Club.objects.create(name="Test Club", slug="test-club", timezone="America/New_York")


@pytest.fixture
def admin(club):
    user = User.objects.create_user(email="admin@test.com", password="pass12345678")
    return Membership.objects.create(user=user, club=club, is_club_admin=True)


def set_default(club, value):
    SessionSettings.objects.update_or_create(club=club, defaults={"default_location": value})


def post_data(**extra):
    data = {"title": "Game", "date": "2030-01-05", "start_time": "18:00"}
    data.update(extra)
    return data


def test_admin_saves_default_location(client, club, admin):
    client.force_login(admin.user)
    url = reverse("play_sessions:settings", kwargs={"club_slug": club.slug})
    response = client.post(url, {"award_points": "0", "default_location": "The Tavern"})
    assert response.status_code == 302
    assert SessionSettings.objects.get(club=club).default_location == "The Tavern"


def test_default_location_too_long_refused(client, club, admin):
    client.force_login(admin.user)
    url = reverse("play_sessions:settings", kwargs={"club_slug": club.slug})
    response = client.post(url, {"award_points": "0", "default_location": "x" * 201})
    assert response.status_code == 200
    assert not SessionSettings.objects.filter(club=club, default_location__startswith="x").exists()


def test_new_form_starts_with_default(client, club, admin):
    set_default(club, "The Tavern")
    client.force_login(admin.user)
    response = client.get(reverse("play_sessions:session_create", kwargs={"club_slug": club.slug}))
    assert 'value="The Tavern"' in response.content.decode()


def test_new_form_blank_without_default(client, club, admin):
    client.force_login(admin.user)
    response = client.get(reverse("play_sessions:session_create", kwargs={"club_slug": club.slug}))
    assert 'name="location"' in response.content.decode()
    assert 'value="The Tavern"' not in response.content.decode()
    assert not SessionSettings.objects.filter(club=club).exists()


def test_post_saves_cleared_and_changed_location(client, club, admin):
    set_default(club, "The Tavern")
    client.force_login(admin.user)
    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    client.post(url, post_data(title="Blank", location=""))
    client.post(url, post_data(title="Other", location="Elsewhere"))
    assert PlaySession.objects.get(title="Blank").location == ""
    assert PlaySession.objects.get(title="Other").location == "Elsewhere"


def test_edit_form_never_shows_default(client, club, admin):
    set_default(club, "The Tavern")
    session = PlaySession.objects.create(club=club, title="Old", starts_at=timezone.now())
    client.force_login(admin.user)
    url = reverse("play_sessions:session_edit", kwargs={"club_slug": club.slug, "pk": session.pk})
    assert 'value="The Tavern"' not in client.get(url).content.decode()
    client.post(url, post_data(title="Old", location=""))
    session.refresh_from_db()
    assert session.location == ""


def test_changing_setting_keeps_existing_sessions(client, club, admin):
    session = PlaySession.objects.create(
        club=club, title="Old", starts_at=timezone.now(), location="Home"
    )
    client.force_login(admin.user)
    url = reverse("play_sessions:settings", kwargs={"club_slug": club.slug})
    client.post(url, {"award_points": "0", "default_location": "The Tavern"})
    session.refresh_from_db()
    assert session.location == "Home"


def test_create_sessions_uses_default_only_without_location(club, admin):
    data = {"title": "G", "date": date(2030, 1, 5), "start_time": time(18, 0)}
    assert create_sessions(club, admin, data)[0].location == ""
    set_default(club, "The Tavern")
    assert create_sessions(club, admin, data)[0].location == "The Tavern"
    assert create_sessions(club, admin, {**data, "location": ""})[0].location == ""
