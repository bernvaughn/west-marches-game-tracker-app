"""Browser checks for the table roster at phone, tablet and laptop widths (``-m browser``)."""

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import PlaySession
from player_characters.models import Character

pytestmark = pytest.mark.browser

NAMES = ["Aria", "Bram", "Cora"]
DISPLAY = "sel => getComputedStyle(document.querySelector(sel)).display"
FITS = """() => {
  const s = document.querySelector('.wm-table-scroll');
  return s.scrollWidth <= s.clientWidth;
}"""
SMALL_TARGETS = """() => [...document.querySelectorAll(
    '.wm-roster .btn, .wm-roster input.form-control, .wm-roster summary')]
  .filter(e => e.offsetParent && e.getBoundingClientRect().height < 43.5)
  .map(e => e.outerHTML.slice(0, 80))"""
FONT_SIZES = """() => [...document.querySelectorAll('.wm-roster input.form-control')]
  .map(e => parseFloat(getComputedStyle(e).fontSize))"""


def _setup(club, game_master):
    session = PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())
    owner = Membership.objects.get(user=game_master, club=club)
    chars = [Character.objects.create(club=club, owner=owner, name=n) for n in NAMES]
    client = Client()
    client.force_login(game_master)
    url = reverse("play_tracker:roster", args=[club.slug, session.pk])
    url += "?" + "&".join(f"characters={c.pk}" for c in chars)
    return url, client.cookies["sessionid"].value


def _open(pw, live_server, url, session_id, width):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 900})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(live_server.url + url)
    page.wait_for_load_state("networkidle")
    return browser, page


@pytest.mark.story("U1026")
def test_cards_on_a_phone_and_tables_above(live_server, club, game_master, transactional_db):
    from playwright.sync_api import sync_playwright

    url, sid = _setup(club, game_master)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, url, sid, 390)
        try:
            assert page.evaluate(DISPLAY, ".wm-roster tbody tr") == "block"
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert page.evaluate(SMALL_TARGETS) == []
            fonts = page.evaluate(FONT_SIZES)
            assert fonts and min(fonts) >= 16
            for width in (768, 1024, 1280):
                page.set_viewport_size({"width": width, "height": 900})
                assert page.evaluate(DISPLAY, ".wm-roster") == "table"
                assert page.evaluate(FITS), width
        finally:
            browser.close()


def _saved(page):
    return page.expect_response(lambda r: r.url.split("?")[0].endswith("/save/") and r.ok)


@pytest.mark.story("U1027")
def test_tracking_saves_in_place_and_survives_a_reload(
    live_server, club, game_master, transactional_db
):
    from playwright.sync_api import sync_playwright

    url, sid = _setup(club, game_master)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, url, sid, 1280)
        try:
            page.evaluate("window.__marker = 1")
            for name, roll in {"Aria": "7", "Bram": "19", "Cora": "12"}.items():
                field = page.get_by_label(f"Initiative roll, {name}")
                field.fill(roll)
                with _saved(page):
                    field.press("Tab")
            page.get_by_role("link", name="Sort by initiative").click()
            names = page.locator("tbody tr").evaluate_all("rs => rs.map(r => r.dataset.name)")
            assert names[:3] == ["Bram", "Cora", "Aria"]
            hp = page.get_by_label("Current hit points, Bram")
            hp.fill("10")
            with _saved(page):
                hp.press("Tab")
            with _saved(page):
                page.get_by_role("button", name="Minus 1 hit point, Bram").click()
            assert page.get_by_label("Current hit points, Bram").input_value() == "9"
            row = page.locator("tbody tr").first
            row.locator("summary").click()
            with _saved(page):
                row.get_by_label("Poisoned").check()
            notes = page.get_by_label("Notes, Cora")
            notes.fill("Flying")
            with _saved(page):
                notes.press("Tab")
            assert page.evaluate("window.__marker") == 1
            page.reload()
            page.wait_for_load_state("networkidle")
            assert page.get_by_label("Initiative roll, Bram").input_value() == "19"
            assert page.get_by_label("Current hit points, Bram").input_value() == "9"
            assert page.get_by_label("Notes, Cora").input_value() == "Flying"
            assert "1 set" in page.locator("tbody tr summary").first.inner_text()
        finally:
            browser.close()
