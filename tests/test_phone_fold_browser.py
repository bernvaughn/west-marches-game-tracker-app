"""Browser tests for phone_fold.js: row limit and section fold (U904)."""

import pytest

pytestmark = [pytest.mark.browser, pytest.mark.story("U904")]

PHONE = {"width": 320, "height": 568}
DESKTOP = {"width": 1280, "height": 800}
VIEWPORTS = [PHONE, DESKTOP]

SETUP_JS = """([html]) => {
  const root = document.createElement("div");
  root.id = "probe-root";
  root.innerHTML = html;
  document.body.appendChild(root);
  document.dispatchEvent(new Event("htmx:afterSettle"));
}"""


def _table(rows, limit=10):
    body = "".join(f'<tr><td data-label="n">r{i}</td></tr>' for i in range(1, rows + 1))
    return (
        '<div class="wm-table-scroll"><table class="wm-stack-table"><tbody id="b" '
        f'data-wm-phone-limit="{limit}">{body}</tbody></table></div>'
    )


FOLD = (
    '<section id="f" data-wm-phone-fold><h2 id="h">Notes</h2><div id="body">{inner}</div></section>'
)


def _open(pw, viewport, live_server, html, **kwargs):
    browser = pw.chromium.launch()
    page = browser.new_context(viewport=viewport, **kwargs).new_page()
    page.goto(live_server.url + "/accounts/login/")
    page.evaluate(SETUP_JS, [html])
    return browser, page


def _visible_rows(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('#b tr')].filter(r => r.offsetParent !== null).length"
    )


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_row_limit(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(pw, viewport, live_server, _table(12))
        button = page.locator("[data-wm-phone-more]")
        if viewport is PHONE:
            assert _visible_rows(page) == 10
            assert button.inner_text() == "Show all 12 rows"
            assert button.bounding_box()["height"] >= 44
            button.click()
            assert _visible_rows(page) == 12
            assert button.count() == 0
            assert page.evaluate("() => document.activeElement.textContent") == "r11"
        else:
            assert _visible_rows(page) == 12
            assert button.count() == 0
        browser.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_row_limit_with_few_rows(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(pw, viewport, live_server, _table(10))
        assert _visible_rows(page) == 10
        assert page.locator("[data-wm-phone-more]").count() == 0
        browser.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_fold_toggles(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(pw, viewport, live_server, FOLD.format(inner="<p>Text</p>"))
        toggle = page.locator("[data-wm-phone-fold-toggle]")
        if viewport is PHONE:
            assert not page.locator("#body").is_visible()
            assert toggle.get_attribute("aria-expanded") == "false"
            assert toggle.bounding_box()["height"] >= 44
            toggle.click()
            assert page.locator("#body").is_visible()
            assert toggle.get_attribute("aria-expanded") == "true"
            toggle.click()
            assert not page.locator("#body").is_visible()
        else:
            assert page.locator("#body").is_visible()
            assert toggle.count() == 0
        browser.close()


def test_fold_with_error_starts_open(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        inner = '<input class="is-invalid"><div class="invalid-feedback">Bad</div>'
        browser, page = _open(pw, PHONE, live_server, FOLD.format(inner=inner))
        assert page.locator("#body").is_visible()
        assert page.locator("[data-wm-phone-fold-toggle]").get_attribute("aria-expanded") == "true"
        browser.close()


def test_fold_with_hash_target_starts_open(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_context(viewport=PHONE).new_page()
        page.goto(live_server.url + "/accounts/login/#goal")
        page.evaluate(SETUP_JS, [FOLD.format(inner='<p id="goal">Goal</p>')])
        assert page.locator("#goal").is_visible()
        assert page.locator("[data-wm-phone-fold-toggle]").get_attribute("aria-expanded") == "true"
        browser.close()


def test_print_shows_everything(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(pw, PHONE, live_server, _table(12) + FOLD.format(inner="<p>Text</p>"))
        page.emulate_media(media="print")
        assert _visible_rows(page) == 12
        assert page.locator("#body").is_visible()
        assert not page.locator("[data-wm-phone-more]").is_visible()
        browser.close()


def test_no_script_shows_everything(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    page_html = (
        '<!doctype html><link rel="stylesheet" href="/static/css/components.css"><body>'
        + _table(12)
        + FOLD.format(inner="<p>Text</p>")
    )
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_context(viewport=PHONE, java_script_enabled=False).new_page()
        page.route(
            "**/__nojs_probe/**",
            lambda route: route.fulfill(status=200, content_type="text/html", body=page_html),
        )
        page.goto(live_server.url + "/__nojs_probe/")
        assert _visible_rows(page) == 12
        assert page.locator("#body").is_visible()
        browser.close()


def test_rotating_sideways_shows_everything(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(pw, PHONE, live_server, _table(12) + FOLD.format(inner="<p>Text</p>"))
        assert _visible_rows(page) == 10
        page.set_viewport_size({"width": 844, "height": 390})
        page.wait_for_function("() => !document.querySelector('[data-wm-phone-more]')")
        assert _visible_rows(page) == 12
        assert page.locator("#body").is_visible()
        assert page.locator("[data-wm-phone-fold-toggle]").count() == 0
        browser.close()
