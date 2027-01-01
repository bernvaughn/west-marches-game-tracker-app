"""The Pick button in the guided compare list."""

import pytest

from player_characters.tests.test_guided_character import guided_details_url

pytestmark = [pytest.mark.browser, pytest.mark.django_db, pytest.mark.story("U2469")]


def test_pick_button_sets_the_select_and_the_line(live_server, login, player, club):
    from playwright.sync_api import sync_playwright

    from character_options.models import CharacterClass

    CharacterClass.objects.create(
        club=club, name="Fighter", summary="tough, good with any weapon.", is_active=True
    )
    session_id = login(player).cookies["sessionid"].value
    url = live_server.url + guided_details_url(club) + "?name=Aria"
    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    try:
        page = browser.new_page(viewport={"width": 375, "height": 800})
        page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
        page.route("**/todo-badges/**", lambda route: route.abort())
        page.goto(url)
        page.wait_for_load_state("networkidle")
        page.click("summary:has-text('Compare the classes')")
        page.click("button[aria-label='Pick Fighter']")
        assert page.input_value("#id_char_class") == "Fighter"
        assert "tough" in page.inner_text("#id_char_class_summary")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    finally:
        browser.close()
        pw.stop()
