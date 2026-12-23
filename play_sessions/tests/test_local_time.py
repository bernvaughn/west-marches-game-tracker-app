"""Session times in the reader's own time zone (U559)."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from django.template import Context, Template
from django.template.loader import render_to_string
from django.test.client import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions.models import PlaySession
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U559")]


def _club(timezone_name="America/New_York", slug="club", name="Club"):
    return Club.objects.create(name=name, slug=slug, timezone=timezone_name)


def _member(club, email, name, **flags):
    user = User.objects.create_user(email=email, password="pass12345678", display_name=name)
    Membership.objects.create(user=user, club=club, **flags)
    return user


def _session(club, starts_at, title="Session"):
    return PlaySession.objects.create(club=club, title=title, starts_at=starts_at)


def _render(template_string, **context):
    return Template("{% load play_sessions_tags %}" + template_string).render(Context(context))


# --- Filter ----------------------------------------------------------------


def test_session_time_html_winter_est():
    club = _club()
    moment = datetime(2027, 1, 16, 0, 0, tzinfo=UTC)  # 2027-01-15 19:00 EST
    out = _render("{{ m|session_time_html:c }}", m=moment, c=club)
    expected = (
        '<time datetime="2027-01-16T00:00:00Z" data-club-zone="America/New_York">7:00 PM EST</time>'
    )
    assert out == expected


def test_session_time_html_summer_edt():
    club = _club()
    moment = datetime(2027, 7, 16, 4, 0, tzinfo=UTC)  # 2027-07-16 00:00 EDT
    out = _render("{{ m|session_time_html:c }}", m=moment, c=club)
    expected = (
        '<time datetime="2027-07-16T04:00:00Z" data-club-zone="America/New_York">'
        "12:00 AM EDT</time>"
    )
    assert out == expected


def test_session_time_html_naive_is_utc():
    club = _club()
    moment = datetime(2027, 1, 16, 0, 0)  # naive: treated as UTC -> 19:00 EST
    out = _render("{{ m|session_time_html:c }}", m=moment, c=club)
    expected = (
        '<time datetime="2027-01-16T00:00:00Z" data-club-zone="America/New_York">7:00 PM EST</time>'
    )
    assert out == expected


def test_session_time_html_bad_zone_falls_back_to_settings():
    club = _club(timezone_name="Not/AZone")
    moment = datetime(2027, 1, 16, 0, 0, tzinfo=UTC)
    out = _render("{{ m|session_time_html:c }}", m=moment, c=club)
    expected = '<time datetime="2027-01-16T00:00:00Z" data-club-zone="UTC">12:00 AM UTC</time>'
    assert out == expected


def test_session_time_stays_plain_text():
    club = _club()
    moment = datetime(2027, 1, 16, 0, 0, tzinfo=UTC)
    out = _render("{{ m|session_time:c }}", m=moment, c=club)
    assert "<time" not in out
    assert out == "7:00 PM EST"


def test_mail_reminder_keeps_plain_time():
    club = _club()
    moment = datetime(2027, 1, 16, 0, 0, tzinfo=UTC)  # 19:00 EST
    content = render_to_string(
        "mail/session_reminder.txt",
        {
            "session": SimpleNamespace(title="The Goblin Caves"),
            "local_start": moment,
            "local_end": None,
            "club": club,
            "days": 1,
            "extra_text": "",
            "footer_lines": [],
        },
    )
    assert "7:00 PM EST" in content
    assert "<time" not in content


# --- Pages -----------------------------------------------------------------


def _player_client(club, email, name):
    user = _member(club, email, name)
    client = Client()
    client.force_login(user)
    return client


def test_session_detail_shows_club_zone():
    club = _club(slug="detail-club")
    client = _player_client(club, "alice@example.com", "Alice")
    session = _session(club, datetime(2027, 3, 20, 18, 0, tzinfo=UTC), title="The Game")
    url = reverse("play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk})
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert 'data-club-zone="America/New_York"' in content
    assert "local_time.js" in content


def test_calendar_shows_club_zone():
    club = _club(slug="cal-club")
    client = _player_client(club, "bob@example.com", "Bob")
    _session(club, datetime(2027, 6, 15, 18, 0, tzinfo=UTC), title="The Game")
    url = reverse("play_sessions:calendar", kwargs={"club_slug": club.slug}) + "?month=2027-06"
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert 'data-club-zone="America/New_York"' in content
    assert "local_time.js" in content


def test_dashboard_shows_club_zone():
    club = _club(slug="dash-club")
    user = _member(club, "carol@example.com", "Carol")
    membership = Membership.objects.get(user=user, club=club)
    Character.objects.create(club=club, owner=membership, name="Aria")
    _session(club, timezone.now() + timedelta(days=7), title="The Game")
    client = Client()
    client.force_login(user)
    url = reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert 'data-club-zone="America/New_York"' in content
    assert "local_time.js" in content


# --- Browser ---------------------------------------------------------------


def _demo_session_id():
    client = Client()
    client.force_login(User.objects.get(email="alice@example.com"))
    return client.cookies["sessionid"].value


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_local_time_in_readers_zone(transactional_db, live_server, width):
    from django.core.management import call_command
    from playwright.sync_api import sync_playwright

    call_command("seed_demo", verbosity=0)
    club = Club.objects.get(slug="demo")
    club.timezone = "America/New_York"
    club.save()
    # Get the session cookie before Playwright starts its event loop on this
    # thread: Django blocks sync DB access once an async loop is running.
    session_id = _demo_session_id()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": width, "height": 800}, timezone_id="Asia/Tokyo"
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            for url in ("/c/demo/sessions/", "/c/demo/accounts/dashboard/"):
                page.goto(f"{live_server.url}{url}")
                page.wait_for_load_state("networkidle")
                assert page.locator("text=your time").count() >= 1, f"no local time on {url}"
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_no_local_time_in_clubs_zone(transactional_db, live_server, width):
    from django.core.management import call_command
    from playwright.sync_api import sync_playwright

    call_command("seed_demo", verbosity=0)
    club = Club.objects.get(slug="demo")
    club.timezone = "America/New_York"
    club.save()
    session_id = _demo_session_id()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": width, "height": 800}, timezone_id="America/New_York"
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/demo/sessions/")
            page.wait_for_load_state("networkidle")
            assert page.locator(".local-time").count() == 0
            assert page.locator("text=your time").count() == 0
        finally:
            browser.close()


def _calendar_widths(live_server, session_id, zone, width=390):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800}, timezone_id=zone)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/demo/sessions/")
            page.wait_for_load_state("networkidle")
            zone_line = page.locator("text=Times are in America/New_York.").first.is_visible()
            tagged = page.locator("time[data-club-zone]:visible")
            n_tagged = tagged.count()
            n_local = page.locator(".local-time:visible").count()
            scroll = page.evaluate("document.documentElement.scrollWidth")
            return zone_line, n_tagged, n_local, scroll
        finally:
            browser.close()


@pytest.mark.story("U991")
@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_calendar_zone_line_and_your_time(transactional_db, live_server, width):
    from django.core.management import call_command

    call_command("seed_demo", verbosity=0)
    club = Club.objects.get(slug="demo")
    club.timezone = "America/New_York"
    club.save()
    session_id = _demo_session_id()
    zone_line, n_tagged, n_local, scroll = _calendar_widths(
        live_server, session_id, "Asia/Tokyo", width
    )
    assert zone_line
    assert n_tagged >= 1
    assert n_local >= 1
    assert scroll <= width


@pytest.mark.story("U991")
@pytest.mark.browser
def test_calendar_no_sideways_scroll_in_either_zone(transactional_db, live_server):
    from django.core.management import call_command

    call_command("seed_demo", verbosity=0)
    club = Club.objects.get(slug="demo")
    club.timezone = "America/New_York"
    club.save()
    session_id = _demo_session_id()
    for zone in ("America/New_York", "Asia/Tokyo"):
        _, _, _, scroll = _calendar_widths(live_server, session_id, zone)
        assert scroll <= 390, zone
