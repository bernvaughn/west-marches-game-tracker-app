"""Exercise the hand of option cards in a browser at phone and desktop widths."""

import re

import pytest

from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_build.tests.test_deck_hand import (
    _field,
    _pick_url,
    _u,
    one_pick,  # noqa: F401
    skills,  # noqa: F401
)
from character_build.tests.test_numbers import hero  # noqa: F401

pytestmark = [pytest.mark.story("U940"), pytest.mark.story("U941"), pytest.mark.browser]


def _card(page, name):
    return page.locator(".wm-option-card", has_text=name)


def _open(pw, live_server, session_id, width, path):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 844})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(live_server.url + path)
    return browser, page


@pytest.mark.parametrize("width", [390, 1280])
def test_pick_one_card(
    width,
    transactional_db,
    live_server,
    club,
    character,
    player,
    login,
    one_pick,  # noqa: F811
):
    from playwright.sync_api import expect, sync_playwright

    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _open(
            pw, live_server, session_id, width, _pick_url(club, character, one_pick)
        )
        try:
            button = page.locator("[data-hand-submit]")
            expect(button).to_have_text("Pick a card")
            expect(button).to_be_disabled()
            _card(page, "History").click()
            expect(button).to_have_text("Confirm")
            _card(page, "Athletics").click()
            expect(_card(page, "History").locator("input")).not_to_be_checked()
            button.click()
            page.wait_for_url("**/choices/cards/done/")
        finally:
            browser.close()
    assert CharacterChoice.objects.get().skill == "athletics"


@pytest.mark.parametrize("width", [390, 1280])
def test_pick_several_with_countdown_and_keys(
    width,
    transactional_db,
    live_server,
    club,
    character,
    player,
    login,
    skills,  # noqa: F811
):
    from playwright.sync_api import expect, sync_playwright

    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _open(
            pw, live_server, session_id, width, _pick_url(club, character, skills)
        )
        try:
            button = page.locator("[data-hand-submit]")
            boxes = page.locator(".wm-option-card__input")
            expect(button).to_be_disabled()
            boxes.nth(0).focus()
            boxes.nth(0).press("ArrowRight")
            expect(boxes.nth(1)).to_be_focused()
            boxes.nth(1).press("ArrowLeft")
            expect(boxes.nth(0)).to_be_focused()
            boxes.nth(0).press("Space")
            expect(button).to_have_text("Pick 2 more")
            boxes.nth(1).locator("xpath=..").click()
            expect(button).to_have_text("Pick 1 more")
            boxes.nth(2).locator("xpath=..").click()
            expect(button).to_have_text("Confirm")
            expect(boxes.nth(3)).to_be_disabled()
            boxes.nth(2).locator("xpath=..").click()
            expect(boxes.nth(3)).to_be_enabled()
            expect(button).to_have_text("Pick 1 more")
            button.click()
            page.wait_for_url(re.compile(r"/pick/$"))
            expect(page.get_by_text("Pick 1 more").first).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_role("button", name="Undo").first.click()
            page.wait_for_url(re.compile(r"/choices/cards/\d+/$"))
        finally:
            browser.close()
    assert CharacterChoice.objects.count() == 1


@pytest.mark.parametrize("width", [390, 1280])
def test_pick_with_parts_shows_live_status(
    width,
    transactional_db,
    live_server,
    club,
    hero,  # noqa: F811
    player,
    login,
):
    from playwright.sync_api import expect, sync_playwright

    factories.asi_feat(club)
    factories.tough(club)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _open(
            pw, live_server, session_id, width, _pick_url(club, hero, hero.slot_feature)
        )
        try:
            page.wait_for_function("window.htmx !== undefined")
            status = page.locator("#hand-status")
            expect(status).to_have_attribute("aria-live", "polite")
            _card(page, "Ability Score Improvement").click()
            expect(page.get_by_label("First +1")).to_be_visible()
            expect(status).to_have_text("Choose both parts to see the result")
            page.get_by_label("First +1").select_option("strength")
            page.get_by_label("Second +1").select_option("dexterity")
            expect(status).to_contain_text("Strength 18 (+4) to 19 (+4)")
        finally:
            browser.close()
    assert not CharacterChoice.objects.exists()


def test_long_name_no_sideways_scroll_and_big_controls(
    transactional_db, live_server, club, character, player, login
):
    from playwright.sync_api import expect, sync_playwright

    from character_options.models import CharacterClass, FeatureOption, OptionFeature

    cls = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature.objects.create(
        club=club, character_class=cls, name="Style", level=1, choice_kind="option", choice_count=1
    )
    long_name = "Q" * 60
    FeatureOption.objects.create(feature=feature, name=long_name)
    FeatureOption.objects.create(feature=feature, name="Archery")
    character.class_option = cls
    character.level = 1
    character.save()
    session_id = login(player).cookies["sessionid"].value
    card_path = _u("choices_card", club, character, feature.pk)
    pick_path = _pick_url(club, character, feature)
    done_path = _u("choices_done", club, character)

    def tall(locator):
        assert locator.bounding_box()["height"] >= 44

    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, 320, pick_path)
        try:
            assert page.evaluate("document.documentElement.scrollWidth") <= 320
            tall(page.get_by_role("link", name="Back", exact=True))
            tall(page.get_by_role("link", name="Back to the card"))
            _card(page, long_name[:10]).click()
            page.locator("[data-hand-submit]").click()
            page.wait_for_url("**/choices/cards/done/")
            assert page.evaluate("document.documentElement.scrollWidth") <= 320
            page.goto(live_server.url + card_path)
            assert page.evaluate("document.documentElement.scrollWidth") <= 320
            tall(page.get_by_role("link", name="See all choices").first)
            expect(page.get_by_role("link", name="Change this pick")).to_be_visible()
            tall(page.get_by_role("link", name="Change this pick"))
            page.goto(live_server.url + done_path)
            assert page.evaluate("document.documentElement.scrollWidth") <= 320
        finally:
            browser.close()
    assert CharacterChoice.objects.get().option.name == long_name


@pytest.mark.story("U1063")
@pytest.mark.parametrize("width", [390, 1280])
def test_pick_change_on_done_card(
    width,
    transactional_db,
    live_server,
    club,
    character,
    player,
    login,
    one_pick,  # noqa: F811
):
    from playwright.sync_api import expect, sync_playwright

    # Save one pick so the card is done, then open it in change mode.
    client = login(player)
    client.post(_pick_url(club, character, one_pick), {_field(one_pick): "history"})
    assert CharacterChoice.objects.get().skill == "history"

    session_id = client.cookies["sessionid"].value
    console_errors = []
    preview_statuses = []
    pick_full = live_server.url + _pick_url(club, character, one_pick)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        page.on(
            "console",
            lambda message: console_errors.append(message) if message.type == "error" else None,
        )
        page.on(
            "response",
            lambda response: (
                preview_statuses.append(response.status)
                if response.url.split("?")[0] == pick_full
                else None
            ),
        )
        try:
            page.goto(pick_full)
            # Tap another option: the preview POST must not 404 or error.
            _card(page, "History").click()
            # Confirm button should be enabled
            button = page.locator("[data-hand-submit]")
            expect(button).to_have_text("Confirm")
            expect(button).to_be_enabled()
        finally:
            browser.close()
    assert not console_errors
    assert not bad_responses
    # Nothing is saved until Confirm.
    assert CharacterChoice.objects.get().skill == "history"
    assert not console_errors
    # Nothing is saved until Confirm.
    assert CharacterChoice.objects.get().skill == "history"
