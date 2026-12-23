"""Browser tests for coin unit tooltips (U986).

The page is a static fixture on a fake origin with the real coin filter output,
coin CSS, Bootstrap and tooltips.js. No live_server and no database needed.
"""

from pathlib import Path

import pytest
from django.template import Context, Template
from playwright.sync_api import sync_playwright

ORIGIN = "http://fixture.test"
BASE_DIR = Path(__file__).resolve().parents[2]
BOOTSTRAP_JS = "/static/vendor/bootstrap-5.3.3/js/bootstrap.bundle.min.js"
BOOTSTRAP_CSS = "/static/vendor/bootswatch-5.3.3/journal/bootstrap.min.css"


def _html():
    amount = Template("{% load coins %}{{ v|coins }}").render(Context({"v": 12_345}))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{BOOTSTRAP_CSS}">
<link rel="stylesheet" href="/static/css/tokens.css">
<link rel="stylesheet" href="/static/css/coins.css">
<script src="{BOOTSTRAP_JS}" defer></script>
<script src="/static/js/tooltips.js" defer></script></head>
<body><p id="plain">Price: {amount}</p>
<p><a id="link" href="/next/">{amount}</a></p>
<p id="elsewhere">Elsewhere</p></body></html>"""


def _serve(page):
    def serve(route):
        path = BASE_DIR / route.request.url.split(ORIGIN)[1].lstrip("/")
        if path.is_file():
            kind = "text/javascript" if path.suffix == ".js" else "text/css"
            route.fulfill(path=path, content_type=kind)
        else:
            route.abort()

    page.route(f"{ORIGIN}/static/**", serve)
    page.route(f"{ORIGIN}/next/", lambda r: r.fulfill(body="next", content_type="text/html"))
    page.route(f"{ORIGIN}/", lambda r: r.fulfill(body=_html(), content_type="text/html"))
    page.goto(f"{ORIGIN}/")
    page.wait_for_function("!!(window.bootstrap && window.bootstrap.Tooltip)")


@pytest.mark.browser
@pytest.mark.story("U986")
def test_hover_shows_full_name():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_context().new_page()
        try:
            _serve(page)
            page.hover("#plain .coin-gp .wm-coin-unit")
            page.wait_for_selector(".tooltip.show", timeout=3000)
            assert "gold pieces" in page.inner_text(".tooltip")
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U986")
def test_tap_shows_and_second_tap_or_elsewhere_hides():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(has_touch=True, viewport={"width": 390, "height": 800})
        page = context.new_page()
        try:
            _serve(page)
            unit = "#plain .coin-gp .wm-coin-unit"
            page.tap(unit)
            page.wait_for_selector(".tooltip.show", timeout=3000)
            page.tap(unit)
            page.wait_for_selector(".tooltip.show", state="detached", timeout=3000)
            page.tap(unit)
            page.wait_for_selector(".tooltip.show", timeout=3000)
            page.tap("#elsewhere")
            page.wait_for_selector(".tooltip.show", state="detached", timeout=3000)
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U986")
def test_unit_is_not_a_tab_stop_and_layout_is_plain():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_context().new_page()
        try:
            _serve(page)
            for _ in range(6):
                page.keyboard.press("Tab")
                assert not page.evaluate("document.activeElement.closest('.wm-coin-unit') !== null")
            hidden = page.locator("#plain .coin-gp .visually-hidden").bounding_box()
            assert hidden["width"] <= 1 and hidden["height"] <= 1
            line = page.evaluate(
                "[document.querySelector('#plain .coin-gp').getBoundingClientRect().height,"
                "parseFloat(getComputedStyle(document.querySelector('#plain')).lineHeight)]"
            )
            assert line[0] <= line[1] + 1
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U986")
def test_click_on_unit_inside_link_still_follows_link():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_context().new_page()
        try:
            _serve(page)
            page.click("#link .coin-gp .wm-coin-unit")
            page.wait_for_url(f"{ORIGIN}/next/")
        finally:
            browser.close()
