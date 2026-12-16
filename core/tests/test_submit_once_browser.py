"""Browser tests for submit_once.js (U441)."""

import pytest

pytestmark = [pytest.mark.browser, pytest.mark.story("U441")]

PROBE = "/__submit_once_probe/"

FORM_JS = """([attrs, PROBE_URL]) => {
  const form = document.createElement("form");
  form.id = "probe";
  form.method = "post";
  form.action = PROBE_URL;
  form.setAttribute("data-submit-once", "");
  for (const [k, v] of Object.entries(attrs)) form.setAttribute(k, v);
  form.innerHTML = '<button type="submit" id="a" name="choice" value="a">A</button>' +
    '<button type="submit" id="b" name="choice" value="b">B</button>';
  document.body.appendChild(form);
  if (window.htmx) window.htmx.process(form);
}"""


def _open(pw, viewport, live_server, attrs):
    browser = pw.chromium.launch()
    page = browser.new_context(viewport=viewport).new_page()
    seen = []

    def handle(route):
        seen.append(route.request.post_data or "")
        route.fulfill(status=200, content_type="text/html", body="<html><body>ok</body></html>")

    page.route(f"**{PROBE}**", handle)
    page.goto(live_server.url + "/accounts/login/")
    page.evaluate(FORM_JS, [attrs, PROBE])
    return browser, page, seen


@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_second_submit_is_blocked_and_clicked_button_is_kept(
    viewport, transactional_db, live_server
):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(pw, viewport, live_server, {})
        page.evaluate(
            """() => { const f = document.getElementById("probe");
            const b = document.getElementById("b");
            f.requestSubmit(b); f.requestSubmit(b); }"""
        )
        page.wait_for_timeout(600)
        assert len(seen) == 1
        assert "choice=b" in seen[0]
        browser.close()


@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_buttons_come_back_after_pageshow(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(pw, viewport, live_server, {})
        page.evaluate(
            """() => { const f = document.getElementById("probe");
            f.addEventListener("submit", (e) => e.preventDefault());
            f.requestSubmit(document.getElementById("a")); }"""
        )
        page.wait_for_function("() => document.getElementById('b').disabled", timeout=3000)
        page.evaluate("() => window.dispatchEvent(new Event('pageshow'))")
        assert page.evaluate("() => !document.getElementById('a').disabled")
        assert page.evaluate("() => !document.getElementById('b').disabled")
        browser.close()


@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_htmx_form_posts_once_and_buttons_return(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(
            pw, viewport, live_server, {"hx-post": PROBE, "hx-swap": "none"}
        )
        page.evaluate("""() => { const f = document.getElementById("probe");
            const b = document.getElementById("b");
            f.requestSubmit(b); f.requestSubmit(b); }""")
        page.wait_for_function("() => !document.getElementById('b').disabled", timeout=5000)
        assert len(seen) == 1
        browser.close()
