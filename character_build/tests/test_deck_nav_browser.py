"""Exercise deck navigation by arrow keys, swipe and focus at two widths."""

import pytest
from django.urls import reverse

from character_options.models import CharacterClass, OptionFeature

pytestmark = [pytest.mark.story("U939"), pytest.mark.browser]


@pytest.fixture
def cards(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    first = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        level=1,
        choice_kind="skill",
        choice_count=3,
        choice_from=["athletics", "history", "arcana", "stealth"],
    )
    second = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Other skills",
        level=2,
        choice_kind="skill",
        choice_count=1,
        choice_from=["athletics", "history"],
    )
    character.class_option = cls
    character.level = 2
    character.save()
    return first, second


def _card_path(club, character, feature):
    return reverse("character_build:choices_card", args=[club.slug, character.pk, feature.pk])


def _swipe(page, x_from, y_from, x_to, y_to):
    page.evaluate(
        """([x0, y0, x1, y1]) => {
            const el = document.querySelector("[data-wm-deck-swipe]");
            const opts = {pointerType: "touch", isPrimary: true, pointerId: 7, bubbles: true};
            el.dispatchEvent(new PointerEvent("pointerdown", {...opts, clientX: x0, clientY: y0}));
            el.dispatchEvent(new PointerEvent("pointermove", {...opts, clientX: x1, clientY: y1}));
            el.dispatchEvent(new PointerEvent("pointerup", {...opts, clientX: x1, clientY: y1}));
        }""",
        [x_from, y_from, x_to, y_to],
    )


@pytest.mark.parametrize("width", [390, 1280])
def test_arrow_keys_swipe_and_focus(
    width, transactional_db, live_server, club, character, player, login, cards
):
    from playwright.sync_api import expect, sync_playwright

    first, second = cards
    one = _card_path(club, character, first)
    two = _card_path(club, character, second)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + one)
            heading = page.locator("#deck-card-heading")
            expect(heading).not_to_be_focused()

            page.keyboard.press("ArrowRight")
            page.wait_for_url("**" + two)
            expect(heading).to_be_focused()
            expect(heading).to_contain_text("Choice 2 of 2")

            page.keyboard.press("ArrowLeft")
            page.wait_for_url("**" + one)
            expect(heading).to_be_focused()
            expect(heading).to_contain_text("Choice 1 of 2")

            page.evaluate(
                "() => { const i = document.createElement('input'); i.id = 'probe';"
                " document.body.appendChild(i); i.focus(); }"
            )
            page.keyboard.press("ArrowRight")
            page.wait_for_timeout(300)
            assert page.url.endswith(one)

            if width == 390:
                page.goto(live_server.url + one)
                _swipe(page, 200, 300, 190, 400)
                page.wait_for_timeout(300)
                assert page.url.endswith(one)
                _swipe(page, 300, 300, 200, 310)
                page.wait_for_url("**" + two)
                expect(heading).to_be_focused()
        finally:
            browser.close()
