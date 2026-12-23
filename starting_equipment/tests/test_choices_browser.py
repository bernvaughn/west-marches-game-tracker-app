"""Check the gear choices page and the reveal on a phone and a desktop."""

# ruff: noqa: F811

import pytest

from player_characters.models import Character
from starting_equipment.tests.test_choices import (  # noqa: F401
    active_template,
    bg_option_acolyte,
    character_with_choices,
    choices_url,
    class_option_fighter,
    reveal_url,
)

pytestmark = [pytest.mark.story("U805"), pytest.mark.browser]


@pytest.mark.parametrize("width", [390, 1280])
def test_gear_pages_layout(
    width, transactional_db, live_server, player, login, character_with_choices
):
    from playwright.sync_api import expect, sync_playwright

    from player_characters.tests.characters.test_starting_reveal import grant_starting_equipment

    character = Character.objects.get(pk=character_with_choices.pk)
    character.setup_open = True
    character.save(update_fields=["setup_open"])
    grant_starting_equipment(character, player, [], coins_cp=100)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + choices_url(character.club, character))
            page.evaluate("document.fonts.ready")
            expect(page.get_by_role("heading", level=1)).to_have_count(1)
            expect(page.locator(".wm-setup-progress")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if width == 390:
                heights = page.locator(".wm-form-actions a, .wm-form-actions button").evaluate_all(
                    "(els) => els.map((el) => el.getBoundingClientRect().height)"
                )
                assert min(heights) >= 44
            page.goto(live_server.url + reveal_url(character.club, character))
            expect(page.get_by_role("heading", level=1)).to_have_count(1)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


@pytest.mark.story("U931")
def test_one_missing_pick_moves_to_summary(
    transactional_db, live_server, player, login, character_with_choices
):
    from playwright.sync_api import sync_playwright

    character = Character.objects.get(pk=character_with_choices.pk)
    session_id = login(player).cookies["sessionid"].value
    path = choices_url(character.club, character)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + path)
            page.evaluate("document.fonts.ready")
            assert page.evaluate("window.scrollY") == 0
            page.evaluate(
                "() => { const f = document.querySelector('form.wm-character-form');"
                " f.noValidate = true; f.requestSubmit(); }"
            )
            page.wait_for_selector("[data-error-summary]")
            page.wait_for_timeout(1000)
            assert page.evaluate("!!document.activeElement.closest('[data-error-summary]')")
            assert page.evaluate(
                """() => {
                  const r = document.querySelector("[data-error-summary]").getBoundingClientRect();
                  return r.top >= 0 && r.top < window.innerHeight;
                }"""
            )
        finally:
            browser.close()
