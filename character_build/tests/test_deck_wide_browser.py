"""Exercise the two-column deck page at 992px and wider."""

import contextlib
import os

import pytest
from django.urls import reverse

from character_build import views_choices
from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature

pytestmark = [pytest.mark.story("U948"), pytest.mark.browser]


@pytest.fixture
def cards(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    made = []
    for name, level in (("Skills", 1), ("Other skills", 2)):
        made.append(
            OptionFeature.objects.create(
                club=club,
                character_class=cls,
                name=name,
                level=level,
                choice_kind="skill",
                choice_count=1,
                choice_from=["athletics", "history", "arcana"],
            )
        )
    character.class_option = cls
    character.level = 2
    character.save()
    return made


@contextlib.contextmanager
def pw_db_allowed():
    """Allow one ORM write while the Playwright event loop is running."""
    os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
    try:
        yield
    finally:
        os.environ.pop("DJANGO_ALLOW_ASYNC_UNSAFE", None)


def _path(name, club, character, feature):
    return reverse(f"character_build:{name}", args=[club.slug, character.pk, feature.pk])


def _page(pw, live_server, session_id, width, **kwargs):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 844}, **kwargs)
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    return browser, context.new_page()


def test_wide_hand_beside_deck_and_pick(
    transactional_db, live_server, club, character, player, login, cards
):
    from playwright.sync_api import expect, sync_playwright

    first, second = cards
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _page(pw, live_server, session_id, 1280)
        try:
            page.goto(live_server.url + _path("choices_card", club, character, first))
            option = page.locator("#deck-hand .wm-option-card").first
            expect(option).to_be_visible()
            deck_right = page.locator(".wm-deck-main .wm-deck-card, .wm-deck-main").first
            assert option.bounding_box()["x"] >= deck_right.bounding_box()["x"] + 100
            expect(page.locator("[data-wm-deck-open]").first).to_be_hidden()
            for label in ("Decide later", "Back", "Next"):
                expect(page.get_by_text(label, exact=True).first).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

            option.click()
            page.locator("#deck-hand [data-hand-submit]").click()
            page.wait_for_url("**" + _path("choices_card", club, character, second))
            expect(page.locator("#deck-hand .wm-option-card").first).to_be_visible()
        finally:
            browser.close()
    assert CharacterChoice.objects.filter(character=character).count() == 1


def test_wide_error_is_visible(
    transactional_db, live_server, club, character, player, login, cards
):
    from playwright.sync_api import expect, sync_playwright

    first, _second = cards
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _page(pw, live_server, session_id, 1280)
        try:
            page.goto(live_server.url + _path("choices_card", club, character, first))
            option = page.locator("#deck-hand .wm-option-card").first
            expect(option).to_be_visible()
            with pw_db_allowed():
                CharacterChoice.objects.create(
                    character=character, feature=first, slot=0, skill="history"
                )
            option.click()
            page.locator("#deck-hand [data-hand-submit]").click()
            expect(page.get_by_text(views_choices.ALREADY_MADE).first).to_be_visible()
        finally:
            browser.close()


def test_phone_has_no_hand(transactional_db, live_server, club, character, player, login, cards):
    from playwright.sync_api import expect, sync_playwright

    first, _second = cards
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _page(pw, live_server, session_id, 390)
        try:
            page.goto(live_server.url + _path("choices_card", club, character, first))
            page.wait_for_timeout(300)
            expect(page.locator("#deck-hand")).to_be_hidden()
            assert page.locator("#deck-hand").inner_html() == ""
            expect(page.locator("[data-wm-deck-open]").first).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


def test_wide_without_javascript(
    transactional_db, live_server, club, character, player, login, cards
):
    from playwright.sync_api import expect, sync_playwright

    first, _second = cards
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = _page(pw, live_server, session_id, 1280, java_script_enabled=False)
        try:
            page.goto(live_server.url + _path("choices_card", club, character, first))
            link = page.locator("[data-wm-deck-open]").first
            expect(link).to_be_visible()
            link.click()
            page.wait_for_url("**" + _path("choices_pick", club, character, first))
        finally:
            browser.close()
