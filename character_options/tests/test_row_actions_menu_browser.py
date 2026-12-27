"""Option list rows on a phone and on a desktop."""

import re

import pytest
from django.urls import reverse

from character_options.models import CharacterClass, OptionFeature

pytestmark = [pytest.mark.browser, pytest.mark.django_db, pytest.mark.story("U1770")]


@pytest.fixture
def pages(live_server, club, club_admin):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    for i, name in enumerate(["Second Wind", "Action Surge", "Indomitable"]):
        OptionFeature.objects.create(
            club=club, name=name, character_class=fighter, level=1, sort_order=10 * (i + 1)
        )
    return {
        "features": live_server.url
        + reverse("character_options:feature_list", args=[club.slug, "classes", fighter.pk]),
        "classes": live_server.url + reverse("character_options:list", args=[club.slug, "classes"]),
    }


def _open(login, club_admin, url, width):
    from playwright.sync_api import sync_playwright

    session_id = login(club_admin).cookies["sessionid"].value
    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": width, "height": 800})
    page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
    page.route("**/todo-badges/**", lambda route: route.abort())
    page.goto(url)
    page.wait_for_load_state("networkidle")
    return pw, browser, page


def test_phone_row_has_one_menu_button(login, club_admin, pages):
    pw, browser, page = _open(login, club_admin, pages["features"], 375)
    try:
        rows = page.locator("tbody tr").filter(has_text=re.compile("Wind|Surge|Indomitable"))
        assert rows.count() == 3
        for i in range(3):
            row = rows.nth(i)
            assert row.locator(".wm-row-actions").is_hidden()
            toggle = row.locator(".wm-row-menu-toggle")
            box = toggle.bounding_box()
            assert box["width"] >= 44 and box["height"] >= 44
            link = row.locator("td a").first
            line = page.evaluate("() => parseFloat(getComputedStyle(document.body).lineHeight)")
            assert link.bounding_box()["height"] <= 2 * line + 4
        rows.first.locator(".wm-row-menu-toggle").click()
        menu = rows.first.locator(".dropdown-menu.show")
        for label in ("Edit", "Preview", "Move up", "Move down", "Archive", "Delete"):
            assert menu.get_by_text(label, exact=True).is_visible()
        menu.get_by_text("Move down", exact=True).click()
        page.wait_for_load_state("networkidle")
        names = page.locator("tbody tr td:first-child > a").all_inner_texts()
        assert names.index("Action Surge") < names.index("Second Wind")
    finally:
        browser.close()
        pw.stop()


@pytest.mark.parametrize("width", [320, 375, 414])
@pytest.mark.parametrize("which", ["features", "classes"])
def test_no_sideways_scroll(login, club_admin, pages, width, which):
    pw, browser, page = _open(login, club_admin, pages[which], width)
    try:
        assert page.evaluate(
            "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        )
        assert page.evaluate(
            "() => [...document.querySelectorAll('.wm-table-scroll')]"
            ".every(e => e.scrollWidth <= e.clientWidth)"
        )
    finally:
        browser.close()
        pw.stop()


def test_desktop_keeps_button_row(login, club_admin, pages):
    pw, browser, page = _open(login, club_admin, pages["features"], 1280)
    try:
        row = page.locator("tbody tr").first
        assert row.locator(".wm-row-actions").is_visible()
        assert row.locator(".wm-row-menu-toggle").is_hidden()
    finally:
        browser.close()
        pw.stop()
