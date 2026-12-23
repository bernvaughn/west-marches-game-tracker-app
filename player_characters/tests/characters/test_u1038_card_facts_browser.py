"""Check printed item cards in Chromium: no cut-off text, nine cards per page."""

import re

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record

pytestmark = [pytest.mark.browser, pytest.mark.story("U1038"), pytest.mark.django_db]


@pytest.mark.parametrize("paper", ["Letter", "A4"])
def test_nine_cards_fit_one_page(live_server, login, club, player, character, paper):
    from playwright.sync_api import sync_playwright

    character.level = 1
    character.dexterity = 18
    character.save()
    items = [
        Item.objects.create(
            club=club,
            name="Rapier",
            weapon_category="martial_melee",
            damage_dice="1d8",
            damage_type="piercing",
            weapon_properties="finesse",
            mastery="vex",
        ),
        Item.objects.create(club=club, name="Leather Armor", armor_base_ac=11, armor_dex="full"),
    ]
    items += [Item.objects.create(club=club, name=f"Trinket {i}", value_cp=10) for i in range(7)]
    record(character, "award", [Line(item=i, quantity=1) for i in items])

    url = live_server.url + reverse("characters:print_items", args=[club.slug, character.pk])
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(url).status == 200
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            page.evaluate("document.fonts.ready")
            assert page.locator(".wm-item-card").count() == 9
            clipped = page.evaluate(
                "[...document.querySelectorAll('.wm-item-card-body')]"
                ".filter(b => b.scrollHeight > b.clientHeight).length"
            )
            assert clipped == 0
            pdf = page.pdf(format=paper)
            assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 1
        finally:
            browser.close()
