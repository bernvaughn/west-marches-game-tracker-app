"""Check the pick and confirm animations, and that reduced motion turns them off."""

import pytest

from character_build.models import CharacterChoice
from character_build.tests.test_deck_hand import (
    _pick_url,
    one_pick,  # noqa: F401
    skills,  # noqa: F401
)
from character_build.tests.test_numbers import hero  # noqa: F401

pytestmark = [pytest.mark.story("U949"), pytest.mark.browser]


def _run(pw, live_server, session_id, url, reduced, check):
    browser = pw.chromium.launch()
    context = browser.new_context(
        viewport={"width": 390, "height": 844},
        reduced_motion="reduce" if reduced else "no-preference",
    )
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    try:
        page.goto(live_server.url + url)
        check(page)
    finally:
        browser.close()


def _session(login, player):
    return login(player).cookies["sessionid"].value


def test_reduced_motion_picks_without_motion(
    transactional_db,
    live_server,
    club,
    character,
    player,
    login,
    one_pick,  # noqa: F811
):
    from playwright.sync_api import sync_playwright

    def check(page):
        page.locator(".wm-option-card", has_text="Athletics").click()
        face = page.locator(".wm-option-card__input:checked + .wm-option-card__face")
        style = face.evaluate(
            "e => { const s = getComputedStyle(e);"
            " return [s.transitionDuration, s.animationName, s.transform]; }"
        )
        assert style == ["0s", "none", "none"]
        page.evaluate(
            "window.addEventListener('submit', e =>"
            " sessionStorage.setItem('held', String(e.defaultPrevented)))"
        )
        page.locator("[data-hand-submit]").click()
        page.wait_for_url("**/choices/cards/done/")
        assert page.evaluate("sessionStorage.getItem('held')") == "false"

    sid = _session(login, player)
    url = _pick_url(club, character, one_pick)
    with sync_playwright() as pw:
        _run(pw, live_server, sid, url, True, check)
    assert CharacterChoice.objects.get().skill == "athletics"


def test_confirm_slides_then_saves(
    transactional_db,
    live_server,
    club,
    character,
    player,
    login,
    one_pick,  # noqa: F811
):
    from playwright.sync_api import expect, sync_playwright

    def check(page):
        card = page.locator(".wm-option-card", has_text="Athletics")
        card.click()
        page.locator("[data-hand-submit]").click(no_wait_after=True)
        expect(card).to_have_class(__import__("re").compile("wm-option-card--sent"))
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        page.wait_for_url("**/choices/cards/done/")

    sid = _session(login, player)
    url = _pick_url(club, character, one_pick)
    with sync_playwright() as pw:
        _run(pw, live_server, sid, url, False, check)
    assert CharacterChoice.objects.get().skill == "athletics"


def test_confirm_submits_when_animation_does_not_end(
    transactional_db,
    live_server,
    club,
    character,
    player,
    login,
    one_pick,  # noqa: F811
):
    def check(page):
        page.evaluate(
            "document.styleSheets[0].insertRule("
            "'.wm-option-card--sent .wm-option-card__face"
            " { animation-duration: 10s !important; }', 0)"
        )
        page.locator(".wm-option-card", has_text="Athletics").click()
        page.locator("[data-hand-submit]").click(no_wait_after=True)
        page.wait_for_url("**/choices/cards/done/", timeout=2000)

    from playwright.sync_api import sync_playwright

    sid = _session(login, player)
    url = _pick_url(club, character, one_pick)
    with sync_playwright() as pw:
        _run(pw, live_server, sid, url, False, check)
    assert CharacterChoice.objects.count() == 1


def test_double_tap_sends_once(
    transactional_db,
    live_server,
    club,
    character,
    player,
    login,
    one_pick,  # noqa: F811
):
    from playwright.sync_api import sync_playwright

    posts = []

    def check(page):
        page.on(
            "request",
            lambda r: (
                posts.append(r) if r.method == "POST" and "preview=" not in r.post_data else None
            ),
        )
        page.locator(".wm-option-card", has_text="Athletics").click()
        button = page.locator("[data-hand-submit]")
        button.click(no_wait_after=True)
        button.click(no_wait_after=True, force=True)
        page.wait_for_url("**/choices/cards/done/")

    sid = _session(login, player)
    url = _pick_url(club, character, one_pick)
    with sync_playwright() as pw:
        _run(pw, live_server, sid, url, False, check)
    assert len(posts) == 1
    assert CharacterChoice.objects.count() == 1
