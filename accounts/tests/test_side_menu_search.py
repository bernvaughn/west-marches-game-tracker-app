"""HTML and browser tests for the side menu search box.

HTML tests: the rendered menu has the labelled search box, the empty note,
no inline script, the menu_search.js asset, and site admin links only for
superusers.

Browser tests: open the hamburger menu, type to filter, use Enter, the arrow
keys and Escape, check touch behaviour and superuser links. Follows the
pattern of player_items/tests/test_dismiss_notice_browser.py.
"""

import re
import time

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership


def _page(login, user, club):
    client = Client()
    client.force_login(user)
    return client.get(reverse("club_home", args=[club.slug]), follow=True).content.decode()


def _session_id(user):
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _wait_for(page, expression, timeout=8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


def _open_menu(page):
    page.locator("a.wm-hamburger").click()
    page.locator("#site-menu").wait_for()


def _menu_is_open(page):
    classes = page.locator("#site-menu").get_attribute("class") or ""
    return "show" in classes


_NOT_KEY = ":not(.wm-menu-group-key)"


# ---------------------------------------------------------------- HTML tests


@pytest.mark.story("menu search")
def test_search_box_is_labelled(login, club, player):
    html = _page(login, player, club)
    assert '<input type="search" id="site-menu-search" class="form-control"' in html
    assert '<label class="visually-hidden" for="site-menu-search">Search menu</label>' in html
    assert 'role="searchbox"' in html
    assert 'aria-controls="site-menu-results"' in html
    assert 'aria-describedby="site-menu-search-status"' in html
    assert 'id="site-menu-results"' in html
    assert '<p class="wm-menu-empty" hidden>No pages match</p>' in html


@pytest.mark.story("menu search")
def test_no_inline_script_on_menu_pages(login, club, player):
    html = _page(login, player, club)
    for attrs in re.findall(r"<script([^>]*)>", html, re.DOTALL):
        assert "src=" in attrs, f"Inline script found: {attrs!r}"


@pytest.mark.story("menu search")
def test_menu_search_js_is_loaded(login, club, player):
    html = _page(login, player, club)
    assert "js/menu_search.js" in html


@pytest.mark.story("menu search")
def test_site_admin_links_only_for_superuser(login, club, site_admin, game_master):
    html = _page(login, site_admin, club)
    assert "wm-menu-group-siteadmin" in html
    assert reverse("site_design") in html
    assert reverse("site_settings") in html

    html = _page(login, game_master, club)
    assert "wm-menu-group-siteadmin" not in html
    assert "Site settings" not in html


# ---------------------------------------------------------------- browser tests


@pytest.mark.browser
def test_desktop_focus_and_filtering(transactional_db, live_server, club, game_master):
    """Desktop: focus lands in the box; typing filters links and sections."""
    from playwright.sync_api import sync_playwright

    session_id = _session_id(game_master)
    url = live_server.url + reverse("club_home", args=[club.slug])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")

            _open_menu(page)
            focused = 'document.activeElement.id === "site-menu-search"'
            _wait_for(page, focused)

            box = page.locator("#site-menu-search")

            # A heading match shows the whole section: "map" shows the Map
            # section, including links that do not contain "map" themselves.
            box.type("map")
            groups = (
                'document.querySelectorAll(".wm-menu-group'
                + _NOT_KEY
                + ':not([hidden])").length === 1'
            )
            _wait_for(page, groups)
            assert page.locator(".wm-menu-group-map:not([hidden])").count() == 1
            in_map = (
                'Array.from(document.querySelectorAll("'
                + ".wm-menu-group-map:not([hidden]) a.wm-menu-link:not([hidden])"
                + '")).map(a => a.textContent.trim())'
            )
            _wait_for(page, in_map + '.includes("XP table")')

            # Matches anywhere in link text: "town" shows Town in the
            # Items and shops section.
            box.fill("")
            box.type("town")
            count1 = 'document.querySelectorAll(".wm-menu-link:not([hidden])").length === 1'
            _wait_for(page, count1)
            links = page.locator(".wm-menu-link:not([hidden])")
            assert [link.text_content().strip() for link in links.all()] == [
                "Town",
            ]

            # "shops" matches the "Items and shops" heading, so the whole
            # section shows: Items, Town, Request stock.
            box.fill("")
            box.type("shops")
            count3 = 'document.querySelectorAll(".wm-menu-link:not([hidden])").length === 3'
            _wait_for(page, count3)
            links = page.locator(".wm-menu-link:not([hidden])")
            assert [link.text_content().strip() for link in links.all()] == [
                "Items",
                "Town",
                "Request stock",
            ]

            box.fill("")
            box.type("TOWN")
            _wait_for(page, count1)

            # The GM/Admin marks never match: links that carry a GM mark but
            # contain no "gm" in their label stay hidden.
            box.fill("")
            box.type("gm")
            _wait_for(page, 'document.querySelectorAll(".wm-menu-link:not([hidden])").length === 0')
            _wait_for(page, 'document.querySelector(".wm-menu-empty:not([hidden])") !== null')
            status_sel = "#site-menu-search-status"
            no_match = f'document.querySelector("{status_sel}").textContent === "No pages match"'
            _wait_for(page, no_match)

        finally:
            browser.close()


@pytest.mark.browser
def test_highlight_arrows_and_enter(transactional_db, live_server, club, game_master):
    """The top match is highlighted; arrows move it; Enter opens it."""
    from playwright.sync_api import sync_playwright

    session_id = _session_id(game_master)
    url = live_server.url + reverse("club_home", args=[club.slug])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")

            _open_menu(page)
            box = page.locator("#site-menu-search")
            box.type("shops")

            box_el = "#site-menu-search"
            active = f'document.querySelector("{box_el}").hasAttribute("aria-activedescendant")'
            _wait_for(page, active)
            active_id = box.evaluate("el => el.getAttribute('aria-activedescendant')")
            first = page.locator(".wm-menu-link:not([hidden])").first
            assert active_id == first.get_attribute("id")
            assert "wm-menu-link-highlight" in (first.get_attribute("class") or "")

            # ArrowDown moves the highlight to the second link; ArrowUp
            # moves it back; ArrowDown again returns to the second.
            box.press("ArrowDown")
            print(
                "DBG after down:",
                box.evaluate("el => el.getAttribute('aria-activedescendant')"),
                flush=True,
            )
            box_el = "#site-menu-search"
            moved_prefix = (
                f'document.querySelector("{box_el}").getAttribute("aria-activedescendant") !== "'
            )
            moved = moved_prefix + active_id + '"'
            _wait_for(page, moved)
            second_id = box.evaluate("el => el.getAttribute('aria-activedescendant')")
            second = page.locator(".wm-menu-link:not([hidden])").nth(1).get_attribute("id")
            assert second_id == second

            box.press("ArrowUp")
            print(
                "DBG after up:",
                box.evaluate("el => el.getAttribute('aria-activedescendant')"),
                flush=True,
            )
            again_prefix = (
                f'document.querySelector("{box_el}").getAttribute("aria-activedescendant") === "'
            )
            _wait_for(page, again_prefix + active_id + '"')

            box.press("ArrowDown")
            _wait_for(page, moved)

            # Enter navigates to the highlighted link ("Town").
            box.press("Enter")
            page.wait_for_load_state("networkidle")
            assert reverse("shops:index", args=[club.slug]) in page.url

        finally:
            browser.close()


@pytest.mark.browser
def test_no_match_and_enter_does_nothing(transactional_db, live_server, club, player):
    """No matches shows "No pages match" and Enter does nothing."""
    from playwright.sync_api import sync_playwright

    session_id = _session_id(player)
    url = live_server.url + reverse("club_home", args=[club.slug])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")

            _open_menu(page)
            box = page.locator("#site-menu-search")
            box.type("zzzyyy nothing matches")
            _wait_for(page, 'document.querySelector(".wm-menu-empty:not([hidden])") !== null')
            status_sel = "#site-menu-search-status"
            no_match = f'document.querySelector("{status_sel}").textContent === "No pages match"'
            _wait_for(page, no_match)

            before = page.url
            box.press("Enter")
            page.wait_for_timeout(200)
            assert page.url == before

        finally:
            browser.close()


@pytest.mark.browser
def test_escape_clears_and_closes(transactional_db, live_server, club, player):
    """Escape clears the box; a second Escape closes the menu; reopening resets."""
    from playwright.sync_api import sync_playwright

    session_id = _session_id(player)
    url = live_server.url + reverse("club_home", args=[club.slug])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")

            _open_menu(page)
            box = page.locator("#site-menu-search")
            box.type("shops")
            _wait_for(page, 'document.querySelectorAll(".wm-menu-link:not([hidden])").length === 3')

            # First Escape clears the text but keeps the menu open.
            box.press("Escape")
            _wait_for(page, 'document.getElementById("site-menu-search").value === ""')
            assert _menu_is_open(page)
            _wait_for(page, 'document.querySelectorAll(".wm-menu-link:not([hidden])").length > 3')

            # Second Escape closes the menu.
            box.press("Escape")
            _wait_for(page, "document.querySelector('#site-menu.show') === null")

            # Reopen: empty box, every link visible.
            _open_menu(page)
            _wait_for(page, 'document.getElementById("site-menu-search").value === ""')
            groups = (
                'document.querySelectorAll(".wm-menu-group'
                + _NOT_KEY
                + ':not([hidden])").length >= 5'
            )
            _wait_for(page, groups)

        finally:
            browser.close()


@pytest.mark.browser
def test_touch_device_no_autofocus(transactional_db, live_server, club, player):
    """Touch devices: the box is not focused until tapped; filtering works."""
    from playwright.sync_api import sync_playwright

    session_id = _session_id(player)
    url = live_server.url + reverse("club_home", args=[club.slug])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")

            _open_menu(page)
            not_focused = 'document.getElementById("site-menu-search") !== document.activeElement'
            _wait_for(page, not_focused)

            box = page.locator("#site-menu-search")
            box.tap()
            focused = 'document.activeElement.id === "site-menu-search"'
            _wait_for(page, focused)

            box.type("shops")
            _wait_for(page, 'document.querySelectorAll(".wm-menu-link:not([hidden])").length === 3')

        finally:
            browser.close()


@pytest.mark.browser
def test_site_admin_links_filter_for_superuser(transactional_db, live_server, club, site_admin):
    """Superuser: site admin links filter too."""
    Membership.objects.create(user=site_admin, club=club)

    from playwright.sync_api import sync_playwright

    session_id = _session_id(site_admin)
    url = live_server.url + reverse("club_home", args=[club.slug])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")

            _open_menu(page)
            box = page.locator("#site-menu-search")
            box.type("design")
            _wait_for(page, 'document.querySelectorAll(".wm-menu-link:not([hidden])").length === 1')
            label = page.locator(".wm-menu-link:not([hidden])").text_content().strip()
            assert "Design system" in label

        finally:
            browser.close()


@pytest.mark.browser
def test_no_request_while_typing(transactional_db, live_server, club, player):
    """Typing in the box fires no server request."""
    from playwright.sync_api import sync_playwright

    session_id = _session_id(player)
    url = live_server.url + reverse("club_home", args=[club.slug])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        requests = []
        page.on("request", lambda req: requests.append(req.url))
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")
            after_load = len(requests)

            _open_menu(page)
            box = page.locator("#site-menu-search")
            box.type("shops")
            page.wait_for_timeout(300)

            assert len(requests) == after_load, f"Unexpected requests: {requests[after_load:]}"

        finally:
            browser.close()
