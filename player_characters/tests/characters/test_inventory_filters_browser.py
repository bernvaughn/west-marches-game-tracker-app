"""Browser tests: the Inventory filter chips and print."""

import pytest
from django.test import Client
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from player_characters.junk import set_junk

pytestmark = [pytest.mark.story("U1663"), pytest.mark.browser]


def test_chips_filter_by_keyboard_and_print_shows_all(
    transactional_db, live_server, club, player, character
):
    from playwright.sync_api import sync_playwright

    ring = Item.objects.create(club=club, name="Ring of Luck", value_cp=1000, rarity="rare")
    junk = Item.objects.create(club=club, name="Old Boots", value_cp=40)
    cup = Item.objects.create(club=club, name="Tin Cup", value_cp=10)
    record(character, "award", [Line(item=i, quantity=1) for i in (ring, junk, cup)])
    set_junk(character, junk, 1, player)
    client = Client()
    client.force_login(player)
    sid = client.cookies["sessionid"].value
    url = reverse("characters:detail", args=[club.slug, character.pk]) + "?tab=inventory"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1000, "height": 800})
        ctx.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
        page = ctx.new_page()
        page.goto(live_server.url + url)
        page.wait_for_load_state("networkidle")
        magic = page.locator('[data-inv-filter="magic"]')
        magic.focus()
        page.keyboard.press("Enter")
        assert magic.get_attribute("aria-pressed") == "true"
        assert page.locator("tr", has_text="Ring of Luck").is_visible()
        assert not page.locator("tr", has_text="Tin Cup").is_visible()
        page.locator('[data-inv-filter="junk"]').click()
        assert page.locator("tr", has_text="Old Boots").is_visible()
        page.emulate_media(media="print")
        for name in ("Ring of Luck", "Old Boots", "Tin Cup"):
            assert page.locator("tr", has_text=name).first.is_visible()
        browser.close()
