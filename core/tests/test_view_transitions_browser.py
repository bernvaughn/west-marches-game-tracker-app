"""Check the page cross-fade rule and the bar names in a real browser (U970)."""

import pytest

pytestmark = [pytest.mark.story("U970"), pytest.mark.browser]

HAS_RULE = """() => {
  const walk = (rules) => [...rules].some(
    (r) => r instanceof CSSViewTransitionRule || (r.cssRules && walk(r.cssRules)));
  return [...document.styleSheets].some((s) => { try { return walk(s.cssRules); }
    catch (e) { return false; } });
}"""
NAME = "(sel) => getComputedStyle(document.querySelector(sel)).viewTransitionName"


@pytest.mark.parametrize("width", [390, 1280])
@pytest.mark.parametrize("reduced", [False, True])
def test_bars_are_named_and_rule_is_loaded(
    width, reduced, transactional_db, live_server, club, player, login
):
    from playwright.sync_api import sync_playwright

    session_id = login(player).cookies["sessionid"].value
    urls = [f"/c/{club.slug}/", "/"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(
                viewport={"width": width, "height": 844},
                reduced_motion="reduce" if reduced else "no-preference",
            )
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            for url in urls:
                page.goto(live_server.url + url)
                assert page.evaluate(NAME, ".site-header") == "wm-top-bar"
                if width < 768 and url != "/":
                    assert page.evaluate(NAME, ".wm-bottom-bar") == "wm-bottom-bar"
                matches = page.evaluate(
                    "matchMedia('(prefers-reduced-motion: no-preference)').matches"
                )
                assert matches is (not reduced)
                if not reduced:
                    assert page.evaluate(HAS_RULE)
        finally:
            browser.close()
