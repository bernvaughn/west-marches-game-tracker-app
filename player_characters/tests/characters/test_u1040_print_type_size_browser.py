"""Check printed text size on cards, loot, and slips in Chromium print media."""

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from play_tracker.tests import factories
from playwright.sync_api import sync_playwright

pytestmark = [pytest.mark.browser, pytest.mark.story("U1040"), pytest.mark.django_db]

MIN_PX = 32 / 3 - 0.01

def _get_text_sizes(page):
    return page.evaluate("""
        (root) => {
            const walker = document.createTreeWalker(
                root,
                NodeFilter.SHOW_TEXT,
                {
                    acceptNode: node => {
                        const style = getComputedStyle(node.parentElement);
                        if (style.display === 'none' ||
                            style.visibility === 'hidden' ||
                            node.parentElement.classList.contains('visually-hidden')) {
                            return NodeFilter.FILTER_REJECT;
                        }
                        const text = node.textContent.trim();
                        if (!text) return NodeFilter.FILTER_REJECT;
                        return NodeFilter.FILTER_ACCEPT;
                    }
                },
                false
            };
            const results = [];
            while (node = walker.nextNode()) {
                const parent = node.parentElement;
                const size = parseFloat(getComputedStyle(parent).fontSize);
                const text = node.textContent.trim();
                if (text) {
                    results.push({
                        parentClass: parent.className.split(/\\s+/).join(' '),
                        text: text,
                        size: size
                    });
                }
            }
            return results;
        }
    """, page)

def test_printed_text_size(live_server, login, club, player, character):
    # Case A: Rapier and Leather Armor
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
            sizes = _get_text_sizes(page)
            for s in sizes:
                assert s["size"] >= MIN_PX, f"Size {s['size']} < {MIN_PX} for {s['text']}"
        finally:
            browser.close()

    # Case B: loot cards
    loot_item = Item.objects.create(
        club=club,
        name="Gold Coin",
        value_cp=1,
    )
    record(character, "award", [Line(item=loot_item, quantity=5)])
    url = live_server.url + reverse("items:loot_cards_print", args=[club.slug])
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
            sizes = _get_text_sizes(page)
            for s in sizes:
                assert s["size"] >= MIN_PX, f"Size {s['size']} < {MIN_PX} for {s['text']}"
        finally:
            browser.close()

    # Case C: slips
    wizard = factories.wizard(club=club, character_owner=character)
    long = factories.warlock(club=club, character_owner=character, level=11)
    long.name = "Wren Thistledown"
    long.species = "Half-Elf of the Silver Marches"
    long.save()
    character.name = "Zed"
    character.save()
    url = (
        live_server.url
        + reverse("characters:slips_print", args=[club.slug])
        + f"?characters={wizard.pk}&characters={long.pk}&characters={character.pk}"
    )
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 816, "height": 1056})
            page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(url).status == 200
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            page.evaluate("document.fonts.ready")
            sizes = _get_text_sizes(page)
            for s in sizes:
                assert s["size"] >= MIN_PX, f"Size {s['size']} < {MIN_PX} for {s['text']}"
        finally:
            browser.close()