"""The items list is short on a phone: row limit, nothing removed (U904)."""

import re

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from playwright.sync_api import sync_playwright

from items.models import Item, ItemTag

pytestmark = pytest.mark.story("U904")

TBODY = '<tbody data-wm-phone-limit="15" data-wm-phone-noun="items">'


def make_items(club, n):
    return [Item.objects.create(club=club, name=f"Thing {i:03d}", value_cp=100) for i in range(n)]


def get(club, login, user):
    resp = login(user).get(reverse("items:index", args=[club.slug]))
    assert resp.status_code == 200
    return resp.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("who", ["club_admin", "player"])
def test_phone_markup(who, club, login, request):
    items = make_items(club, 16)
    html = get(club, login, request.getfixturevalue(who))
    assert TBODY in html
    # The limit hides rows on a phone; it does not remove them.
    for i in items:
        assert reverse("items:detail", args=[club.slug, i.pk]) in html
    assert len(re.findall(r'aria-label="Details for Thing', html)) == 16


@pytest.mark.django_db
def test_pager_filters_and_bulk_bar_stay(club, club_admin, login):
    make_items(club, 51)
    html = get(club, login, club_admin)
    assert "?page=2" in html
    assert "wm-items-filter" in html
    assert "sort=" in html or "weight" in html
    assert len(re.findall(r'name="items"', html)) == 50
    assert "data-wm-check-all" in html


def _browser_page(pw, live_server, client, width, height):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": height})
    sid = client.cookies["sessionid"].value
    context.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
    return browser, context.new_page()


def _ticked(page):
    return page.evaluate("() => document.querySelectorAll('input[name=items]:checked').length")


def _rows(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('.wm-items-table tbody tr')]"
        ".filter(r => r.getClientRects().length).length"
    )


@pytest.mark.browser
@pytest.mark.django_db
def test_phone_select_all_skips_hidden_rows(live_server, club, club_admin, login):
    make_items(club, 20)
    client = login(club_admin)
    with sync_playwright() as pw:
        browser, page = _browser_page(pw, live_server, client, 320, 568)
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/items/")
            page.wait_for_load_state("networkidle")
            assert _rows(page) == 15
            page.locator('input[name="items"]').first.check()
            page.click("[data-wm-check-all]")
            assert _ticked(page) == 15
            assert page.locator("[data-wm-bulk-count]").inner_text() == "15 selected"
            page.click("text=Show all 20 items")
            assert _rows(page) == 20
            assert _ticked(page) == 15
            page.click("[data-wm-check-all]")
            assert _ticked(page) == 20
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
def test_desktop_shows_every_row(live_server, club, club_admin, login):
    make_items(club, 20)
    client = login(club_admin)
    with sync_playwright() as pw:
        browser, page = _browser_page(pw, live_server, client, 1280, 800)
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/items/")
            page.wait_for_load_state("networkidle")
            assert _rows(page) == 20
            assert page.locator("text=Show all 20 items").count() == 0
            page.click("[data-wm-check-all]")
            assert _ticked(page) == 20
        finally:
            browser.close()


@pytest.mark.story("U1766")
@pytest.mark.django_db
def test_admin_phone_tools(club, club_admin, game_master, player, login):
    soup = BeautifulSoup(get(club, login, club_admin), "html.parser")
    menu = soup.select_one(".wm-items-more")
    assert menu.button.get_text(strip=True) == "More actions"
    assert len(menu.select("a")) == 6
    panel = soup.select_one(".wm-items-filter-panel")
    assert panel.select_one("button[type=submit]").text == "Apply"
    assert panel.select_one("a")["href"] == reverse("items:index", args=[club.slug])
    for user in [game_master, player]:
        assert "wm-items-more" not in get(club, login, user)


@pytest.mark.story("U1766")
@pytest.mark.browser
@pytest.mark.django_db
def test_phone_first_row_and_selection(live_server, club, club_admin, login):
    make_items(club, 20)
    ItemTag.objects.create(club=club, name="A" * 40)
    client = login(club_admin)
    with sync_playwright() as pw:
        browser, page = _browser_page(pw, live_server, client, 375, 800)
        try:
            page.goto(live_server.url + reverse("items:index", args=[club.slug]))
            bar = page.locator(".wm-bulk-tag-bar")
            assert not bar.is_visible()
            assert page.locator(".wm-items-table tbody tr").first.evaluate(
                "row => row.getBoundingClientRect().bottom <= innerHeight"
            )
            assert page.get_by_text("New item", exact=True).is_visible()
            assert page.locator("#id_q").is_visible()
            assert not page.locator(".wm-items-wide:visible").count()
            assert page.locator(".wm-items-more button").is_visible()
            assert not page.get_by_role("button", name="Apply").is_visible()
            page.locator(".wm-items-filter-more summary").click()
            assert page.get_by_role("button", name="Apply").is_visible()
            assert page.get_by_role("link", name="Reset", exact=True).is_visible()
            page.locator(".wm-items-filter-more summary").click()
            boxes = page.locator('input[name="items"]')
            boxes.first.check()
            boxes.nth(1).check()
            assert bar.is_visible()
            assert bar.locator("[data-wm-bulk-count]").inner_text() == "2 selected"
            for width in (375, 320, 414):
                page.set_viewport_size({"width": width, "height": 800})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                assert bar.evaluate("el => getComputedStyle(el).position") == "fixed"
                assert bar.evaluate("el => el.getBoundingClientRect().bottom") <= page.locator(
                    ".wm-bottom-bar"
                ).evaluate("el => el.getBoundingClientRect().top")
                assert bar.evaluate("el => el.scrollWidth <= el.clientWidth")
                for control in bar.locator("button, select").all():
                    assert control.bounding_box()["height"] >= 44
            page.locator("[data-wm-check-none]").click()
            assert not bar.is_visible()
            page.locator("#id_q").fill("Thing 001")
            page.locator("#id_q").press("Enter")
            page.wait_for_url("**/*?q=Thing+001*")
            assert _rows(page) == 1
        finally:
            browser.close()


@pytest.mark.story("U1766")
@pytest.mark.browser
@pytest.mark.django_db
def test_phone_more_actions(live_server, club, club_admin, login):
    make_items(club, 2)
    client = login(club_admin)
    index = live_server.url + reverse("items:index", args=[club.slug])
    actions = {
        "Print loot cards": "loot_cards_picker",
        "Add spell scrolls": "spell_scrolls",
        "Import CSV": "sheet_import_csv",
        "Show retired": "index",
        "Edit as grid": "sheet_grid",
    }
    with sync_playwright() as pw:
        browser, page = _browser_page(pw, live_server, client, 375, 800)
        try:
            menu = page.locator(".wm-items-more")
            page.goto(index)
            menu.locator("button").click()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            for link in menu.locator("a").all():
                assert link.is_visible()
                assert link.bounding_box()["height"] >= 44
            with page.expect_download() as download:
                menu.get_by_text("Download CSV").click()
            assert download.value.url == live_server.url + reverse(
                "items:sheet_export_csv", args=[club.slug]
            )
            assert download.value.failure() is None
            for label, target in actions.items():
                page.goto(index)
                menu.locator("button").click()
                url = live_server.url + reverse(f"items:{target}", args=[club.slug])
                if label == "Show retired":
                    url += "?retired=1"
                with page.expect_response(url) as response:
                    menu.get_by_text(label).click()
                assert response.value.status == 200
                page.wait_for_url(url)
            grid = page.locator(".wm-grid-table")
            assert page.locator("[data-wm-grid-note]").is_visible()
            assert not grid.is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_text("Continue anyway").click()
            assert grid.is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.reload()
            assert grid.is_visible()
        finally:
            browser.close()


@pytest.mark.story("U1766")
@pytest.mark.browser
@pytest.mark.django_db
def test_wide_admin_actions(live_server, club, club_admin, login):
    make_items(club, 1)
    client = login(club_admin)
    with sync_playwright() as pw:
        browser, page = _browser_page(pw, live_server, client, 1280, 800)
        try:
            page.goto(live_server.url + reverse("items:index", args=[club.slug]))
            for width in (1280, 576):
                page.set_viewport_size({"width": width, "height": 800})
                assert not page.locator(".wm-items-more").is_visible()
                assert page.get_by_role("link", name="Print loot cards").is_visible()
                assert page.get_by_role("button", name="Apply").is_visible()
                assert page.locator(".wm-bulk-tag-bar").is_visible()
            page.get_by_role("link", name="Edit as grid").click()
            assert not page.locator("[data-wm-grid-note]").is_visible()
            assert page.locator(".wm-grid-table").is_visible()
        finally:
            browser.close()
