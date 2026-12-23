"""Browser tests for submit_once.js (U441)."""

import pytest

pytestmark = [pytest.mark.browser]

PROBE = "/__submit_once_probe/"

FORM_JS = """([attrs, PROBE_URL]) => {
  const form = document.createElement("form");
  form.id = "probe";
  form.method = "post";
  form.action = PROBE_URL;
  if (!attrs["data-plain"]) form.setAttribute("data-submit-once", "");
  delete attrs["data-plain"];
  for (const [k, v] of Object.entries(attrs)) form.setAttribute(k, v);
  form.innerHTML = '<button type="submit" id="a" name="choice" value="a">A</button>' +
    '<button type="submit" id="b" name="choice" value="b">B</button>';
  document.body.appendChild(form);
  if (!document.querySelector("iframe[name=sink]")) {
    const fr = document.createElement("iframe"); fr.name = "sink"; document.body.appendChild(fr);
  }
  if (window.htmx) window.htmx.process(form);
}"""


def _open(pw, viewport, live_server, attrs, status=200, **ctx):
    browser = pw.chromium.launch()
    page = browser.new_context(viewport=viewport, **ctx).new_page()
    seen = []

    def handle(route):
        seen.append(route.request.post_data or "")
        route.fulfill(status=status, content_type="text/html", body="<html><body>ok</body></html>")

    page.route(f"**{PROBE}**", handle)
    page.goto(live_server.url + "/accounts/login/")
    page.evaluate(FORM_JS, [attrs, PROBE])
    return browser, page, seen


@pytest.mark.story("U441")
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


@pytest.mark.story("U441")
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


@pytest.mark.story("U441")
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


DESKTOP = {"width": 1280, "height": 800}
PHONE = {"width": 390, "height": 844}
DOUBLE = """() => { const f = document.getElementById("probe");
  const b = document.getElementById("b"); f.requestSubmit(b); f.requestSubmit(b); }"""


@pytest.mark.story("U971")
@pytest.mark.parametrize("viewport", [DESKTOP, PHONE])
def test_plain_post_form_is_busy_on_pressed_button_only(viewport, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(
            pw, viewport, live_server, {"data-plain": "1", "target": "sink"}
        )
        page.evaluate(DOUBLE)
        page.wait_for_timeout(300)
        assert len(seen) == 1
        assert "choice=b" in seen[0]
        assert page.evaluate(
            """() => { const a = document.getElementById("a"), b = document.getElementById("b");
            return b.classList.contains("wm-busy") && b.getAttribute("aria-busy") === "true"
              && a.disabled && !a.classList.contains("wm-busy"); }"""
        )
        browser.close()


@pytest.mark.story("U971")
def test_button_outside_form_is_disabled_too(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(pw, DESKTOP, live_server, {"data-plain": "1", "target": "sink"})
        page.evaluate(
            """() => { const o = document.createElement("button");
            o.id = "out"; o.setAttribute("form", "probe"); o.textContent = "Out";
            document.body.appendChild(o); }"""
        )
        page.evaluate(DOUBLE)
        page.wait_for_timeout(300)
        assert page.evaluate("() => document.getElementById('out').disabled")
        browser.close()


@pytest.mark.story("U971")
def test_get_form_and_no_busy_form_are_not_guarded(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(
            pw, DESKTOP, live_server, {"data-plain": "1", "target": "sink", "data-no-busy": ""}
        )
        page.evaluate(DOUBLE)
        page.wait_for_timeout(300)
        assert not page.evaluate("() => document.getElementById('b').disabled")
        browser.close()
        browser, page, seen = _open(
            pw, DESKTOP, live_server, {"data-plain": "1", "target": "sink", "method": "get"}
        )
        page.evaluate(DOUBLE)
        page.wait_for_timeout(300)
        assert not page.evaluate("() => document.getElementById('b').disabled")
        browser.close()


@pytest.mark.story("U971")
def test_htmx_button_released_after_error(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(
            pw,
            DESKTOP,
            live_server,
            {"data-plain": "1", "hx-post": PROBE, "hx-swap": "none"},
            status=500,
        )
        page.evaluate(DOUBLE)
        page.wait_for_function(
            "() => !document.getElementById('b').disabled"
            " && !document.getElementById('b').classList.contains('wm-busy')",
            timeout=5000,
        )
        assert len(seen) == 1
        browser.close()


@pytest.mark.story("U971")
def test_native_form_released_after_four_seconds(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(pw, DESKTOP, live_server, {"data-plain": "1", "target": "sink"})
        page.evaluate(
            """() => { const f = document.getElementById("probe");
            f.requestSubmit(document.getElementById("b")); }"""
        )
        page.wait_for_timeout(300)
        assert page.evaluate("() => document.getElementById('b').disabled")
        page.wait_for_function("() => !document.getElementById('b').disabled", timeout=6000)
        assert not page.evaluate("() => document.getElementById('b').classList.contains('wm-busy')")
        browser.close()


@pytest.mark.story("U971")
def test_prevented_submit_does_not_become_busy(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(pw, DESKTOP, live_server, {"data-plain": "1", "target": "sink"})
        page.evaluate(
            """() => { const f = document.getElementById("probe");
            f.addEventListener("submit", (e) => e.preventDefault());
            f.requestSubmit(document.getElementById("a")); }"""
        )
        page.wait_for_timeout(300)
        assert not page.evaluate("() => document.getElementById('b').disabled")
        browser.close()


@pytest.mark.story("U971")
def test_change_triggered_htmx_form_is_not_disabled(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(
            pw,
            DESKTOP,
            live_server,
            {"data-plain": "1", "hx-post": PROBE, "hx-trigger": "change", "hx-swap": "none"},
        )
        page.evaluate(
            """() => { const f = document.getElementById("probe");
            const s = document.createElement("select"); s.name = "q";
            s.innerHTML = '<option value="1">1</option><option value="2">2</option>';
            f.appendChild(s); s.value = "2";
            s.dispatchEvent(new Event("change", {bubbles: true})); }"""
        )
        page.wait_for_timeout(100)
        assert not page.evaluate("() => document.getElementById('a').disabled")
        browser.close()


@pytest.mark.story("U971")
@pytest.mark.parametrize(
    "reduced,expected", [("reduce", "none"), ("no-preference", "wm-busy-spin")]
)
def test_spinner_respects_reduced_motion(reduced, expected, transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page, seen = _open(
            pw, DESKTOP, live_server, {"data-plain": "1", "target": "sink"}, reduced_motion=reduced
        )
        page.evaluate(DOUBLE)
        page.wait_for_timeout(300)
        name = page.evaluate(
            "() => getComputedStyle(document.getElementById('b'), '::after').animationName"
        )
        assert name == expected
        browser.close()
