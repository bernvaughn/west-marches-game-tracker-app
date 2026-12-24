"""Check in Chromium that double-sided table sheets start each character on a front page."""

import re

import pytest
from django.urls import reverse

from play_tracker.tests import factories
from spells.models import CharacterSpell, Spell

pytestmark = [pytest.mark.browser, pytest.mark.story("U1041")]


def _pages(page, paper):
    return len(re.findall(rb"/Type\s*/Page\b", page.pdf(format=paper)))


def test_second_character_starts_on_odd_page(live_server, login, club, player, character):
    from playwright.sync_api import sync_playwright

    wizard = factories.wizard(club, character.owner)
    wizard.name = "Aaa Wizard"
    wizard.save()
    spell = Spell.objects.create(club=club, name="Chosen spell", level=1)
    CharacterSpell.objects.create(
        character=wizard, spell=spell, source_key=f"class-{wizard.class_option_id}", list="spell"
    )
    base = live_server.url + reverse("play_tracker:table_sheets_print", args=[club.slug])
    query = f"?characters={wizard.pk}&characters={character.pk}"
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": base}])
            page.route("**/todo-badges/**", lambda route: route.abort())
            for double, expected in ((False, 5), (True, 6)):
                url = base + query + ("&double_sided=on" if double else "")
                assert page.goto(url).status == 200
                page.wait_for_load_state("networkidle")
                page.emulate_media(media="print")
                page.evaluate("document.fonts.ready")
                for paper in ("A4", "Letter"):
                    assert _pages(page, paper) == expected
                    page.evaluate("document.querySelectorAll('.wm-ts-page')[1].hidden = true")
                    before = _pages(page, paper)
                    page.evaluate("document.querySelectorAll('.wm-ts-page')[1].hidden = false")
                    # The blank page stays when the second sheet hides, so this is the start page.
                    assert (before + 1) % 2 == double
        finally:
            browser.close()
