"""Browser tests for in_place.js: focus return by key and the flash class (U962)."""

import pytest

pytestmark = [pytest.mark.browser, pytest.mark.story("U962")]

PROBE = "/__in_place_probe/"
VIEWPORTS = [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]

SETUP_JS = """([url]) => {
  const root = document.createElement("div");
  root.id = "probe-root";
  root.innerHTML =
    '<div id="block" hx-post="' + url + '" hx-trigger="click" hx-swap="outerHTML">' +
    '<button type="button" id="old" data-wm-focus-key="a">Buy</button></div>' +
    '<div id="other"></div>';
  document.body.appendChild(root);
  window.htmx.process(root);
}"""


def _open(pw, viewport, live_server, body, reduced=False):
    browser = pw.chromium.launch()
    kwargs = {"viewport": viewport}
    if reduced:
        kwargs["reduced_motion"] = "reduce"
    page = browser.new_context(**kwargs).new_page()
    page.route(
        f"**{PROBE}**",
        lambda route: route.fulfill(status=200, content_type="text/html", body=body),
    )
    page.goto(live_server.url + "/accounts/login/")
    page.evaluate(SETUP_JS, [PROBE])
    return browser, page


def _swap(page):
    page.click("#old")
    page.wait_for_function("() => !document.getElementById('old')?.isConnected")


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_focus_returns_to_same_key(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    body = '<div id="block"><button type="button" id="new" data-wm-focus-key="a">Buy</button></div>'
    with sync_playwright() as pw:
        browser, page = _open(pw, viewport, live_server, body)
        _swap(page)
        page.wait_for_function("() => document.activeElement?.id === 'new'")
        browser.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_focus_falls_back_to_heading(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    body = '<div id="block"><h2 id="head">Done</h2></div>'
    with sync_playwright() as pw:
        browser, page = _open(pw, viewport, live_server, body)
        _swap(page)
        page.wait_for_function("() => document.activeElement?.id === 'head'")
        assert (
            page.evaluate("() => document.getElementById('head').getAttribute('tabindex')") == "-1"
        )
        browser.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_unkeyed_focus_forgets_old_key(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    body = '<div id="block"><button type="button" id="new" data-wm-focus-key="a">Buy</button></div>'
    with sync_playwright() as pw:
        browser, page = _open(pw, viewport, live_server, body)
        page.focus("#old")
        page.evaluate(
            """() => { const b = document.createElement("button"); b.id = "plain";
            document.getElementById("other").appendChild(b);
            const blk = document.getElementById("block");
            blk.setAttribute("hx-trigger", "go"); window.htmx.process(blk); }"""
        )
        page.focus("#plain")
        page.evaluate("() => window.htmx.trigger(document.getElementById('block'), 'go')")
        page.wait_for_function("() => document.getElementById('new') !== null")
        assert page.evaluate("() => document.activeElement.id") == "plain"
        browser.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_other_block_swap_leaves_focus(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(pw, viewport, live_server, "<p>x</p>")
        page.focus("#old")
        page.evaluate(
            """(url) => { const o = document.getElementById("other");
            o.setAttribute("hx-get", url); o.setAttribute("hx-trigger", "go");
            window.htmx.process(o); window.htmx.trigger(o, "go"); }""",
            PROBE,
        )
        page.wait_for_function("() => document.getElementById('other').textContent === 'x'")
        assert page.evaluate("() => document.activeElement.id") == "old"
        browser.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_flash_class_added_then_removed(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    body = '<div id="block"><p id="row" data-wm-flash>Row</p></div>'
    with sync_playwright() as pw:
        browser, page = _open(pw, viewport, live_server, body)
        page.click("#old")
        page.wait_for_function(
            "() => document.getElementById('row')?.classList.contains('wm-flash')"
        )
        page.wait_for_function(
            "() => !document.getElementById('row').classList.contains('wm-flash')"
        )
        browser.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_flash_has_no_animation_with_reduced_motion(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    body = '<div id="block"><p id="row" class="wm-flash">Row</p></div>'
    with sync_playwright() as pw:
        browser, page = _open(pw, viewport, live_server, body, reduced=True)
        page.click("#old")
        page.wait_for_selector("#row")
        name = page.evaluate("() => getComputedStyle(document.getElementById('row')).animationName")
        assert name == "none"
        browser.close()
