"""Browser tests: the Inventory tab on a phone, the Junk fold, and print."""

import pytest
from django.test import Client
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from player_characters.junk import set_junk

pytestmark = [pytest.mark.story("U1660"), pytest.mark.browser]


def _session_id(user):
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


@pytest.fixture
def stocked(club, player, character):
    sword = Item.objects.create(
        club=club,
        name="Longsword",
        value_cp=1500,
        weapon_category="martial_melee",
        damage_dice="1d8",
        damage_type="slashing",
    )
    junk = Item.objects.create(club=club, name="Old Boots", value_cp=40)
    mail = Item.objects.create(
        club=club, name="Chain Mail", armor_base_ac=16, armor_dex="none", value_cp=7500
    )
    parchment = Item.objects.create(club=club, name="Parchment", value_cp=5)
    record(
        character,
        "award",
        [
            Line(item=sword, quantity=1),
            Line(item=junk, quantity=1),
            Line(item=mail, quantity=1),
            Line(item=parchment, quantity=25),
        ],
    )
    set_junk(character, junk, 1, player)
    set_junk(character, parchment, 5, player)
    return character


def _open(pw, live_server, session_id, url, width):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 800})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(live_server.url + url)
    page.wait_for_load_state("networkidle")
    return browser, page


def test_phone_rows_do_not_scroll_sideways_and_fold_opens(
    transactional_db, live_server, club, player, stocked
):
    from playwright.sync_api import sync_playwright

    url = reverse("characters:detail", args=[club.slug, stocked.pk]) + "?tab=inventory"
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, url, 375)
        try:
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert page.locator("thead").first.is_hidden()
            assert not page.get_by_text("Old Boots").is_visible()
            toggle = page.locator("[data-wm-inv-fold]")
            toggle.focus()
            page.keyboard.press("Enter")
            assert toggle.get_attribute("aria-expanded") == "true"
            assert page.get_by_text("Old Boots").is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


def test_print_lists_junk_with_qty_value_weight(
    transactional_db, live_server, club, player, stocked
):
    from playwright.sync_api import sync_playwright

    url = reverse("characters:detail", args=[club.slug, stocked.pk]) + "?tab=inventory"
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, url, 1024)
        try:
            page.emulate_media(media="print")
            assert page.get_by_text("Old Boots").is_visible()
            assert page.get_by_text("Longsword").first.is_visible()
            row = page.locator("tr", has_text="Old Boots")
            assert row.locator("td.wm-col-qty").is_visible()
            assert row.locator("td.wm-col-value").is_visible()
            assert row.locator("td.wm-col-weight").is_visible()
        finally:
            browser.close()


@pytest.mark.parametrize("width", [320, 375, 414])
def test_junk_fold_and_chip_fit_the_phone(
    transactional_db, live_server, club, player, stocked, width
):
    from playwright.sync_api import sync_playwright

    url = reverse("characters:detail", args=[club.slug, stocked.pk]) + "?tab=inventory"
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, url, width)
        try:
            page.locator("[data-wm-inv-fold]").click()
            assert page.locator("#inventory-junk-body tr:visible").count() == 2
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.locator('[data-inv-filter="junk"]').click()
            assert page.locator("#inventory-junk-body tr:visible").count() == 2
            assert page.locator("tr[data-inv-group=pack]:visible").count() == 0
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()
