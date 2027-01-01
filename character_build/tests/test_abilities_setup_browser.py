"""Check the abilities page in setup on a phone and a desktop."""

import pytest
from django.urls import reverse

from character_build.tests.ability_factories import KEYS

pytestmark = [pytest.mark.story("U807"), pytest.mark.browser]


@pytest.mark.parametrize("width", [390, 1280])
def test_abilities_setup_layout(
    width, transactional_db, live_server, club, player, character, login
):
    from playwright.sync_api import expect, sync_playwright

    for key in KEYS:
        setattr(character, key, None)
    character.setup_open = True
    character.save(update_fields=[*KEYS, "setup_open"])
    path = reverse("character_build:abilities", args=[club.slug, character.pk]) + "?method=array"
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + path).ok
            page.evaluate("document.fonts.ready")
            expect(page.get_by_role("heading", level=1)).to_have_count(1)
            expect(page.locator('nav[aria-label="Setup progress"]')).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if width == 390:
                assert page.locator("button.btn-primary").bounding_box()["height"] >= 44
        finally:
            browser.close()


def _open(pw, width, live_server, session_id, path):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 844})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    assert page.goto(live_server.url + path).ok
    page.evaluate("document.fonts.ready")
    return browser, page


def _fill(page, values):
    for key, value in values.items():
        page.locator(f"#id_{key}").select_option(str(value))


@pytest.mark.story("U931")
@pytest.mark.parametrize("width", [390, 1280])
def test_preview_focuses_heading_and_error_wins(
    width, transactional_db, live_server, club, player, character, login
):
    from playwright.sync_api import sync_playwright

    from character_build.tests.test_abilities_page import ARRAY

    for key in KEYS:
        setattr(character, key, None)
    character.setup_open = True
    character.save(update_fields=[*KEYS, "setup_open"])
    path = reverse("character_build:abilities", args=[club.slug, character.pk]) + "?method=array"
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _open(pw, width, live_server, session_id, path)
        try:
            assert page.evaluate("window.scrollY") == 0
            _fill(page, ARRAY)
            page.get_by_role("button", name="Check scores").click()
            page.wait_for_selector("#abilities-preview-heading")
            assert page.evaluate("document.activeElement.id") == "abilities-preview-heading"
            page.wait_for_timeout(1000)
            assert page.evaluate(
                """() => {
                  const r = document.getElementById("abilities-preview-heading")
                    .getBoundingClientRect();
                  const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                  return r.top >= -1 && r.bottom <= window.innerHeight
                    && top.id === "abilities-preview-heading";
                }"""
            )
            _fill(page, dict(ARRAY, strength=""))
            page.get_by_role("button", name="Check scores").click()
            page.wait_for_selector("[data-error-summary]")
            assert page.evaluate("!!document.activeElement.closest('[data-error-summary]')")
            assert page.locator("[data-focus-on-load]").count() == 0
        finally:
            browser.close()


@pytest.mark.story("U1128")
def test_score_counts_and_save_button_in_reach(
    transactional_db, live_server, club, player, character, login
):
    from playwright.sync_api import sync_playwright

    from character_build.tests.ability_factories import ability_rules, rolled

    ability_rules(club)
    for key in KEYS:
        setattr(character, key, None)
    character.setup_open = True
    character.save(update_fields=[*KEYS, "setup_open"])
    rolled(character, totals=(15, 14, 14, 12, 10, 8))
    path = reverse("character_build:abilities", args=[club.slug, character.pk]) + "?method=roll"
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _open(pw, 390, live_server, session_id, path)
        try:
            page.locator("#id_strength").select_option("14")
            assert page.locator("#id_dexterity option[value='14']").text_content() == "14 (1 left)"
            page.locator("#id_dexterity").select_option("14")
            assert page.locator("#id_strength option[value='14']").is_disabled() is False
            assert page.locator("#id_constitution option[value='14']").is_disabled()
            _fill(page, dict(zip(KEYS, (14, 14, 15, 12, 10, 8), strict=True)))
            page.get_by_role("button", name="Check scores").click()
            page.wait_for_selector("#abilities-preview-heading")
            page.wait_for_timeout(1000)
            box = page.locator(".wm-save-bar button.btn-primary").bounding_box()
            assert box["y"] >= 0 and box["y"] + box["height"] <= 844
        finally:
            browser.close()


@pytest.mark.story("U2462")
def test_six_lines_fit_one_phone_screen(
    transactional_db, live_server, club, player, character, login
):
    from playwright.sync_api import sync_playwright

    from character_build.tests.test_abilities_page import ARRAY

    for key in KEYS:
        setattr(character, key, None)
    character.setup_open = True
    character.save(update_fields=[*KEYS, "setup_open"])
    path = reverse("character_build:abilities", args=[club.slug, character.pk]) + "?method=array"
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 375, "height": 812})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + path).ok
            _fill(page, ARRAY)
            page.get_by_role("button", name="Check scores").click()
            page.wait_for_selector("#abilities-preview-heading")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            box = page.evaluate(
                """() => {
                  const h = document.getElementById("abilities-preview-heading")
                    .getBoundingClientRect();
                  const l = document.querySelector('[aria-label="Your new scores"]')
                    .getBoundingClientRect();
                  return {height: l.bottom - h.top};
                }"""
            )
            assert box["height"] <= 812
        finally:
            browser.close()
