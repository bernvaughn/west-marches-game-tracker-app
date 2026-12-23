"""Browser regression test for the dashboard Downtime result modal.

Covers:
- Switching the acting character on the dashboard persists after reload.
- Tooltip race: hover close button, mouseout, then dispose before callback.
- Tooltip race: swap during tooltip show (show callback path).
- Shop switcher tooltip race at 390px.

Run with: uv run pytest -m browser accounts/tests/test_dashboard_downtime_browser.py
"""

import os
from unittest import mock

import pytest
from playwright.sync_api import expect, sync_playwright

from accounts.models import Club, User
from conftest import csp_violations
from tests.browser import new_page, session_cookie

DEMO_CLUB_SLUG = "demo"
DEMO_PLAYER_EMAIL = "alice@example.com"


def _seed_demo():
    from django.core.management import call_command

    call_command("seed_demo", verbosity=0)


def _reset_to_aria(client):
    """Reset the acting character to Aria using the test client."""
    from django.urls import reverse

    from player_characters.models import Character

    aria = Character.objects.get(name="Aria Windrunner")
    client.force_login(aria.owner.user)
    client.post(
        reverse("characters:select", args=[DEMO_CLUB_SLUG]),
        {"character": aria.pk, "next": f"/c/{DEMO_CLUB_SLUG}/accounts/dashboard/"},
    )


@pytest.mark.browser
@pytest.mark.django_db
def test_dashboard_switch_character(live_server, client):
    """Clicking Switch on the dashboard changes the acting character and persists after reload."""
    errors = []
    for width in (1280, 390):
        # Reseed and reset selection to Aria before each width.
        _seed_demo()
        _reset_to_aria(client)
        session = session_cookie(User.objects.get(email=DEMO_PLAYER_EMAIL))

        with sync_playwright() as pw:
            browser, page = new_page(pw, live_server, session, width=width)
            page.on("pageerror", lambda err: errors.append(str(err)))
            try:
                page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/dashboard/")
                page.wait_for_load_state("networkidle")

                # Verify we start as Aria (the default acting character for alice).
                header = page.locator(".wm-dashboard-header .wm-wordmark")
                expect(header).to_have_text("Aria Windrunner")

                # Open the Switch dropdown and click Wren Thistledown.
                page.locator(".wm-dashboard-header button:has-text('Switch')").click()
                page.wait_for_selector(".dropdown-menu.show", timeout=3000)
                page.locator(".dropdown-menu.show >> button:has-text('Wren Thistledown')").click()

                # Wait for redirect back to dashboard with new character.
                page.wait_for_load_state("networkidle")

                # Verify the header now shows Wren Thistledown.
                header = page.locator(".wm-dashboard-header .wm-wordmark")
                expect(header).to_have_text("Wren Thistledown")

                # Verify URL is still the dashboard.
                expect(page).to_have_url(
                    f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/dashboard/"
                )

                # Verify top bar also shows Wren Thistledown.
                top_bar = page.locator(".character-name-text")
                expect(top_bar).to_have_text("Wren Thistledown")

                # Reload and verify it persists.
                page.reload()
                page.wait_for_load_state("networkidle")
                header = page.locator(".wm-dashboard-header .wm-wordmark")
                expect(header).to_have_text("Wren Thistledown")
                top_bar = page.locator(".character-name-text")
                expect(top_bar).to_have_text("Wren Thistledown")

                # Verify the current character (Wren Thistledown) is not in the Switch menu,
                # and the other character (Aria Windrunner) IS listed.
                page.locator(".wm-dashboard-header button:has-text('Switch')").click()
                page.wait_for_selector(".dropdown-menu.show", timeout=3000)
                menu_items = page.locator(".dropdown-menu.show >> button.dropdown-item")
                count = menu_items.count()
                aria_found = False
                for i in range(count):
                    text = menu_items.nth(i).inner_text()
                    assert "Wren Thistledown" not in text, (
                        f"Current character Wren Thistledown should not appear "
                        f"in Switch menu at width {width}"
                    )
                    if "Aria Windrunner" in text:
                        aria_found = True
                assert aria_found, (
                    f"Other character Aria Windrunner should appear in Switch menu at width {width}"
                )
            finally:
                browser.close()

    assert not errors, f"Unexpected page errors: {errors}"


def _open_spend_modal(page):
    """Load the downtime spend confirm form into the shared app modal."""
    from django.urls import reverse

    # Playwright's sync API runs an event loop, so Django needs this opt-out for ORM calls.
    with mock.patch.dict(os.environ, {"DJANGO_ALLOW_ASYNC_UNSAFE": "true"}):
        from accounts.dashboard_ready import affordable_downtime_actions
        from player_characters.models import Character

        club = Club.objects.get(slug=DEMO_CLUB_SLUG)
        aria = Character.objects.get(name="Aria Windrunner")
        action = affordable_downtime_actions(club, aria)[0]
    url = reverse("accounts:dashboard_downtime_spend", args=[DEMO_CLUB_SLUG, action.pk])
    page.evaluate(
        """(url) => htmx.ajax("GET", url, {target: "#app-modal .modal-content"})""",
        url,
    )
    page.wait_for_selector("#app-modal .modal-content form", timeout=5000)


def _run_tooltip_race_test(live_server, viewport_width, setup_fn, race_fn, test_name):
    """Helper to run a tooltip race test and assert no errors.

    Args:
        live_server: Django live server fixture
        viewport_width: viewport width (390 or 1280)
        setup_fn: function(page) -> opens page and returns tooltip element locator
        race_fn: function(page, tooltip_el) -> triggers the race
        test_name: description for error messages
    """
    _seed_demo()
    session = session_cookie(User.objects.get(email=DEMO_PLAYER_EMAIL))

    errors = []
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=viewport_width)
        page.on("pageerror", lambda err: errors.append(str(err)))
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/")
            page.wait_for_load_state("networkidle")

            # Make tooltip fade real (Bootstrap uses CSS transition).
            # Use CSSStyleSheet + adoptedStyleSheets instead of add_style_tag:
            # add_style_tag injects a <style> block, which is blocked by
            # style-src 'self' (no unsafe-inline). CSSStyleSheet is a JS API
            # call, controlled by script-src 'self', which same-origin scripts
            # are allowed to use.
            page.evaluate(
                """
                () => {
                    const sheet = new CSSStyleSheet();
                    sheet.replaceSync(".tooltip.fade{transition:opacity .15s linear !important}");
                    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
                }
                """
            )

            tooltip_el = setup_fn(page)
            race_fn(page, tooltip_el)

            # Wait for any queued callbacks to fire.
            page.wait_for_timeout(600)

            assert not errors, f"{test_name}: Unexpected page errors: {errors}"
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
def test_dashboard_downtime_tooltip_hide_race_no_error(live_server):
    """Tooltip hide race: mouseout on close button, then htmx:beforeSwap.

    Reproduces the race where:
    1. Tooltip on modal .btn-close is showing (hover/focus)
    2. Pointer leaves (mouseout) -> hide() starts, _isHovered=false
    3. htmx:beforeSwap fires dispose() which sets _activeTrigger=null
    4. Show callback runs _leave() which reads nulled _activeTrigger -> TypeError
    """

    def setup(page):
        _open_spend_modal(page)
        close_btn = page.locator("#app-modal .btn-close")
        close_btn.hover()
        page.wait_for_selector(".tooltip.show", timeout=3000)
        return close_btn

    def race(page, close_btn):
        # First: pointer leaves -> starts hide()
        page.evaluate("""
            () => {
                const closeBtn = document.querySelector('#app-modal .btn-close');
                closeBtn.dispatchEvent(new MouseEvent('mouseout', {
                    bubbles: true,
                    relatedTarget: document.body,
                }));
            }
        """)
        # Small delay to let Bootstrap process the mouseout event
        page.wait_for_timeout(20)
        # Then: htmx swap triggers dispose() via tooltips.js
        page.evaluate("""
            () => {
                const modalContent = document.querySelector('#app-modal .modal-content');
                if (!modalContent) return;
                modalContent.dispatchEvent(new CustomEvent('htmx:beforeSwap', {
                    bubbles: true,
                    detail: { target: modalContent }
                }));
            }
        """)

    _run_tooltip_race_test(
        live_server,
        390,
        setup,
        race,
        "Dashboard downtime tooltip hide race at 390px",
    )


@pytest.mark.browser
@pytest.mark.django_db
def test_dashboard_downtime_tooltip_show_race_no_error(live_server):
    """Tooltip show race: swap during tooltip fade-in (show callback path).

    Reproduces the race where:
    1. Tooltip starts showing (show() queues callback for ~150ms fade-in)
    2. Pointer leaves (mouseout) -> _isHovered=false
    3. htmx:beforeSwap fires dispose() before show callback completes
    4. Show callback runs _leave() which reads nulled _activeTrigger -> TypeError
    """

    def setup(page):
        _open_spend_modal(page)
        close_btn = page.locator("#app-modal .btn-close")
        close_btn.hover()
        return close_btn

    def race(page, close_btn):
        # Pointer leaves while tooltip is still fading in -> _isHovered=false
        page.evaluate("""
            () => {
                const closeBtn = document.querySelector('#app-modal .btn-close');
                closeBtn.dispatchEvent(new MouseEvent('mouseout', {
                    bubbles: true,
                    relatedTarget: document.body,
                }));
            }
        """)
        # Small delay to let Bootstrap process the mouseout event
        page.wait_for_timeout(20)
        # Fire htmx:beforeSwap quickly (before 150ms show callback completes)
        page.wait_for_timeout(50)
        page.evaluate("""
            () => {
                const modalContent = document.querySelector('#app-modal .modal-content');
                if (!modalContent) return;
                modalContent.dispatchEvent(new CustomEvent('htmx:beforeSwap', {
                    bubbles: true,
                    detail: { target: modalContent }
                }));
            }
        """)

    _run_tooltip_race_test(
        live_server,
        390,
        setup,
        race,
        "Dashboard downtime tooltip show race at 390px",
    )


@pytest.mark.browser
@pytest.mark.django_db
def test_shop_switcher_tooltip_race_no_error(live_server):
    """Shop switcher tooltip race: swap #main while tooltip is showing.

    Reproduces the race seen in flow_2_shop_buy.py where switching shops
    triggers an htmx swap into #main while a tooltip (on .shop-switcher)
    is showing or hiding.
    """

    def setup(page):
        page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/shops/")
        page.wait_for_load_state("networkidle")
        page.wait_for_selector("li.wm-street-lot a.wm-street-link", timeout=5000)
        # Click first club shop lot (not a player stall)
        shop_link = page.locator('li.wm-street-lot a.wm-street-link:not([href*="/stall/"])').first
        shop_link.click()
        page.wait_for_load_state("networkidle")
        page.wait_for_selector("#main", timeout=5000)
        # The tooltip is on the wrapper .shop-switcher element
        toggle = page.locator(".shop-switcher[data-wm-tooltip]").first
        assert toggle.count() == 1, "Shop switcher tooltip element not found"
        # Verify it has a Bootstrap tooltip instance
        selector = ".shop-switcher[data-wm-tooltip]"
        tip = page.evaluate(
            f"() => bootstrap.Tooltip.getInstance(document.querySelector('{selector}'))"
        )
        assert tip, "Bootstrap tooltip instance not found on shop switcher"
        toggle.hover()
        page.wait_for_selector(".tooltip.show", timeout=3000)
        return toggle

    def race(page, toggle_el):
        # Trigger mouseout to start leave()
        page.evaluate("""
            () => {
                const toggle = document.querySelector('.shop-switcher[data-wm-tooltip]');
                if (!toggle) return;
                toggle.dispatchEvent(new MouseEvent('mouseout', {
                    bubbles: true,
                    relatedTarget: document.body,
                }));
            }
        """)
        # Small delay to let Bootstrap process the mouseout event
        page.wait_for_timeout(20)
        # Then: htmx swap on #main triggers dispose() via tooltips.js
        page.evaluate("""
            () => {
                const main = document.querySelector('#main');
                if (!main) return;
                main.dispatchEvent(new CustomEvent('htmx:beforeSwap', {
                    bubbles: true,
                    detail: { target: main }
                }));
            }
        """)

    _run_tooltip_race_test(
        live_server,
        390,
        setup,
        race,
        "Shop switcher tooltip race at 390px",
    )


@pytest.mark.browser
@pytest.mark.django_db
def test_csp_violation_is_detected(live_server, _csp_guard):
    """Self-test: inline script/style under real CSP triggers a violation.

    Routes a page with an inline <script> and an inline style=, served with a
    strict CSP header (script-src 'self', style-src 'self'), then asserts the
    _csp_guard recorder saw a violation. Clears the recorder so the autouse
    fixture teardown does not fail this test.
    """
    _csp_guard.clear()

    csp_header = "script-src 'self'; style-src 'self'; default-src 'self'"

    html = """<!DOCTYPE html>
<html><body>
    <script>console.log('inline script')</script>
    <div style="color:red">inline style</div>
</body></html>"""

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        try:
            page.route(
                f"{live_server.url}/csp-test/",
                lambda route: route.fulfill(
                    status=200,
                    headers={
                        "Content-Security-Policy": csp_header,
                        "Content-Type": "text/html",
                    },
                    body=html,
                ),
            )

            page.goto(f"{live_server.url}/csp-test/")
            page.wait_for_load_state("networkidle")

            violations = csp_violations(_csp_guard)
            assert len(violations) > 0, f"Expected CSP violation, got: {_csp_guard}"
        finally:
            browser.close()

    # Clear so the autouse fixture teardown does not fail this test.
    _csp_guard.clear()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U975")
def test_dashboard_stats_update_after_downtime_result(live_server):
    """After the result, the header downtime points change with no page reload."""
    _seed_demo()
    from accounts.dashboard_ready import affordable_downtime_actions
    from downtime.models import DowntimeEntry
    from player_characters.models import Character

    aria = Character.objects.get(name="Aria Windrunner")
    action = affordable_downtime_actions(Club.objects.get(slug=DEMO_CLUB_SLUG), aria)[0]
    action.entries.all().delete()
    DowntimeEntry.objects.create(action=action, label="Pinned win", coins=1000, weight=1)
    session = session_cookie(User.objects.get(email=DEMO_PLAYER_EMAIL))
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=390)
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/dashboard/")
            page.wait_for_load_state("networkidle")
            page.evaluate("window.__noReload = true")
            coins = page.locator(".wm-dashboard-stats .wm-stat-value").first
            coins_before = coins.inner_text()
            stat = page.locator(".wm-dashboard-stats", has_text="Downtime Points")
            points = stat.locator(".wm-stat-value").nth(1)
            before = points.inner_text()
            _open_spend_modal(page)
            page.locator("#app-modal .modal-content form button[type=submit]").click()
            page.wait_for_selector("#app-modal [data-wheel-result]", timeout=8000)
            skip = page.locator("#app-modal [data-wheel-skip]")
            if skip.is_visible():
                skip.click()
            page.wait_for_selector("#app-modal [data-wheel-result] .wm-reveal-card", timeout=8000)
            assert page.evaluate("window.__noReload") is True
            expect(
                page.locator("#app-modal li, #app-modal .wm-reward-card--coins")
            ).not_to_have_count(0)
            expect(points).not_to_have_text(before)
            expect(coins).not_to_have_text(coins_before)
        finally:
            browser.close()
