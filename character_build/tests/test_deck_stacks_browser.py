"""Exercise the stacks and the search box in a browser at phone and desktop widths."""

import pytest

from character_build.models import CharacterChoice
from character_build.tests.test_deck_hand import _pick_url
from character_build.tests.test_deck_stacks import _mastery_feature
from character_build.tests.test_mastery_choice import mastery as mastery  # noqa: F401

pytestmark = [pytest.mark.story("U942"), pytest.mark.browser]


def _card(page, name):
    return page.locator(".wm-option-card", has_text=name)


def _open(pw, live_server, session_id, width, path, **options):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 844}, **options)
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(live_server.url + path)
    return browser, page


@pytest.mark.parametrize("width", [390, 1280])
def test_open_search_pick_across_stacks_and_confirm(
    width,
    transactional_db,
    live_server,
    club,
    character,
    player,
    login,
    mastery,  # noqa: F811
):
    from playwright.sync_api import expect, sync_playwright

    _mastery_feature(mastery, character)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _open(
            pw, live_server, session_id, width, _pick_url(club, character, mastery)
        )
        try:
            search = page.get_by_label("Search 12 weapons")
            expect(search).to_be_visible()
            simple = page.get_by_role("button", name="Simple, 5 weapons")
            martial = page.get_by_role("button", name="Martial, 7 weapons")
            expect(simple).to_have_attribute("aria-expanded", "true")
            expect(martial).to_have_attribute("aria-expanded", "false")
            expect(page.locator("#stack-martial")).to_be_hidden()
            _card(page, "Simple 00").click()
            martial.click()
            expect(martial).to_have_attribute("aria-expanded", "true")
            expect(simple).to_have_attribute("aria-expanded", "false")
            expect(page.locator("#stack-simple")).to_be_hidden()
            _card(page, "Martial 01").click()
            search.fill("simple 0")
            expect(page.locator("#stack-found")).to_have_text("5 found")
            expect(_card(page, "Martial 01")).to_be_hidden()
            _card(page, "Simple 03").click()
            search.fill("zzz")
            expect(page.locator("#stack-found")).to_have_text("Nothing found")
            expect(page.get_by_text("Nothing found").first).to_be_visible()
            picked = page.locator("#stack-picked .wm-badge")
            expect(picked).to_have_count(3)
            search.fill("")
            expect(page.locator("#stack-found")).to_have_text("")
            expect(martial).to_have_attribute("aria-expanded", "true")
            expect(picked).to_have_text(["Simple 00", "Simple 03", "Martial 01"])
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            button = page.locator("[data-hand-submit]")
            expect(button).to_have_text("Confirm")
            button.click()
            page.wait_for_url("**/choices/cards/done/")
        finally:
            browser.close()
    assert CharacterChoice.objects.count() == 3


def test_javascript_off_shows_every_group_and_saves(
    transactional_db,
    live_server,
    club,
    character,
    player,
    login,
    mastery,  # noqa: F811
):
    from playwright.sync_api import expect, sync_playwright

    _mastery_feature(mastery, character, count=1)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _open(
            pw,
            live_server,
            session_id,
            390,
            _pick_url(club, character, mastery),
            java_script_enabled=False,
        )
        try:
            expect(page.locator(".wm-stack-group__title")).to_have_count(2)
            expect(page.locator(".wm-stack-group__title").first).to_be_visible()
            expect(page.locator("[data-stack-search]")).to_be_hidden()
            _card(page, "Martial 02").click()
            page.locator("[data-hand-submit]").click()
            page.wait_for_url("**/choices/cards/done/")
        finally:
            browser.close()
    assert CharacterChoice.objects.count() == 1


def test_seventy_five_feats_have_no_sideways_scroll(
    transactional_db, live_server, club, character, player, login
):
    from playwright.sync_api import expect, sync_playwright

    from character_build.tests.test_deck_stacks import _feat_feature
    from character_options.models import Feat

    feature = _feat_feature(club, character)
    for i in range(75):
        Feat.objects.create(
            club=club,
            name=f"Extraordinarily Long Feat Name {i:02d}",
            category=["general", "origin", "other"][i % 3],
            plain_line="A plain line that is long enough to need more than one row on a phone.",
        )
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, 390, _pick_url(club, character, feature))
        try:
            expect(page.get_by_label("Search 75 feats")).to_be_visible()
            for name in ("General", "Origin", "Other"):
                page.get_by_role("button", name=f"{name}, 25 feats").click()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        finally:
            browser.close()
