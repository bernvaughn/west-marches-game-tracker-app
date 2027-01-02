"""The club's time zone is chosen, not defaulted (U1045)."""

import pytest
from django.urls import reverse

from accounts.models import Club, Membership

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1045")]


def _new_post(zone):
    return {
        "name": "Zone Club",
        "slug": "",
        "admin_email": "zoneadmin@example.com",
        "admin_display_name": "Zone Admin",
        "timezone": zone,
    }


def _home(club):
    return reverse("club_home", args=[club.slug])


def _dismiss(club):
    return reverse("accounts:dismiss_home_notice", args=[club.slug, "timezone"])


def test_blank_zone_creates_no_club(site_admin, login):
    c = login(site_admin)
    r = c.post(reverse("site_club_new"), _new_post(""))
    assert r.status_code == 200
    assert "Choose the club&#x27;s time zone." in r.content.decode() or (
        "Choose the club's time zone." in r.content.decode()
    )
    assert not Club.objects.filter(slug="zone-club").exists()


def test_explicit_utc_still_saves(site_admin, login):
    login(site_admin).post(reverse("site_club_new"), _new_post("UTC"))
    assert Club.objects.get(slug="zone-club").timezone == "UTC"


def test_admin_home_has_hidden_notice(club, club_admin, login):
    club.timezone = "America/New_York"
    club.save()
    body = login(club_admin).get(_home(club)).content.decode()
    assert 'id="timezone-notice"' in body
    assert 'data-club-zone="America/New_York"' in body
    assert "hidden" in body.split('id="timezone-notice"')[1].split(">")[0]


def test_gm_and_player_get_no_notice(club, game_master, player, login):
    assert b"timezone-notice" not in login(game_master).get(_home(club)).content
    assert b"timezone-notice" not in login(player).get(_home(club)).content


@pytest.mark.parametrize("target", ["settings", "home"])
def test_dismiss_removes_notice(club, club_admin, login, target):
    c = login(club_admin)
    nxt = (
        reverse("accounts:club_settings", args=[club.slug]) if target == "settings" else _home(club)
    )
    r = c.post(_dismiss(club), {"next": nxt})
    assert r.status_code == 302
    assert r["Location"] == nxt
    assert Membership.objects.get(user=club_admin).timezone_notice_done_at is not None
    assert b"timezone-notice" not in c.get(_home(club)).content


def test_session_form_names_club_clock(club, game_master, login):
    club.timezone = "America/New_York"
    club.save()
    r = login(game_master).get(reverse("play_sessions:session_create", args=[club.slug]))
    html = r.content.decode()
    assert "Times are in America/New_York." in html
    assert html.count("America/New_York") == 1


@pytest.mark.browser
def test_browser_zone_preselect_and_notice(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    from accounts.models import User

    admin = User.objects.create_superuser("s@example.com", password="pw", display_name="S")
    club = Club.objects.create(name="C", slug="c", timezone="America/New_York")
    owner = User.objects.create_user(email="o@example.com", password="pw", display_name="O")
    Membership.objects.create(user=owner, club=club, is_club_admin=True)
    from django.test.client import Client

    sessions = {}
    for user in (admin, owner):
        cl = Client()
        cl.force_login(user)
        sessions[user.pk] = cl.cookies["sessionid"].value

    def visit(zone, user, path):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(timezone_id=zone)
            ctx.add_cookies(
                [{"name": "sessionid", "value": sessions[user.pk], "url": live_server.url}]
            )
            page = ctx.new_page()
            page.goto(f"{live_server.url}{path}")
            page.wait_for_load_state("networkidle")
            value = page.locator("select[name=timezone]").evaluate_all(
                "e => e.length ? e[0].value : null"
            )
            visible = page.locator("#timezone-notice").is_visible()
            browser.close()
            return value, visible

    value, _ = visit("Asia/Tokyo", admin, reverse("site_club_new"))
    assert value == "Asia/Tokyo"
    assert visit("Asia/Tokyo", owner, "/c/c/")[1] is True
    assert visit("America/New_York", owner, "/c/c/")[1] is False
