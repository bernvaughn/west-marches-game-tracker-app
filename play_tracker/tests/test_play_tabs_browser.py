"""Browser checks for the play copy tabs on phones and desktop. Run with ``-m browser``."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership
from play_tracker.tests import factories

CLIPPED = """els => els.filter(e => e.scrollWidth > e.clientWidth + 1
  || e.getBoundingClientRect().right > window.innerWidth + 1).map(e => e.textContent.trim())"""


def _session_id(player):
    client = Client()
    client.force_login(player)
    return client.cookies["sessionid"].value


def _open(pw, live_server, club, session_id, copy, width, query=""):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 800})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    path = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    page.goto(live_server.url + path + query)
    page.wait_for_load_state("networkidle")
    return browser, page


@pytest.mark.browser
@pytest.mark.story("U844")
@pytest.mark.parametrize("width", [390, 1280])
def test_tabs_and_strip_are_not_clipped(transactional_db, live_server, club, player, width):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, width)
        try:
            toggle = page.locator("[data-pc-ref-toggle]")
            if toggle.is_visible():
                toggle.click()
            assert page.eval_on_selector_all(".wm-pc-ref-cell", CLIPPED) == []
            for name in ("Track", "Stats", "Spells", "Features", "Items", "Notes"):
                tab = page.get_by_role("tab", name=name)
                tab.scroll_into_view_if_needed()
                assert tab.evaluate(
                    """tab => {
                      const bounds = tab.getBoundingClientRect();
                      const rail = tab.closest('[role="tablist"]').getBoundingClientRect();
                      return bounds.left >= rail.left - 1
                        && bounds.right <= rail.right + 1
                        && tab.scrollWidth <= tab.clientWidth + 1;
                    }"""
                )
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U844")
def test_arrow_keys_move_tabs_and_reload_keeps_the_tab(transactional_db, live_server, club, player):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, 390)
        try:
            page.get_by_role("tab", name="Track").focus()
            page.keyboard.press("ArrowRight")
            assert page.get_by_role("tab", name="Stats").get_attribute("aria-selected") == "true"
            page.get_by_role("tab", name="Stats").click()
            page.reload()
            page.wait_for_load_state("networkidle")
            assert "tab=stats" in page.url
            assert page.get_by_role("tab", name="Stats").get_attribute("aria-selected") == "true"
            assert page.get_by_role("heading", name="Saving throws").is_visible()
            page.get_by_role("tab", name="Features").focus()
            page.keyboard.press("ArrowRight")
            assert page.get_by_role("tab", name="Items").get_attribute("aria-selected") == "true"
            assert page.get_by_role("heading", name="Inventory").is_visible()
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U1765")
def test_play_copy_tab_scroll_cues(transactional_db, live_server, club, player):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, 375)
        try:
            strip = page.get_by_role("tablist")
            tabs = strip.get_by_role("tab")
            notes = tabs.last
            inside = """tab => {
                const frame = tab.parentElement.getBoundingClientRect();
                const box = tab.getBoundingClientRect();
                return box.left >= frame.left - 1 && box.right <= frame.right + 1;
            }"""
            assert strip.get_attribute("data-wm-more-end") is not None
            assert strip.get_attribute("data-wm-more-start") is None
            assert strip.evaluate("s => getComputedStyle(s).maskImage") != "none"
            assert tabs.evaluate_all("""tabs => {
                const edge = tabs[0].parentElement.getBoundingClientRect().right;
                return tabs.some(tab => {
                    const box = tab.getBoundingClientRect();
                    const fraction = (edge - box.left) / box.width;
                    return fraction >= 0.3 && fraction <= 0.7;
                });
            }""")

            notes.click()
            assert notes.evaluate(inside)
            assert strip.get_attribute("data-wm-more-start") is not None
            assert strip.get_attribute("data-wm-more-end") is None
            assert strip.evaluate("s => getComputedStyle(s).maskImage") != "none"

            page.goto(page.url.split("?")[0] + "?tab=notes")
            assert notes.get_attribute("aria-selected") == "true"
            assert notes.evaluate(inside)
            for width in (320, 375, 414):
                page.set_viewport_size({"width": width, "height": 812})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                assert tabs.evaluate_all("tabs => tabs.every(tab => tab.offsetHeight >= 44)")
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U2403")
def test_phone_shows_hit_points_first_and_remembers_the_fold(
    transactional_db, live_server, club, player
):
    from playwright.sync_api import sync_playwright

    membership = Membership.objects.get(user=player, club=club)
    wiz = factories.wizard(club, membership)
    copy = factories.make_play_copy(wiz)
    other = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, 375)
        try:
            toggle = page.locator("[data-pc-ref-toggle]")
            assert toggle.get_attribute("aria-expanded") == "false"
            assert toggle.get_attribute("aria-controls") == "pc-ref-body"
            assert not page.locator("#pc-ref-body").is_visible()
            for selector in (
                "#pc-hp-title",
                "[data-pc-hp]",
                "#pc-hp .wm-pc-hp-btn",
                '[role="tablist"]',
                "[data-pc-live]",
            ):
                box = page.locator(selector).first.bounding_box()
                assert box["y"] + box["height"] <= 800, selector
            toggle.focus()
            page.keyboard.press("Enter")
            assert toggle.get_attribute("aria-expanded") == "true"
            assert page.locator("#pc-ref-body").is_visible()
            page.reload()
            page.wait_for_load_state("networkidle")
            assert page.locator("#pc-ref-body").is_visible()
            page.goto(page.url.replace(f"/{copy.pk}/", f"/{other.pk}/"))
            assert not page.locator("#pc-ref-body").is_visible()
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U2403")
def test_wide_screen_has_no_fold(transactional_db, live_server, club, player):
    from playwright.sync_api import sync_playwright

    copy = factories.make_play_copy(
        factories.wizard(club, Membership.objects.get(user=player, club=club))
    )
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, 1280)
        try:
            assert not page.locator("[data-pc-ref-toggle]").is_visible()
            assert page.locator("#pc-ref-body").is_visible()
        finally:
            browser.close()
