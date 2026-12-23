"""The items list is short on a phone: row limit, nothing removed (U904)."""

import re

import pytest
from django.urls import reverse
from playwright.sync_api import sync_playwright

from items.models import Item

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
            page.click("[data-wm-check-all]")
            assert _ticked(page) == 15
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
