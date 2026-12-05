"""Browser test: the GM top bar fits on one row with no sideways scroll.

Covers bug C3 (GM top bar overflows by 13 px at exactly 1280 px). The fix lets
the club/character name shrink first so the Approvals button and its caret stay
fully visible.

Also checks that the club name and character label are not truncated at
1200-1599 px for all roles.

And checks phone widths (360-430 px and 576-660 px) for the GM with a two-digit
approvals badge.

Run with: uv run pytest -m browser scripts/test_topbar_overflow.py
"""

import tempfile
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from scripts.flow_check_lib import fresh_demo_db, launch_browser, login, run_server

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
# was wide but shortcut ranks 7-9 were not yet hidden.
PHONE_WIDTHS = (360, 375, 390, 412, 430, 576, 600, 640)
HEIGHT = 800
SHOPS_URL = "/c/demo/shops/"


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


@pytest.mark.browser
def test_topbar_fits_without_sideways_scroll():
    """No sideways scroll on the top bar at any tested width for any role.

    At 1280 px for the GM the Approvals button and its caret are fully visible
    (right edge within the viewport). Fails on main for GM at 1200, 1240 and
    1280 px.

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
                        finally:
                            context.close()
                finally:
                    browser.close()


@pytest.mark.browser
def test_gm_topbar_phone_widths():
    """GM top bar has no sideways scroll at phone widths with two-digit badge.

    The seeded GM has 13 waiting approvals (two-digit badge). At 390, 412, 430
    px the page previously overflowed because shortcut ranks 7-9 (Sessions,
    The Fallen, Stats) were not hidden below 768 px. Also checks 360, 375,
    576, 600, 640 px.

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
