"""Browser test: the GM top bar fits on one row with no sideways scroll.

Covers bug C3 (GM top bar overflows by 13 px at exactly 1280 px). The fix lets
the club/character name shrink first so the Approvals button and its caret stay
fully visible.

Below 768 px the top-bar shortcuts hide and the bottom bar takes over
(templates/partials/bottom_bar.html, static/css/bottom_bar.css).

Also checks that the club name and character label are not truncated at
1200-1599 px for all roles.

And checks phone widths (360-430 px and 576-660 px) for the GM with a two-digit
approvals badge.

Run with: uv run pytest -m browser scripts/test_topbar_overflow.py
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from scripts.flow_check_lib import (
    fresh_demo_db,
    launch_browser,
    login,
    pass_two_factor_setup,
    run_server,
)

# Widths that must show no horizontal scroll on the top bar. The bug spans
# 1200-1299 px for the game master, so that band is included.
# Added 1500, 1599, 1600, 1920 to cover the new 1600 px breakpoint.
WIDTHS = (
    390,
    768,
    992,
    1100,
    1199,
    1200,
    1240,
    1279,
    1280,
    1300,
    1366,
    1440,
    1500,
    1599,
    1600,
    1920,
)
# Phone widths where GM previously overflowed (390, 412, 430) plus nearby
# breakpoints (360, 375) and the 576-660 px band where the Approvals label
# was wide but shortcut ranks 2-5 were not yet hidden.
PHONE_WIDTHS = (360, 375, 390, 412, 430, 576, 600, 640)
HEIGHT = 800
SHOPS_URL = "/c/demo/shops/"

# GM pages that must not scroll sideways at phone width (390 px). The header is
# shared, so every GM page overflows by the same 6 px on main.
GM_PAGES_390 = (
    "/c/demo/",  # dashboard
    "/c/demo/shops/",  # shops / award loot entry
    "/c/demo/accounts/messages/",  # inbox
    "/c/demo/accounts/settings/",  # club settings
    "/c/demo/characters/bulk-award/",  # award loot
)

SESSION_URL = "/c/demo/sessions/3/"

# Minimum contrast ratio (WCAG AA) for normal text.
MIN_CONTRAST = 4.5


def _page_size(page):
    return page.evaluate(
        "({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})"
    )


def _approvals_right_edge(page):
    locator = page.locator(".approvals-menu").first
    if not locator.count():
        return None
    box = locator.bounding_box()
    if box is None:
        return None
    return box["x"] + box["width"]


def _approvals_badge_text(page):
    locator = page.locator(".approvals-total").first
    if not locator.count():
        return None
    return locator.text_content()


def _approvals_button_visible(page):
    """Check that the approvals button is visible and not clipped."""
    locator = page.locator(".approvals-menu").first
    if not locator.count():
        return False
    box = locator.bounding_box()
    if box is None:
        return False
    # Button must have non-zero dimensions
    if box["width"] <= 0 or box["height"] <= 0:
        return False
    # Button must be within viewport horizontally
    viewport = page.evaluate("window.innerWidth")
    if box["x"] < 0 or box["x"] + box["width"] > viewport:
        return False
    return True


def _truncation(page):
    """Return truncation info for club name and character label.

    Returns a dict with keys 'club' and 'character', each containing
    clientWidth, scrollWidth, and textContent.
    """

    def get_info(selector):
        loc = page.locator(selector).first
        if not loc.count():
            return None
        return page.evaluate(
            """el => ({
                clientWidth: el.clientWidth,
                scrollWidth: el.scrollWidth,
                text: el.textContent.trim()
            })""",
            loc.element_handle(),
        )

    return {
        "club": get_info(".club-name"),
        "character": get_info(".character-name, .character-name-text"),
    }


def _shortcut_widths(page):
    """Width in px of each visible header shortcut icon."""
    return page.evaluate(
        """() => [...document.querySelectorAll('.wm-shortcut')]
        .filter(el => el.offsetParent !== null)
        .map(el => el.getBoundingClientRect().width)"""
    )


def _bottom_bar_sizes(page):
    """Width and height in px of each visible bottom bar link.

    Note: fixed-position elements report ``offsetParent === null`` in
    Chromium, so we measure every link instead of filtering by offsetParent.
    At 390 px all five links are visible.
    """
    return page.evaluate(
        """() => [...document.querySelectorAll('.wm-bottom-bar-link')]
        .map(el => { const r = el.getBoundingClientRect(); return [r.width, r.height]; })"""
    )


def _touch_size(page):
    """Px value of the --wm-size-touch token, measured on a probe element.

    The token is ``2.75rem`` (44 px at the default font size). Reading it with
    ``getComputedStyle`` returns the rem string, so we probe the rendered value
    in px instead.
    """
    return page.evaluate(
        """() => {
            const probe = document.createElement('div');
            probe.style.width = 'var(--wm-size-touch)';
            probe.style.position = 'absolute';
            probe.style.visibility = 'hidden';
            document.documentElement.appendChild(probe);
            const width = probe.getBoundingClientRect().width;
            probe.remove();
            return width;
        }"""
    )


def _maybe_colors(page):
    """Computed color and background-color of the filled .btn-warning Maybe button."""
    locator = page.locator(".btn-warning").first
    if not locator.count():
        return None
    return page.evaluate(
        """el => ({
            color: getComputedStyle(el).color,
            backgroundColor: getComputedStyle(el).backgroundColor,
        })""",
        locator.element_handle(),
    )


def _contrast_ratio(color_a, color_b):
    """WCAG contrast ratio between two computed 'rgb(r, g, b)' strings."""

    def linear(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    def luminance(color):
        parts = [float(c) for c in color.strip("rgb() ").split(",")]
        red, green, blue = parts[0], parts[1], parts[2]
        return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)

    light = max(luminance(color_a), luminance(color_b))
    dark = min(luminance(color_a), luminance(color_b))
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.browser
def test_topbar_fits_without_sideways_scroll():
    """No sideways scroll on the top bar at any tested width for any role.

    At 1280 px for the GM the Approvals button and its caret are fully visible
    (right edge within the viewport). Fails on main for GM at 1200, 1240 and
    1280 px.

    At 390 px the GM top bar shows no sideways scroll on the dashboard,
    inbox and club settings pages (and the shops / award loot pages), because
    shortcut ranks 2-5 are hidden below 768px.

    Also asserts that at 1200-1599 px the club name and character label are
    not truncated for any role.
    """
    with tempfile.TemporaryDirectory(prefix="topbar-overflow-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    for role in ("gm", "player", "admin"):
                        context = browser.new_context(viewport={"width": 1280, "height": HEIGHT})
                        page = context.new_page()
                        try:
                            login(page, server.base_url, role, env.get("DEMO_PASSWORD"))
                            if role == "admin":
                                pass_two_factor_setup(page)
                            for width in WIDTHS:
                                page.set_viewport_size({"width": width, "height": HEIGHT})
                                page.goto(
                                    f"{server.base_url}{SHOPS_URL}",
                                    wait_until="networkidle",
                                )
                                sizes = _page_size(page)
                                assert sizes["scrollWidth"] <= sizes["innerWidth"], (
                                    f"{role} @{width}px: scrollWidth "
                                    f"{sizes['scrollWidth']} > innerWidth "
                                    f"{sizes['innerWidth']}"
                                )
                                if role == "gm" and width == 1280:
                                    edge = _approvals_right_edge(page)
                                    assert edge is not None, "gm @1280: Approvals button not found"
                                    assert edge <= sizes["innerWidth"], (
                                        f"gm @1280: Approvals right edge {edge} > "
                                        f"innerWidth {sizes['innerWidth']}"
                                    )
                                # Check club name and character label are not truncated
                                # at 1200-1599 px for all roles.
                                if 1200 <= width <= 1599:
                                    trunc = _truncation(page)
                                    if trunc["club"]:
                                        club = trunc["club"]
                                        assert club["scrollWidth"] <= club["clientWidth"] + 1, (
                                            f"{role} @{width}px: club name truncated: "
                                            f"scrollWidth={club['scrollWidth']} "
                                            f"clientWidth={club['clientWidth']} "
                                            f"text='{club['text']}'"
                                        )
                                        if role == "gm" and width == 1280:
                                            # Explicit check: at least 8 chars of "Demo Marches"
                                            assert len(trunc["club"]["text"]) >= 8, (
                                                f"gm @1280: club name shows only "
                                                f"'{trunc['club']['text']}' (< 8 chars)"
                                            )
                                    if trunc["character"]:
                                        char = trunc["character"]
                                        assert char["scrollWidth"] <= char["clientWidth"] + 1, (
                                            f"{role} @{width}px: character label truncated: "
                                            f"scrollWidth={char['scrollWidth']} "
                                            f"clientWidth={char['clientWidth']} "
                                            f"text='{char['text']}'"
                                        )
                            # GM phone-width pages: no sideways scroll on the
                            # dashboard, inbox and club settings pages at 390 px.
                            if role == "gm":
                                page.set_viewport_size({"width": 390, "height": HEIGHT})
                                for url in GM_PAGES_390:
                                    page.goto(f"{server.base_url}{url}", wait_until="networkidle")
                                    sizes = _page_size(page)
                                    assert sizes["scrollWidth"] <= sizes["innerWidth"], (
                                        f"gm @390px {url}: scrollWidth "
                                        f"{sizes['scrollWidth']} > innerWidth "
                                        f"{sizes['innerWidth']}"
                                    )
                        finally:
                            context.close()
                finally:
                    browser.close()


@pytest.mark.browser
def test_gm_topbar_phone_widths():
    """GM top bar has no sideways scroll at phone widths with two-digit badge.

    The seeded GM has 13 waiting approvals (two-digit badge). At 390, 412, 430
    px the page previously overflowed because shortcut ranks 2-5 were not
    hidden below 768 px. Also checks 360, 375, 576, 600, 640 px.

    Asserts:
    - scrollWidth <= innerWidth (no horizontal scroll)
    - Approvals button right edge <= innerWidth (fully visible)
    - Approvals badge shows at least two digits
    - Approvals button is visible and not clipped
    """
    with tempfile.TemporaryDirectory(prefix="topbar-phone-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    context = browser.new_context(viewport={"width": 390, "height": HEIGHT})
                    page = context.new_page()
                    try:
                        login(page, server.base_url, "gm", env.get("DEMO_PASSWORD"))
                        for width in PHONE_WIDTHS:
                            page.set_viewport_size({"width": width, "height": HEIGHT})
                            page.goto(
                                f"{server.base_url}{SHOPS_URL}",
                                wait_until="networkidle",
                            )
                            sizes = _page_size(page)
                            assert sizes["scrollWidth"] <= sizes["innerWidth"], (
                                f"gm @{width}px: scrollWidth "
                                f"{sizes['scrollWidth']} > innerWidth "
                                f"{sizes['innerWidth']}"
                            )
                            # Approvals button right edge within viewport
                            edge = _approvals_right_edge(page)
                            assert edge is not None, f"gm @{width}px: Approvals button not found"
                            assert edge <= sizes["innerWidth"], (
                                f"gm @{width}px: Approvals right edge {edge} > "
                                f"innerWidth {sizes['innerWidth']}"
                            )
                            # Badge has at least two digits (seeded GM has 13)
                            badge_text = _approvals_badge_text(page)
                            assert badge_text is not None, f"gm @{width}px: no approvals badge"
                            assert len(badge_text.strip()) >= 2, (
                                f"gm @{width}px: approvals badge '{badge_text}' has < 2 digits"
                            )
                            # Button visible and not clipped
                            assert _approvals_button_visible(page), (
                                f"gm @{width}px: Approvals button not fully visible"
                            )
                    finally:
                        context.close()
                finally:
                    browser.close()


@pytest.mark.browser
def test_top_bar_five_links_in_order_and_collapse():
    """Five shortcut links at 1280 px in order: Dashboard, Character, Town,
    Sessions, Stats. Below 768 px they all hide and the bottom bar takes
    over (checked at 768, 767 and 390 px)."""
    with tempfile.TemporaryDirectory(prefix="topbar-order-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    context = browser.new_context(viewport={"width": 1280, "height": HEIGHT})
                    page = context.new_page()
                    try:
                        login(page, server.base_url, "player")

                        def visible_labels():
                            return page.evaluate(
                                """() => [...document.querySelectorAll('.wm-shortcut')]
                                .filter(el => el.offsetParent !== null)
                                .map(el => el.getAttribute('aria-label'))"""
                            )

                        expected = ["Dashboard", "Character", "Town", "Sessions", "Stats"]
                        stages = (
                            (1280, expected),
                            (768, expected),
                            (767, []),
                            (390, []),
                        )
                        for width, labels in stages:
                            page.set_viewport_size({"width": width, "height": HEIGHT})
                            page.goto(
                                f"{server.base_url}{SHOPS_URL}",
                                wait_until="networkidle",
                            )
                            assert visible_labels() == labels, (
                                f"@{width}px: {visible_labels()}, expected {labels}"
                            )
                    finally:
                        context.close()
                finally:
                    browser.close()


@pytest.mark.browser
def test_shortcut_icons_meet_touch_target_at_390():
    """Every bottom bar link is at least --wm-size-touch wide and tall at 390 px.

    The top-bar shortcuts hide below 768 px, so the touch target now lives on
    the bottom bar links.
    """
    with tempfile.TemporaryDirectory(prefix="topbar-touch-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    for role in ("gm", "player"):
                        context = browser.new_context(viewport={"width": 390, "height": HEIGHT})
                        page = context.new_page()
                        try:
                            login(page, server.base_url, role)
                            if role == "admin":
                                pass_two_factor_setup(page)
                            page.goto(
                                f"{server.base_url}{SHOPS_URL}",
                                wait_until="networkidle",
                            )
                            touch = _touch_size(page)
                            sizes = _bottom_bar_sizes(page)
                            assert sizes, f"{role} @390: no bottom bar links found"
                            for width, height in sizes:
                                assert width >= touch - 0.5, (
                                    f"{role} @390: bottom bar link {width:.1f}px wide, "
                                    f"need at least {touch:.0f}px (--wm-size-touch)"
                                )
                                assert height >= touch - 0.5, (
                                    f"{role} @390: bottom bar link {height:.1f}px tall, "
                                    f"need at least {touch:.0f}px (--wm-size-touch)"
                                )
                        finally:
                            context.close()
                finally:
                    browser.close()


@pytest.mark.browser
def test_maybe_button_contrast_at_390():
    """The game master's filled "Maybe" button has dark ink on its warning
    fill (>= 4.5:1). The player's Maybe is an outline button now; the filled
    .btn-warning appears on the GM session page.
    """
    with tempfile.TemporaryDirectory(prefix="topbar-maybe-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    context = browser.new_context(viewport={"width": 390, "height": HEIGHT})
                    page = context.new_page()
                    try:
                        login(page, server.base_url, "gm")
                        page.goto(
                            f"{server.base_url}{SESSION_URL}",
                            wait_until="networkidle",
                        )
                        colors = _maybe_colors(page)
                        assert colors is not None, "gm @390: Maybe button (.btn-warning) not found"
                        ratio = _contrast_ratio(colors["color"], colors["backgroundColor"])
                        assert ratio >= MIN_CONTRAST, (
                            f"gm @390: Maybe contrast {ratio:.2f}:1 "
                            f"({colors['color']} on {colors['backgroundColor']}), "
                            f"need at least {MIN_CONTRAST}:1"
                        )
                    finally:
                        context.close()
                finally:
                    browser.close()


@pytest.mark.browser
def test_maybe_outline_contrast_at_390():
    """The player's unchosen Maybe button (outline) has dark ink on page background (>= 4.5:1)."""
    with tempfile.TemporaryDirectory(prefix="topbar-maybe-outline-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    context = browser.new_context(viewport={"width": 390, "height": HEIGHT})
                    page = context.new_page()
                    try:
                        login(page, server.base_url, "player")
                        # Find an open session for alice - try session 4 first
                        for session_id in (4, 3, 5, 6):
                            page.goto(
                                f"{server.base_url}/c/demo/sessions/{session_id}/",
                                wait_until="networkidle",
                            )
                            # Check if RSVP form is present (open)
                            maybe_btn = page.locator(".btn-outline-warning").first
                            if maybe_btn.count():
                                break
                        else:
                            pytest.skip("No open session with RSVP found for player")
                        # Get outline Maybe button colors
                        colors = page.evaluate(
                            """el => ({
                                color: getComputedStyle(el).color,
                                backgroundColor: getComputedStyle(el).backgroundColor,
                            })""",
                            maybe_btn.element_handle(),
                        )
                        assert colors is not None, "player @390: Maybe outline button not found"
                        # For outline button, background is transparent; use page background
                        page_bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
                        ratio = _contrast_ratio(colors["color"], page_bg)
                        assert ratio >= MIN_CONTRAST, (
                            f"player @390: Maybe outline contrast {ratio:.2f}:1 "
                            f"({colors['color']} on {page_bg}), "
                            f"need at least {MIN_CONTRAST}:1"
                        )
                    finally:
                        context.close()
                finally:
                    browser.close()


@pytest.mark.browser
def test_bottom_bar_on_phone():
    """The player's phone (390x844) shows a bottom bar with Home, Character,
    Town, Sessions and More; More opens the side menu; at 1280 px the bar is
    hidden; nothing hides under the bar; the Tab key reaches every item.
    """
    with tempfile.TemporaryDirectory(prefix="bottom-bar-") as td:
        db_path = Path(td) / "demo.sqlite3"
        env = fresh_demo_db(db_path)
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    context = browser.new_context(viewport={"width": 390, "height": 844})
                    page = context.new_page()
                    try:
                        login(page, server.base_url, "player")
                        page.goto(f"{server.base_url}/c/demo/", wait_until="networkidle")
                        labels = page.evaluate(
                            """() => [...document.querySelectorAll('.wm-bottom-bar-label')]
                            .map(el => el.textContent)"""
                        )
                        assert labels == ["Home", "Character", "Town", "Sessions", "More"], labels
                        page.locator(".wm-bottom-bar button").click()
                        expect(page.locator("#site-menu")).to_have_class(re.compile(r"\bshow\b"))

                        # Hidden at 1280 px, top bar unchanged.
                        page.set_viewport_size({"width": 1280, "height": 800})
                        page.goto(f"{server.base_url}/c/demo/", wait_until="networkidle")
                        assert not page.locator(".wm-bottom-bar").first.is_visible()

                        # Back to phone width: scroll to the end, the footer
                        # bottom must stay at or above the bar top.
                        page.set_viewport_size({"width": 390, "height": 844})
                        page.goto(f"{server.base_url}/c/demo/", wait_until="networkidle")
                        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                        positions = page.evaluate(
                            """() => {
                            const footer = document.querySelector(".wm-site-footer");
                            const bar = document.querySelector(".wm-bottom-bar");
                            return {
                                footerBottom: Math.round(footer.getBoundingClientRect().bottom),
                                barTop: Math.round(bar.getBoundingClientRect().top),
                            };
                        }"""
                        )
                        assert positions["footerBottom"] <= positions["barTop"], (
                            f"footer hides under the bar: {positions}"
                        )

                        # Tab reaches every bar item, in order.
                        bar_order = []
                        for _ in range(300):
                            page.keyboard.press("Tab")
                            label = page.evaluate(
                                """() => {
                                const el = document.activeElement;
                                if (!el) return null;
                                const link = el.closest ? el.closest('.wm-bottom-bar-link') : null;
                                if (!link) return null;
                                const lbl = link.querySelector('.wm-bottom-bar-label');
                                return lbl ? lbl.textContent : null;
                            }"""
                            )
                            if label and (not bar_order or bar_order[-1] != label):
                                bar_order.append(label)
                            elif not label and bar_order:
                                break  # focus left the bar after the last item
                        assert bar_order == ["Home", "Character", "Town", "Sessions", "More"], (
                            bar_order
                        )
                    finally:
                        context.close()
                finally:
                    browser.close()


SOLO_SEED = (
    "from accounts.models import Club, Membership, User\n"
    "from player_characters.models import Character\n"
    "import os\n"
    "u = User.objects.create_user(email='solo@example.com',"
    " password=os.environ['DEMO_PASSWORD'], must_change_password=False)\n"
    "m = Membership.objects.create(user=u, club=Club.objects.get(slug='demo'))\n"
    "Character.objects.create(club=m.club, owner=m, name='Solo Tester')\n"
)


@pytest.mark.browser
@pytest.mark.story("U684")
@pytest.mark.story("U685")
def test_phone_top_bar_portrait_and_full_club_name():
    with tempfile.TemporaryDirectory(prefix="topbar-portrait-") as td:
        env = fresh_demo_db(Path(td) / "demo.sqlite3")
        subprocess.run(
            [sys.executable, "manage.py", "shell", "-c", SOLO_SEED],
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        with run_server(env) as server:
            with sync_playwright() as pw:
                browser, _ = launch_browser(pw)
                try:
                    for scheme in ("light", "dark"):
                        for email in ("alice@example.com", "solo@example.com"):
                            context = browser.new_context(
                                viewport={"width": 390, "height": HEIGHT}, color_scheme=scheme
                            )
                            page = context.new_page()
                            try:
                                login(page, server.base_url, email, env["DEMO_PASSWORD"])
                                page.goto(f"{server.base_url}/c/demo/", wait_until="networkidle")
                                tag = f"{email} {scheme} @390"
                                assert page.get_attribute("html", "data-bs-theme") == scheme
                                width, inner = page.evaluate(
                                    "[document.documentElement.scrollWidth, window.innerWidth]"
                                )
                                assert width <= inner, f"{tag}: sideways scroll"
                                name = page.locator(".site-header .club-name")
                                assert name.inner_text().strip() == "Demo Marches"
                                assert name.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), tag
                                assert page.locator(".club-switcher .dropdown-toggle").count() == 0
                                portrait = page.locator(".site-header .wm-portrait").first
                                box = portrait.bounding_box()
                                assert box and box["width"] > 0, f"{tag}: no portrait"
                                text = page.locator(".site-header .character-name-text").first
                                text_box = text.bounding_box()
                                assert text_box is None or text_box["width"] <= 1, tag
                            finally:
                                context.close()
                    context = browser.new_context(viewport={"width": 1280, "height": HEIGHT})
                    page = context.new_page()
                    try:
                        login(page, server.base_url, "alice@example.com", env["DEMO_PASSWORD"])
                        page.goto(f"{server.base_url}/c/demo/", wait_until="networkidle")
                        assert page.locator(".site-header .character-name-text").first.is_visible()
                    finally:
                        context.close()
                finally:
                    browser.close()
