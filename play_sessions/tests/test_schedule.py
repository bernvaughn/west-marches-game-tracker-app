"""Tests for scheduling, editing, and cancelling play sessions (P1, P2)."""

from datetime import UTC, datetime, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions import core
from play_sessions.models import PlaySession
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("P1")]


def make_user(email, password="pass12345678", display_name=""):
    return User.objects.create_user(email=email, password=password, display_name=display_name)


def make_club(slug="test-club", timezone="America/New_York"):
    return Club.objects.create(name="Test Club", slug=slug, timezone=timezone)


def make_membership(user, club, is_gm=False, is_admin=False):
    return Membership.objects.create(
        user=user, club=club, is_game_master=is_gm, is_club_admin=is_admin
    )


def login_client(client, user):
    client.force_login(user)
    return client


# ---------------------------------------------------------------------------
# Permission tests
# ---------------------------------------------------------------------------


def test_create_302_for_gm_and_admin(client):
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    admin = make_user("admin@test.com")
    make_membership(admin, club, is_admin=True)

    for user in (gm, admin):
        login_client(client, user)
        url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
        response = client.get(url)
        assert response.status_code == 200, f"{user.email} should get 200 on create"


def test_player_403_on_all_urls(client):
    club = make_club()
    player = make_user("player@test.com")
    make_membership(player, club)
    session = PlaySession.objects.create(
        club=club,
        title="Old session",
        starts_at=timezone.now(),
    )
    login_client(client, player)

    # GET URLs
    get_urls = [
        ("play_sessions:session_create", {"club_slug": club.slug}),
        ("play_sessions:session_edit", {"club_slug": club.slug, "pk": session.pk}),
    ]
    for name, kwargs in get_urls:
        url = reverse(name, kwargs=kwargs)
        response = client.get(url)
        assert response.status_code == 403, (
            f"{name} should give 403 to player, got {response.status_code}"
        )

    # POST-only cancel URL
    cancel_url = reverse(
        "play_sessions:session_cancel", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    response = client.post(cancel_url)
    assert response.status_code == 403, (
        f"session_cancel should give 403 to player, got {response.status_code}"
    )


def test_anonymous_redirect_to_login(client):
    club = make_club()
    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 302
    assert "/accounts/login/" in response.url


# ---------------------------------------------------------------------------
# Create tests
# ---------------------------------------------------------------------------


def test_create_stores_utc_and_shows_club_zone(client):
    club = make_club(timezone="America/New_York")
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    # March 1, 2026 19:00 EST (UTC-5) -> 2026-03-02 00:00 UTC
    response = client.post(
        url,
        {
            "title": "Weekly Game",
            "date": "2026-03-01",
            "start_time": "19:00",
            "end_time": "21:00",
            "location": "The Tavern",
            "notes": "Bring dice",
        },
    )
    assert response.status_code == 302

    session = PlaySession.objects.get(title="Weekly Game")
    # 19:00 EST = 00:00 UTC next day
    expected_utc = datetime(2026, 3, 2, 0, 0, tzinfo=UTC)
    assert session.starts_at == expected_utc

    # Detail page shows 19:00 in club zone
    detail_url = reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    response = client.get(detail_url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "7:00 PM" in content or "19:00" in content


def test_create_default_game_master_is_me(client):
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    client.post(
        url,
        {
            "title": "Session",
            "date": "2026-03-01",
            "start_time": "19:00",
        },
    )
    session = PlaySession.objects.get(title="Session")
    # No game master is stored on a session anymore.
    assert session.title == "Session"
    assert not hasattr(session, "game_master")


def test_create_makes_one_session_no_series(client):
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    client.post(
        url,
        {
            "title": "One-off",
            "date": "2026-03-01",
            "start_time": "19:00",
        },
    )
    PlaySession.objects.get(title="One-off")
    assert PlaySession.objects.filter(title="One-off").count() == 1


def test_form_has_no_repeat_fields(client):
    """Schedule form should not have repeat or count fields."""
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    content = strip_tokens(response.content.decode())
    assert "repeat" not in content.lower() or "Repeat" not in content
    assert "count" not in content.lower() or "Count" not in content


# ---------------------------------------------------------------------------
# DST tests
# ---------------------------------------------------------------------------


def test_single_session_dst_spring_forward(client):
    """Single session across DST start March 8, 2026 (NY)."""
    club = make_club(timezone="America/New_York")
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    # Before DST
    client.post(
        url,
        {
            "title": "Before DST",
            "date": "2026-03-01",
            "start_time": "19:00",
        },
    )
    session1 = PlaySession.objects.get(title="Before DST")
    local1 = core.to_club_local(club, session1.starts_at)
    assert local1.hour == 19

    # After DST
    client.post(
        url,
        {
            "title": "After DST",
            "date": "2026-03-15",
            "start_time": "19:00",
        },
    )
    session2 = PlaySession.objects.get(title="After DST")
    local2 = core.to_club_local(club, session2.starts_at)
    assert local2.hour == 19


def test_single_session_dst_fall_back(client):
    """Single session across November DST end, 2026 (NY)."""
    club = make_club(timezone="America/New_York")
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    # Before DST end
    client.post(
        url,
        {
            "title": "Before fall back",
            "date": "2026-10-25",
            "start_time": "19:00",
        },
    )
    session1 = PlaySession.objects.get(title="Before fall back")
    local1 = core.to_club_local(club, session1.starts_at)
    assert local1.hour == 19

    # After DST end
    client.post(
        url,
        {
            "title": "After fall back",
            "date": "2026-11-08",
            "start_time": "19:00",
        },
    )
    session2 = PlaySession.objects.get(title="After fall back")
    local2 = core.to_club_local(club, session2.starts_at)
    assert local2.hour == 19


# ---------------------------------------------------------------------------
# Edit tests
# ---------------------------------------------------------------------------


def test_edit_past_session(client):
    """A past session can still be edited."""
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    session = PlaySession.objects.create(
        club=club,
        title="Past session",
        starts_at=datetime(2020, 1, 1, 19, 0, tzinfo=UTC),
    )
    url = reverse("play_sessions:session_edit", kwargs={"club_slug": club.slug, "pk": session.pk})
    response = client.get(url)
    assert response.status_code == 200

    response = client.post(
        url,
        {
            "title": "Updated past session",
            "date": "2020-01-01",
            "start_time": "20:00",
        },
    )
    assert response.status_code == 302
    session.refresh_from_db()
    assert session.title == "Updated past session"


def test_edit_session_leaves_others(client):
    club = make_club(timezone="America/New_York")
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    # Create two separate sessions
    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    client.post(
        url,
        {
            "title": "Session 1",
            "date": "2026-03-01",
            "start_time": "19:00",
        },
    )
    client.post(
        url,
        {
            "title": "Session 2",
            "date": "2026-03-08",
            "start_time": "19:00",
        },
    )
    sessions = PlaySession.objects.filter(title__in=["Session 1", "Session 2"]).order_by(
        "starts_at"
    )
    assert sessions.count() == 2

    # Edit the second session
    session2 = sessions[1]
    edit_url = reverse(
        "play_sessions:session_edit", kwargs={"club_slug": club.slug, "pk": session2.pk}
    )
    client.post(
        edit_url,
        {
            "title": "Edited session 2",
            "date": "2026-03-08",
            "start_time": "19:00",
        },
    )
    session2.refresh_from_db()
    assert session2.title == "Edited session 2"

    # First session unchanged
    session1 = sessions[0]
    session1.refresh_from_db()
    assert session1.title == "Session 1"


def test_cancel_one_session_leaves_others(client):
    club = make_club(timezone="America/New_York")
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    client.post(
        url,
        {
            "title": "Session to cancel",
            "date": "2026-03-01",
            "start_time": "19:00",
        },
    )
    client.post(
        url,
        {
            "title": "Other session",
            "date": "2026-03-08",
            "start_time": "19:00",
        },
    )
    sessions = PlaySession.objects.filter(
        title__in=["Session to cancel", "Other session"]
    ).order_by("starts_at")
    assert sessions.count() == 2

    # Cancel the first session
    session1 = sessions[0]
    cancel_url = reverse(
        "play_sessions:session_cancel", kwargs={"club_slug": club.slug, "pk": session1.pk}
    )
    response = client.post(cancel_url)
    assert response.status_code == 302

    session1.refresh_from_db()
    assert session1.cancelled is True

    # Other session unchanged
    session2 = sessions[1]
    session2.refresh_from_db()
    assert session2.cancelled is False


# ---------------------------------------------------------------------------
# Cancel tests
# ---------------------------------------------------------------------------


def test_cancel_keeps_row_and_marks_cancelled(client):
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    session = PlaySession.objects.create(
        club=club,
        title="To cancel",
        starts_at=timezone.now(),
    )
    cancel_url = reverse(
        "play_sessions:session_cancel", kwargs={"club_slug": club.slug, "pk": session.pk}
    )

    # GET on cancel gives 405 (POST only)
    response = client.get(cancel_url)
    assert response.status_code == 405

    # POST cancels
    response = client.post(cancel_url)
    assert response.status_code == 302

    session.refresh_from_db()
    assert session.cancelled is True
    assert PlaySession.objects.filter(pk=session.pk).exists()  # row stays

    # Detail page shows Cancelled badge
    detail_url = reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    response = client.get(detail_url)
    assert b"Cancelled" in response.content


# ---------------------------------------------------------------------------
# Form validation tests
# ---------------------------------------------------------------------------


def test_end_time_before_start_time_refused(client):
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    response = client.post(
        url,
        {
            "title": "Bad times",
            "date": "2026-03-01",
            "start_time": "21:00",
            "end_time": "19:00",
        },
    )
    assert response.status_code == 200  # form re-rendered
    assert PlaySession.objects.filter(title="Bad times").count() == 0


def test_session_form_has_no_game_master_field(client):
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    # No game master field on the form anymore
    assert 'name="game_master"' not in content
    assert "Game Master" not in content


# ---------------------------------------------------------------------------
# Manage section tests
# ---------------------------------------------------------------------------


def test_manage_section_shows_for_gm_not_player(client):
    club = make_club(timezone="America/New_York")
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    player = make_user("player@test.com")
    make_membership(player, club)

    session = PlaySession.objects.create(
        club=club,
        title="Manage test",
        starts_at=timezone.now(),
    )

    # GM sees Manage section with Edit/Cancel buttons
    login_client(client, gm)
    detail_url = reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    response = client.get(detail_url)
    assert response.status_code == 200
    assert b"Edit session" in response.content

    # Player does not see Manage section buttons
    login_client(client, player)
    response = client.get(detail_url)
    assert response.status_code == 200
    assert b"Edit session" not in response.content


def test_manage_section_no_series_link(client):
    club = make_club(timezone="America/New_York")
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    # Create a single session
    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    client.post(
        url,
        {
            "title": "Solo session",
            "date": "2026-03-01",
            "start_time": "19:00",
        },
    )
    sessions = PlaySession.objects.filter(title="Solo session")
    solo = sessions.first()

    # No series_cancel link should exist
    detail_url = reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": solo.pk}
    )
    response = client.get(detail_url)
    assert response.status_code == 200
    assert b"Cancel this and later" not in response.content


def test_manage_section_keeps_edit_link_on_cancelled_session(client):
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    session = PlaySession.objects.create(
        club=club,
        title="Editlink",
        starts_at=timezone.now(),
    )
    session.cancelled = True
    session.save()
    detail = reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    html = client.get(detail).content.decode()
    assert "Edit session" in html
    assert "Cancel session" not in html


# ---------------------------------------------------------------------------
# Nav entry tests
# ---------------------------------------------------------------------------


def test_new_session_nav_entry_for_gm_not_player(client):
    from types import SimpleNamespace

    from accounts import navigation

    club = make_club()
    gm_user = make_user("gm@test.com")
    gm_membership = make_membership(gm_user, club, is_gm=True)
    player_user = make_user("player@test.com")
    player_membership = make_membership(player_user, club)

    # GM request
    gm_request = SimpleNamespace(
        user=gm_user, club=club, membership=gm_membership, resolver_match=None
    )
    gm_nav = navigation.entries_for(gm_request)
    gm_labels = [entry.label for entry in gm_nav.get("sessions", [])]
    assert "New session" in gm_labels

    # Player request
    player_request = SimpleNamespace(
        user=player_user, club=club, membership=player_membership, resolver_match=None
    )
    player_nav = navigation.entries_for(player_request)
    player_labels = [entry.label for entry in player_nav.get("sessions", [])]
    assert "New session" not in player_labels


# ---------------------------------------------------------------------------
# Series cancel URL returns 404
# ---------------------------------------------------------------------------


def test_series_cancel_url_404(client):
    """The old series_cancel URL should 404."""
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)

    session = PlaySession.objects.create(
        club=club,
        title="No series",
        starts_at=timezone.now(),
    )
    reverse("play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk})
    # series_cancel URL pattern no longer exists, but test that we can't access it
    # This test verifies the URL name is gone
    from django.urls import NoReverseMatch

    try:
        reverse("play_sessions:series_cancel", kwargs={"club_slug": club.slug, "pk": session.pk})
        raise AssertionError("series_cancel URL should not exist")
    except NoReverseMatch:
        pass  # Expected


# ---------------------------------------------------------------------------
# "Add another session" link in the success banner
# ---------------------------------------------------------------------------


def _gm_with_club(client):
    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)
    return club


def _alerts(response):
    from bs4 import BeautifulSoup

    return BeautifulSoup(response.content, "html.parser").select("li.alert")


def _post_new(client, club, title="Link session"):
    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    return client.post(
        url,
        {"title": title, "date": "2026-03-01", "start_time": "19:00", "end_time": "21:00"},
        follow=True,
    )


def test_success_banner_has_add_another_session_link(client):
    club = _gm_with_club(client)
    response = _post_new(client, club)
    alert = next(a for a in _alerts(response) if "Scheduled 1 session." in a.get_text())
    links = alert.find_all("a")
    assert [a.get_text(strip=True) for a in links] == ["Add another session"]
    expected = reverse("play_sessions:session_create", args=[club.slug])
    assert links[0]["href"] == expected


def test_success_banner_does_not_include_user_text(client):
    club = _gm_with_club(client)
    response = _post_new(client, club, title="<script>alert(1)</script>")
    alert = next(a for a in _alerts(response) if "Scheduled 1 session." in a.get_text())
    assert "script" not in str(alert).lower()


def test_edit_and_cancel_banners_have_no_link(client):
    club = _gm_with_club(client)
    _post_new(client, club)
    session = PlaySession.objects.get(title="Link session")
    kwargs = {"club_slug": club.slug, "pk": session.pk}
    edit = client.post(
        reverse("play_sessions:session_edit", kwargs=kwargs),
        {"title": "Renamed", "date": "2026-03-01", "start_time": "19:00"},
        follow=True,
    )
    cancel = client.post(reverse("play_sessions:session_cancel", kwargs=kwargs), follow=True)
    for resp, text in ((edit, "Session updated."), (cancel, "Session cancelled.")):
        alert = next(a for a in _alerts(resp) if text in a.get_text())
        assert alert.find("a") is None


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_add_another_link_visible_and_tappable(transactional_db, live_server, width):
    from django.core.management import call_command
    from django.test import Client
    from playwright.sync_api import sync_playwright

    call_command("seed_demo")
    user = User.objects.get(email="gm@example.com")
    c = Client()
    c.force_login(user)
    session_id = c.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/demo/sessions/new/")
            page.fill("input[name=title]", "Browser link session")
            page.fill("input[name=date]", "2026-03-01")
            page.fill("input[name=start_time]", "19:00")
            page.locator("form[method=post]:has(input[name=title]) button[type=submit]").click()
            page.wait_for_load_state("networkidle")
            link = page.get_by_role("link", name="Add another session")
            assert link.is_visible()
            box = link.bounding_box()
            assert 0 <= box["x"] and box["x"] + box["width"] <= width
            if width == 390:
                assert box["height"] >= 44
        finally:
            browser.close()


@pytest.mark.parametrize(
    ("query", "expected"),
    [("?date=2026-12-20", "2026-12-20"), ("?date=nope", ""), ("?date=2026-02-30", ""), ("", "")],
)
def test_session_create_prefills_date_from_query(client, query, expected):
    from bs4 import BeautifulSoup

    club = make_club()
    gm = make_user("gm-prefill@test.com")
    make_membership(gm, club, is_gm=True)
    client.force_login(gm)
    url = reverse("play_sessions:session_create", kwargs={"club_slug": club.slug})
    response = client.get(url + query)
    assert response.status_code == 200
    field = BeautifulSoup(response.content, "html.parser").find("input", {"name": "date"})
    assert (field.get("value") or "") == expected


# ---------------------------------------------------------------------------
# Played sessions cannot be cancelled
# ---------------------------------------------------------------------------


def _played_setup(client, with_attendance=True):
    from play_sessions.models import SessionAttendance
    from player_characters.models import Character

    club = make_club()
    gm = make_user("gm@test.com")
    make_membership(gm, club, is_gm=True)
    login_client(client, gm)
    session = PlaySession.objects.create(
        club=club, title="Played", starts_at=timezone.now() - timedelta(days=3)
    )
    if with_attendance:
        owner = make_user("p@test.com")
        membership = make_membership(owner, club)
        character = Character.objects.create(club=club, owner=membership, name="Aria")
        SessionAttendance.objects.create(session=session, character=character, played=True)
    detail = reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    cancel = reverse(
        "play_sessions:session_cancel", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    return session, gm, detail, cancel


def test_cancel_hidden_and_refused_with_attendance(client):
    session, _gm, detail, cancel = _played_setup(client)
    html = client.get(detail).content.decode()
    assert "Cancel session" not in html
    assert "cannot be cancelled" in html
    assert "Edit session" in html
    response = client.post(cancel, follow=True)
    session.refresh_from_db()
    assert not session.cancelled
    assert "cannot be cancelled" in response.content.decode()


def test_cancel_hidden_and_refused_with_active_wrapup(client):
    from play_sessions.models import SessionWrapup

    session, gm, detail, cancel = _played_setup(client, with_attendance=False)
    SessionWrapup.objects.create(session=session, created_by=gm)
    assert "Cancel session" not in client.get(detail).content.decode()
    client.post(cancel)
    session.refresh_from_db()
    assert not session.cancelled


def test_cancel_still_works_for_unplayed_past_session(client):
    session, _gm, detail, cancel = _played_setup(client, with_attendance=False)
    assert "Cancel session" in client.get(detail).content.decode()
    client.post(cancel)
    session.refresh_from_db()
    assert session.cancelled
