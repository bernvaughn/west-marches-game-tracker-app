"""Browser tests for the coin spinner (S2).

Tests run against a static HTML fixture served by page.route on a fake
origin. No live_server and no database needed.

Covers: wheel count, no leading zeros, settle order and time, reduced
motion, aria-live text, replay, htmx swap, modal, coin-only bag, bad JSON.
"""

from pathlib import Path

import pytest
from browser_env import wait_for_expression
from playwright.sync_api import sync_playwright

FIXTURE_ORIGIN = "http://fixture.test"

COIN_SPINNER_JS = "/static/js/coin_spinner.js"
CONTAINER_FANFARE_JS = "/static/js/container_fanfare.js"
COIN_SPINNER_CSS = "/static/css/coin_spinner.css"
CONTAINER_FANFARE_CSS = "/static/css/container_fanfare.css"
HTMX_JS = "/static/htmx.min.js"

COIN_PARTS = '[["gp",537],["sp",3],["cp",1]]'

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent


def _read_static(name):
    """Read a static file from disk."""
    return (BASE_DIR / name.lstrip("/")).read_text()


def _fixture_html(
    with_items=False,
    bad_parts=False,
    no_script=False,
    no_coins=False,
    with_htmx=False,
    modal=False,
):
    parts = "not-json-at-all" if bad_parts else COIN_PARTS
    if no_coins:
        parts = ""
    coins_block = ""
    if not no_coins:
        coins_block = f"""
    <div data-wm-coins data-wm-coins-cp="53731" data-wm-coin-parts='{parts}'>
      <p data-wm-coins-text>+537 gp 3 sp 1 cp</p>
      <div data-wm-coin-wheels aria-hidden="true"></div>
    </div>
"""
    # Always include a reveal container so container_fanfare.js init proceeds.
    if with_items:
        items_html = """
    <div data-wm-reveal>
      <ul>
        <li data-wm-reveal-item>+1 Sword</li>
      </ul>
    </div>
"""
    else:
        items_html = """
    <div data-wm-reveal></div>
"""
    script_tags = ""
    if not no_script:
        script_tags = f"""
    <link rel="stylesheet" href="{COIN_SPINNER_CSS}">
    <link rel="stylesheet" href="{CONTAINER_FANFARE_CSS}">
    <script src="/static/js/coin_units.js" defer></script>
    <script src="{COIN_SPINNER_JS}" defer></script>
    <script src="{CONTAINER_FANFARE_JS}" defer></script>
"""
    if with_htmx:
        script_tags += f'<script src="{HTMX_JS}" defer></script>'
    modal_html = ""
    if modal:
        modal_html = """
    <div class="modal fade" id="app-modal">
      <div class="modal-content"></div>
    </div>
"""
    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Coin spinner fixture</title>{script_tags}</head>
<body style="font-family: system-ui, sans-serif;">
{modal_html}
  <div data-fanfare data-container-icon="📦">
{coins_block}{items_html}
    <p class="visually-hidden" role="status" aria-live="polite" data-wm-live></p>
  </div>
</body>
</html>"""


def _serve_static(page):
    """Serve static JS/CSS files from disk."""

    def serve(route):
        url_path = route.request.url.split(FIXTURE_ORIGIN)[1]
        file_path = BASE_DIR / url_path.lstrip("/")
        if file_path.is_file():
            content_type = "text/javascript" if file_path.suffix == ".js" else "text/css"
            route.fulfill(path=file_path, content_type=content_type)
        else:
            route.abort()

    page.route(f"{FIXTURE_ORIGIN}/static/**", serve)


def _serve_fixture(page, html_content, path="/"):
    page.route(
        f"{FIXTURE_ORIGIN}{path}",
        lambda route: route.fulfill(body=html_content, content_type="text/html"),
    )


def _goto_fixture(page, html_content):
    _serve_static(page)
    _serve_fixture(page, html_content)
    page.goto(f"{FIXTURE_ORIGIN}/")
    page.wait_for_load_state("networkidle")


# ----------------------------------------------------------------------
# Test 1: Wheel count and no leading zeros
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_wheel_count_and_no_leading_zeros():
    """537 gp 3 sp 1 cp gives 3+1+1 wheels in 3 groups; 0 gives one wheel."""
    html = _fixture_html()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            _goto_fixture(page, html)
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)

            groups = page.locator("[data-wm-coin-wheels] .wm-coin-group")
            assert groups.count() == 3, f"expected 3 groups, got {groups.count()}"

            assert groups.nth(0).locator(".wm-coin-wheel").count() == 3
            assert groups.nth(1).locator(".wm-coin-wheel").count() == 1
            assert groups.nth(2).locator(".wm-coin-wheel").count() == 1

            # Unit labels present
            assert groups.evaluate_all(
                "(groups) => groups.map(group => group.dataset.wmCoinUnit)"
            ) == ["gp", "sp", "cp"]
            units = groups.locator(".wm-coin-unit")
            assert units.locator('[aria-hidden="true"]').all_text_contents() == ["gp", "sp", "cp"]
            assert units.evaluate_all("(els) => els.map(el => el.title)") == [
                "gold pieces",
                "silver pieces",
                "copper pieces",
            ]

            # Print uses the text amount instead of the wheels.
            page.emulate_media(media="print")
            text = page.locator("[data-wm-coins-text]")
            assert text.evaluate("(el) => getComputedStyle(el).clipPath") == "none"
            assert text.is_visible()
            assert page.locator("[data-wm-coin-wheels]").is_hidden()
        finally:
            browser.close()


@pytest.mark.browser
def test_zero_amount_gives_one_wheel():
    """0 amount gives one wheel."""
    html = _fixture_html().replace(COIN_PARTS, '[["gp",0]]')
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            _goto_fixture(page, html)
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)

            wheels = page.locator("[data-wm-coin-wheels] .wm-coin-wheel")
            assert wheels.count() == 1, f"expected 1 wheel, got {wheels.count()}"
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 2: Settle order and time
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_settle_order_and_time():
    """Wheels settle left to right; each animation ends at or below 1.5 s
    from play start, measured via getAnimations() endTime."""
    html = _fixture_html()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            _goto_fixture(page, html)
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)

            # Measure from play start: read animation endTime right after load.
            timing = page.evaluate("""() => {
              const wheels = document.querySelectorAll('.wm-coin-wheel');
              const strips = Array.from(wheels).map(w => w.querySelector('.wm-coin-strip'));
              const anims = strips.map(s => s.getAnimations ? s.getAnimations()[0] : null);
              return anims.map(a => a ? a.effect.getComputedTiming().endTime : null);
            }""")

            assert timing == [600, 700, 800, 900, 1000]
            easing = page.locator(".wm-coin-strip").evaluate_all(
                "(strips) => strips.map(strip => "
                "strip.getAnimations()[0].effect.getTiming().easing)"
            )
            assert easing == ["cubic-bezier(0.2, 0.7, 0.2, 1)"] * 5

            # Final digits match the parts: 5,3,7 / 3 / 1
            expected = ["5", "3", "7", "3", "1"]
            digits = page.evaluate("""() => {
              return Array.from(document.querySelectorAll('.wm-coin-wheel'))
                .map(w => w.getAttribute('data-wm-digit'));
            }""")
            assert digits == expected, f"digit attributes don't match: {digits} vs {expected}"

        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 2b: Settle cap with many wheels
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_settle_cap_with_many_wheels():
    """11 wheels still settle within 1.5 s from play start, strictly left to right."""
    parts = '[["pp",123456],["gp",789],["sp",5],["cp",3]]'
    html = _fixture_html().replace(COIN_PARTS, parts)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            _goto_fixture(page, html)
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)

            groups = page.locator("[data-wm-coin-wheels] .wm-coin-group")
            assert groups.count() == 4
            total_wheels = sum(
                groups.nth(i).locator(".wm-coin-wheel").count() for i in range(groups.count())
            )
            assert total_wheels == 11, f"expected 11 wheels, got {total_wheels}"

            # Measure from play start using animation endTime
            timing = page.evaluate("""() => {
              const wheels = document.querySelectorAll('.wm-coin-wheel');
              const strips = Array.from(wheels).map(w => w.querySelector('.wm-coin-strip'));
              const anims = strips.map(s => s.getAnimations ? s.getAnimations()[0] : null);
              return anims.map(a => a ? a.effect.getComputedTiming().endTime : null);
            }""")

            assert timing == [600 + i * 90 for i in range(11)]
            assert len(timing) == 11, f"expected 11 animations, got {len(timing)}"
            assert all(t is not None and t <= 1500 for t in timing), (
                f"some endTime exceeds 1500 ms: {timing}"
            )
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 2c: Wheel shows the right digit
# ----------------------------------------------------------------------


# ----------------------------------------------------------------------
# Test 2c: Wheel shows the right digit
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_wheel_shows_right_digit():
    """Each wheel shows the wanted digit, in reduced motion and after an
    animated settle. Probes the visible cell whose bounding box contains
    the wheel's vertical center. Also checks no slivers (exactly one cell
    overlaps the wheel window)."""
    html = _fixture_html()
    expected_digits = ["5", "3", "7", "3", "1"]

    for reduced in (True, False):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context(reduced_motion="reduce" if reduced else None)
            page = context.new_page()
            try:
                _goto_fixture(page, html)
                page.wait_for_selector("[data-wm-coins-built]", timeout=5000)

                if reduced:
                    page.wait_for_selector("[data-wm-coins-state]", timeout=10000)
                else:
                    # Wait for all animations to complete
                    page.wait_for_selector("[data-wm-coins-state]", timeout=10000)

                # Probe each wheel: find the cell whose bounding box center
                # lies inside the wheel's vertical bounds. That cell's text
                # must equal the wanted digit. Exactly one cell must overlap.
                visible = page.evaluate("""() => {
                  const wheels = document.querySelectorAll('.wm-coin-wheel');
                  return Array.from(wheels).map(w => {
                    const wrect = w.getBoundingClientRect();
                    const wcy = wrect.top + wrect.height / 2;
                    const strip = w.querySelector('.wm-coin-strip');
                    let visibleCell = null;
                    let overlapCount = 0;
                    strip.querySelectorAll('.wm-coin-cell').forEach(cell => {
                      const crect = cell.getBoundingClientRect();
                      const ccy = crect.top + crect.height / 2;
                      if (ccy >= wrect.top && ccy <= wrect.bottom) {
                        overlapCount += 1;
                        visibleCell = cell.textContent;
                      }
                    });
                    return { digit: visibleCell, overlaps: overlapCount };
                  });
                }""")

                for i, (exp, got) in enumerate(zip(expected_digits, visible, strict=False)):
                    assert got["digit"] == exp, (
                        f"reduced={reduced}: wheel {i} shows {got['digit']} != {exp}"
                    )
                    assert got["overlaps"] == 1, (
                        f"reduced={reduced}: wheel {i} has "
                        f"{got['overlaps']} cells overlapping (want 1)"
                    )

            finally:
                browser.close()


# ----------------------------------------------------------------------
# Test 2d: No digit clipping
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_no_digit_clipping():
    """Wheel width is sufficient to show each digit without clipping.
    For each wheel, the cell's text width must be <= wheel clientWidth."""
    html = _fixture_html()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            _goto_fixture(page, html)
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)
            page.wait_for_selector("[data-wm-coins-state]", timeout=10000)

            # For each wheel, find the visible cell and compare its text
            # width with the wheel's clientWidth. Text width must be <= clientWidth.
            result = page.evaluate("""() => {
              const wheels = document.querySelectorAll('.wm-coin-wheel');
              return Array.from(wheels).map(w => {
                const wrect = w.getBoundingClientRect();
                const wcy = wrect.top + wrect.height / 2;
                const strip = w.querySelector('.wm-coin-strip');
                let visibleCell = null;
                strip.querySelectorAll('.wm-coin-cell').forEach(cell => {
                  const crect = cell.getBoundingClientRect();
                  const ccy = crect.top + crect.height / 2;
                  if (ccy >= wrect.top && ccy <= wrect.bottom) {
                    visibleCell = cell;
                  }
                });
                if (!visibleCell) return { ok: false, reason: 'no visible cell' };
                // Create a temporary span to measure text width
                const measure = document.createElement('span');
                measure.style.visibility = 'hidden';
                measure.style.position = 'absolute';
                measure.style.font = window.getComputedStyle(visibleCell).font;
                measure.textContent = visibleCell.textContent;
                document.body.appendChild(measure);
                const textWidth = measure.getBoundingClientRect().width;
                document.body.removeChild(measure);
                const clientWidth = w.clientWidth;
                return { ok: textWidth <= clientWidth, textWidth, clientWidth };
              });
            }""")

            for i, r in enumerate(result):
                assert r["ok"], (
                    f"wheel {i}: text width {r['textWidth']:.1f}px > "
                    f"wheel clientWidth {r['clientWidth']:.1f}px"
                )
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 3: Reduced motion
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_reduced_motion_shows_final_at_once():
    """With prefers-reduced-motion, wheels show final digits at once, no spin."""
    html = _fixture_html()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(reduced_motion="reduce")
        page = context.new_page()
        try:
            _goto_fixture(page, html)
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)

            # No animations running
            anim_count = page.evaluate("""() => {
              let n = 0;
              document.querySelectorAll('.wm-coin-strip').forEach(s => {
                n += s.getAnimations ? s.getAnimations().length : 0;
              });
              return n;
            }""")
            assert anim_count == 0, f"expected no animations, got {anim_count}"

            # Wheels settled
            states = page.evaluate("""() => {
              return Array.from(document.querySelectorAll('.wm-coin-wheel'))
                .map(w => w.getAttribute('data-wm-wheel-state'));
            }""")
            assert all(s == "settled" for s in states), f"not all settled: {states}"

            # Coins state settled
            coins_state = page.evaluate("""() => {
              return document.querySelector('[data-wm-coins]').getAttribute('data-wm-coins-state');
            }""")
            assert coins_state == "settled"
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 4: aria-live text
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_aria_live_announces_amount():
    """Live region announces the coin amount; the clipped text stays accessible."""
    html = _fixture_html()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            _goto_fixture(page, html)
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)

            # Wait for live text to be populated
            wait_for_expression(
                page,
                'document.querySelector("[data-wm-live]").textContent.includes("You received")',
                timeout=5.0,
            )
            live = page.locator("[data-wm-live]")
            assert "You received 537 gp 3 sp 1 cp." in live.text_content()

            text = page.locator("[data-wm-coins-text]")
            assert text.evaluate("(el) => getComputedStyle(el).clipPath") == "inset(50%)"
            assert "537 gp 3 sp 1 cp" in page.locator("[data-wm-coins]").aria_snapshot()
        finally:
            browser.close()


@pytest.mark.browser
def test_text_visible_without_js():
    """Without JS, the coin text stays visible even with the spinner CSS."""
    html = _fixture_html()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(java_script_enabled=False)
        page = context.new_page()
        try:
            _goto_fixture(page, html)
            text = page.locator("[data-wm-coins-text]")
            assert text.is_visible()
            assert "537 gp 3 sp 1 cp" in text.text_content()

            # No wheels built without JS
            wheels = page.locator("[data-wm-coin-wheels] .wm-coin-wheel")
            assert wheels.count() == 0
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 5: Replay
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_replay_replays_spinner_no_fetch():
    """Replay button replays the spinner; no server requests after click.
    Uses the real button created by container_fanfare.js. Asserts state goes
    unset then settled, and that new animations run."""
    html = _fixture_html()
    requests = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            page.on("request", lambda req: requests.append(req))
            _goto_fixture(page, html)
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)
            page.wait_for_selector("[data-wm-fanfare-replay]", timeout=5000)

            # Wait for initial settle
            page.wait_for_selector("[data-wm-coins-state]", timeout=10000)

            # The one button reads Skip during the reveal and Replay once it is done.
            page.wait_for_selector(
                '[data-wm-fanfare-replay][data-wm-fanfare-state="done"]', timeout=10000
            )

            # Clear request tracking
            requests.clear()

            # Click the REAL replay button (created by container_fanfare.js)
            # and watch data-wm-coins-state go unset then settled
            page.click("[data-wm-fanfare-replay]")

            # State should go unset (cleared at start of play)
            wait_for_expression(
                page,
                '!document.querySelector("[data-wm-coins]").hasAttribute("data-wm-coins-state")',
                timeout=5.0,
            )

            # Then state should become settled again
            page.wait_for_selector("[data-wm-coins-state]", timeout=10000)

            # Verify animations ran on strips after replay
            anim_count = page.evaluate("""() => {
              let n = 0;
              document.querySelectorAll('.wm-coin-strip').forEach(s => {
                n += s.getAnimations ? s.getAnimations().length : 0;
              });
              return n;
            }""")
            assert anim_count > 0, "expected animations on strips after replay"

            # No new requests after replay
            assert len(requests) == 0, f"replay made {len(requests)} request(s)"
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 5b: Reduced motion (no Replay button visible)
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_reduced_motion_no_replay_button():
    """With prefers-reduced-motion, wheels settle at once and the
    Replay button is hidden by CSS (there is nothing to replay)."""
    html = _fixture_html()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(reduced_motion="reduce")
        page = context.new_page()
        try:
            _goto_fixture(page, html)
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)

            # Wait for initial settle
            page.wait_for_selector("[data-wm-coins-state]", timeout=10000)

            # State is settled
            state = page.evaluate(
                'document.querySelector("[data-wm-coins]").getAttribute("data-wm-coins-state")'
            )
            assert state == "settled", f"expected settled, got {state}"

            # Replay button should NOT be visible (hidden by CSS in reduced motion)
            replay = page.locator("[data-wm-fanfare-replay]")
            assert replay.count() == 1, "Replay button should exist in DOM"
            assert not replay.is_visible(), "Replay button should be hidden in reduced motion"
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 6: htmx swap
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_htmx_swap_builds_and_settles():
    """After an htmx swap brings in a fragment with its own script tags,
    wheels build and settle; live text is set."""
    fragment_html = _fixture_html()
    main_html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>htmx swap test</title>
<link rel="stylesheet" href="{COIN_SPINNER_CSS}">
<link rel="stylesheet" href="{CONTAINER_FANFARE_CSS}">
<script src="/static/js/coin_units.js" defer></script>
<script src="{COIN_SPINNER_JS}" defer></script>
<script src="{CONTAINER_FANFARE_JS}" defer></script>
<script src="{HTMX_JS}" defer></script>
</head>
<body>
  <button hx-get="{FIXTURE_ORIGIN}/fragment" hx-swap="innerHTML">Load</button>
  <div id="target"></div>
</body>
</html>"""

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            _serve_static(page)
            _serve_fixture(page, main_html, path="/")
            _serve_fixture(page, fragment_html, path="/fragment")
            page.goto(f"{FIXTURE_ORIGIN}/")
            page.wait_for_load_state("networkidle")

            # Click to trigger htmx swap
            page.click("button")
            page.wait_for_timeout(1000)  # let swap and scripts load

            # Wheels built after swap
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)

            # Live text set
            wait_for_expression(
                page,
                'document.querySelector("[data-wm-live]").textContent.includes("You received")',
                timeout=5.0,
            )
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 7: Modal
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_modal_waits_for_shown():
    """In a modal, the spinner waits and runs after shown.bs.modal."""
    main_html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Modal test</title>
<link rel="stylesheet" href="{COIN_SPINNER_CSS}">
<link rel="stylesheet" href="{CONTAINER_FANFARE_CSS}">
<script src="/static/js/coin_units.js" defer></script>
<script src="{COIN_SPINNER_JS}" defer></script>
<script src="{CONTAINER_FANFARE_JS}" defer></script>
</head>
<body>
  <div class="modal fade" id="app-modal" style="display: none;">
    <div class="modal-content">
      <div data-fanfare data-container-icon="📦">
        <div data-wm-coins data-wm-coins-cp="53731" data-wm-coin-parts='{COIN_PARTS}'>
          <p data-wm-coins-text>+537 gp 3 sp 1 cp</p>
          <div data-wm-coin-wheels aria-hidden="true"></div>
        </div>
        <div data-wm-reveal></div>
        <p class="visually-hidden" role="status" aria-live="polite" data-wm-live></p>
      </div>
    </div>
  </div>
</body>
</html>"""

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            _serve_static(page)
            _serve_fixture(page, main_html, path="/")
            page.goto(f"{FIXTURE_ORIGIN}/")
            page.wait_for_load_state("networkidle")

            # Show the modal and dispatch shown.bs.modal (Bootstrap not loaded
            # in the fixture, so we do it manually). The fanfare init waits for
            # shown.bs.modal before starting the animation.
            page.evaluate("""() => {
              const modal = document.getElementById('app-modal');
              modal.style.display = 'block';
              modal.classList.add('show');
              modal.setAttribute('aria-modal', 'true');
              modal.dispatchEvent(new Event('shown.bs.modal'));
            }""")

            # Wheels should build and settle after the modal is shown
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)
            page.wait_for_selector("[data-wm-coins-state]", timeout=10000)
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 7b: Full page (no modal shown)
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_full_page_no_modal_starts_at_once():
    """On the full result page (not inside a modal), the spinner starts
    immediately even though a hidden, closed #app-modal exists as a sibling.
    No shown.bs.modal event is ever dispatched. Wheels build and settle."""
    main_html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Full page test</title>
<link rel="stylesheet" href="{COIN_SPINNER_CSS}">
<link rel="stylesheet" href="{CONTAINER_FANFARE_CSS}">
<script src="/static/js/coin_units.js" defer></script>
<script src="{COIN_SPINNER_JS}" defer></script>
<script src="{CONTAINER_FANFARE_JS}" defer></script>
</head>
<body>
  <div class="modal fade" id="app-modal" style="display: none;">
    <div class="modal-content"></div>
  </div>
  <div data-fanfare data-container-icon="📦">
    <div data-wm-coins data-wm-coins-cp="53731" data-wm-coin-parts='{COIN_PARTS}'>
      <p data-wm-coins-text>+537 gp 3 sp 1 cp</p>
      <div data-wm-coin-wheels aria-hidden="true"></div>
    </div>
    <div data-wm-reveal></div>
    <p class="visually-hidden" role="status" aria-live="polite" data-wm-live></p>
  </div>
</body>
</html>"""

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            _serve_static(page)
            _serve_fixture(page, main_html, path="/")
            page.goto(f"{FIXTURE_ORIGIN}/")
            page.wait_for_load_state("networkidle")

            # No shown.bs.modal is dispatched. Spinner must start anyway
            # because the fanfare container is NOT inside #app-modal.
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)
            page.wait_for_selector("[data-wm-coins-state]", timeout=10000)

            # Live text holds the coin sentence
            wait_for_expression(
                page,
                'document.querySelector("[data-wm-live]").textContent.includes("You received")',
                timeout=5.0,
            )
            live = page.locator("[data-wm-live]")
            assert "You received 537 gp 3 sp 1 cp." in live.text_content()

            # State is settled
            state = page.evaluate(
                'document.querySelector("[data-wm-coins]").getAttribute("data-wm-coins-state")'
            )
            assert state == "settled", f"expected settled, got {state}"
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 8: Coin-only bag
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_coin_only_bag_has_replay_and_no_empty_message():
    """A bag with coins but no items gets a Replay button; live text
    has no "Nothing was inside."."""
    html = _fixture_html()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:
            _goto_fixture(page, html)
            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)

            # Replay button exists (created by container_fanfare.js)
            replay = page.locator("[data-wm-fanfare-replay]")
            assert replay.count() > 0

            # Live text has coin sentence, no "Nothing was inside."
            wait_for_expression(
                page,
                'document.querySelector("[data-wm-live]").textContent.includes("You received")',
                timeout=5.0,
            )
            live = page.locator("[data-wm-live]")
            assert "Nothing was inside." not in live.text_content()
            assert "You received 537 gp 3 sp 1 cp." in live.text_content()
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 9: Bad JSON
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_bad_json_no_throw_text_stays():
    """Bad JSON in parts attribute: no throw, text stays, no page errors."""
    html = _fixture_html(bad_parts=True)
    page_errors = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()
        try:

            def on_console(msg):
                if msg.type == "error":
                    page_errors.append(msg.text)

            def on_pageerror(err):
                page_errors.append(str(err))

            page.on("console", on_console)
            page.on("pageerror", on_pageerror)

            _serve_static(page)
            _serve_fixture(page, html)
            page.goto(f"{FIXTURE_ORIGIN}/")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1000)

            # Text still visible
            text = page.locator("[data-wm-coins-text]")
            assert text.is_visible()
            assert "537 gp 3 sp 1 cp" in text.text_content()

            assert text.evaluate("(el) => getComputedStyle(el).clipPath") == "none"
            assert page.locator("[data-wm-coins-ready]").count() == 0

            # No wheels built
            wheels = page.locator("[data-wm-coin-wheels] .wm-coin-wheel")
            assert wheels.count() == 0

            # No JS errors from the spinner
            spinner_errors = [
                e for e in page_errors if "coin" in e.lower() or "wmcoin" in e.lower()
            ]
            assert len(spinner_errors) == 0, f"unexpected errors: {spinner_errors}"
        finally:
            browser.close()


# ----------------------------------------------------------------------
# Test 10: Script loads late (script race)
# ----------------------------------------------------------------------


@pytest.mark.browser
def test_spinner_script_loads_late():
    """When container_fanfare.js loads before coin_spinner.js, the live text
    still shows the coin sentence via data-wm-coins-announce, and wheels
    build once the spinner script arrives."""
    html_without_spinner = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Script race test</title>
<link rel="stylesheet" href="/static/css/coin_spinner.css">
<link rel="stylesheet" href="/static/css/container_fanfare.css">
<script src="/static/js/container_fanfare.js" defer></script>
</head>
<body>
  <div data-fanfare data-container-icon="📦">
    <div data-wm-coins data-wm-coins-cp="53731" data-wm-coin-parts='[["gp",537],["sp",3],["cp",1]]'
         data-wm-coins-announce="You received 537 gp 3 sp 1 cp.">
      <p data-wm-coins-text>+537 gp 3 sp 1 cp</p>
      <div data-wm-coin-wheels aria-hidden="true"></div>
    </div>
    <div data-wm-reveal></div>
    <p class="visually-hidden" role="status" aria-live="polite" data-wm-live></p>
    <button data-wm-fanfare-replay>Replay</button>
  </div>
</body>
</html>"""

    console_msgs = []
    page_errors = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        page = context.new_page()

        page.on("console", lambda msg: console_msgs.append(f"[{msg.type}] {msg.text}"))
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        def serve(route):
            url_path = route.request.url.split(FIXTURE_ORIGIN)[1]
            file_path = BASE_DIR / url_path.lstrip("/")
            if file_path.is_file():
                content_type = "text/javascript" if file_path.suffix == ".js" else "text/css"
                route.fulfill(path=file_path, content_type=content_type)
            else:
                route.abort()

        page.route(f"{FIXTURE_ORIGIN}/static/**", serve)
        page.route(
            f"{FIXTURE_ORIGIN}/",
            lambda route: route.fulfill(body=html_without_spinner, content_type="text/html"),
        )

        page.goto(f"{FIXTURE_ORIGIN}/")
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(2000)

        # Live text should show the coin sentence via the announce attribute
        # even though the spinner script isn't loaded yet
        live = page.locator("[data-wm-live]")
        wait_for_expression(
            page,
            'document.querySelector("[data-wm-live]").textContent.includes("You received")',
            timeout=5.0,
        )
        assert "You received 537 gp 3 sp 1 cp." in live.text_content()
        assert "Nothing was inside." not in live.text_content()

        # No wheels built yet (spinner script not loaded)
        wheels = page.locator("[data-wm-coin-wheels] .wm-coin-wheel")
        assert wheels.count() == 0

        # Now dynamically load the spinner script
        page.evaluate("""() => {
          return new Promise(resolve => {
            const s = document.createElement('script');
            s.src = '/static/js/coin_spinner.js';
            s.defer = true;
            s.onload = resolve;
            document.head.appendChild(s);
          });
        }""")

        # Wait for wheels to build
        page.wait_for_selector("[data-wm-coins-built]", timeout=5000)
        wheels = page.locator("[data-wm-coin-wheels] .wm-coin-wheel")
        assert wheels.count() == 5

        # Live text still correct
        assert "You received 537 gp 3 sp 1 cp." in page.locator("[data-wm-live]").text_content()

        browser.close()


@pytest.mark.browser
@pytest.mark.story("U200")
def test_finish_cancels_and_settles_every_wheel():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        try:
            _goto_fixture(page, _fixture_html())
            result = page.evaluate("""() => {
              const root = document.querySelector('[data-fanfare]');
              const block = root.querySelector('[data-wm-coins]');
              const wheels = Array.from(block.querySelectorAll('.wm-coin-wheel'));
              window.wmCoinSpinner.play(root);
              const before = block.getAnimations({ subtree: true }).length;
              window.wmCoinSpinner.finish(block);
              return {
                before,
                after: block.getAnimations({ subtree: true }).length,
                state: block.dataset.wmCoinsState,
                wheels: wheels.map(wheel => ({
                  state: wheel.dataset.wmWheelState,
                  offset: parseFloat(wheel.querySelector('.wm-coin-strip')
                    .style.transform.slice('translateY('.length)),
                })),
              };
            }""")
            assert result["before"] == 5
            assert result["after"] == 0
            assert result["state"] == "settled"
            assert [wheel["state"] for wheel in result["wheels"]] == ["settled"] * 5
            assert [wheel["offset"] for wheel in result["wheels"]] == pytest.approx(
                [-(10 + digit) * 1.2 for digit in (5, 3, 7, 3, 1)]
            )
        finally:
            browser.close()
