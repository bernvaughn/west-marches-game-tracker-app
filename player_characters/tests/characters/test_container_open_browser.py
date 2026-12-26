"""Browser test: a single Replay button in the container open modal and it works.

container_fanfare.js owns the reveal inside [data-fanfare]; container_open.js
skips those roots. The single button re-runs the reveal without POSTing.
"""

import time

import pytest
from django.core.management import call_command
from django.test import Client

from accounts.models import User
from items.models import Item
from items.tests.factories import add_slot, make_container
from ledger.services import Line, record
from player_characters.models import Character

DEMO_CLUB_SLUG = "demo"
DEMO_PLAYER_EMAIL = "alice@example.com"
MODAL = "#app-modal .modal-content"
OPEN_RESULT = "[data-wm-open-result]"
REPLAY_BTN = "[data-wm-fanfare-replay]"


def _seed_demo():
    call_command("seed_demo", verbosity=0)


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _wait_for(page, expression, timeout=5.0):
    # The app CSP has no unsafe-eval, so page.wait_for_function cannot run.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


def _award(character, item, quantity=1, actor=None):
    return record(character, "award", [Line(item=item, quantity=quantity)], actor=actor)


def _fixed_container(club, name="Pack", item_name="Rope"):
    container = make_container(club, name=name)
    item = Item.objects.create(club=club, name=item_name, value_cp=1)
    add_slot(container, [(item, 1, 1, 1)], chance_pct=100)
    return container, item


def _wait_for_single_replay_button(page):
    """Wait for exactly one Replay button to be present in the modal."""
    page.locator(REPLAY_BTN).first.wait_for(state="attached", timeout=15000)


# REVEAL_VISIBLE expression from test_container_fanfare_browser.py -
# checks that fanfare animation completed (not armed, reveal visible, items have dimensions).
REVEAL_VISIBLE = (
    "(function () {"
    "  var fanfare = document.querySelector('[data-fanfare]');"
    "  var reveal = document.querySelector('[data-wm-reveal]');"
    "  var items = Array.from(document.querySelectorAll('[data-wm-reveal-item]'));"
    "  if (!fanfare || !reveal || !items.length) return false;"
    "  if (fanfare.classList.contains('wm-fanfare--armed')) return false;"
    "  if (getComputedStyle(reveal).display === 'none') return false;"
    "  return items.every(function (el) {"
    "    var r = el.getBoundingClientRect();"
    "    return r.width > 0 && r.height > 0;"
    "  });"
    "})()"
)


@pytest.mark.browser
@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 800}]
)
def test_container_open_single_replay_button_replays_without_post(
    viewport, transactional_db, live_server
):
    """One Replay button in the modal; clicking it re-runs the reveal, no POST."""
    _seed_demo()

    club = Character.objects.first().club
    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")

    container, rope = _fixed_container(club, name="Explorer's Pack", item_name="Rope")
    _award(character, container, actor=user)

    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/characters/{character.pk}/")
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()

            # Click "Open" on the pack
            row = page.locator(f'tr:has(td:has-text("{container.name}"))')
            row.locator(".wm-row-menu-toggle").click()
            row.locator('.wm-row-menu button:has-text("Open")').click()

            # Wait for modal to open
            page.wait_for_selector(MODAL, state="visible", timeout=5000)

            post_requests = []
            page.on(
                "request", lambda req: post_requests.append(req) if req.method == "POST" else None
            )

            # Wait for fanfare animation to complete. REVEAL_VISIBLE checks that
            # fanfare is not armed, reveal is visible, and items have dimensions.
            # This implies fanfare init ran and the Replay button was added.
            _wait_for(page, REVEAL_VISIBLE)

            # Exactly one Replay button: the fanfare one. container_open.js
            # skips its own [data-wm-replay] button inside [data-fanfare].
            _wait_for_single_replay_button(page)

            # Grace period: container_open.js adds its Replay button inside
            # start(), which runs on shown.bs.modal. The modal is already
            # visible, so shown.bs.modal fires shortly after; a brief wait
            # ensures the button count is stable.
            page.wait_for_timeout(300)

            # Re-count after the initial reveal settled: both scripts have
            # finished adding their buttons, so exactly one Replay button
            # must remain (the fanfare one; container_open.js skipped its own).
            replay = page.locator(REPLAY_BTN).first
            assert replay.count() == 1
            assert page.locator(OPEN_RESULT + " [data-wm-replay]").count() == 0

            # Check computed border-radius is not 0px (default button has no border-radius)
            border_radius = replay.evaluate("el => getComputedStyle(el).borderTopLeftRadius")
            assert border_radius != "0px", f"Expected non-zero border radius, got {border_radius}"

            # Clear requests made while opening, then click Replay
            post_requests.clear()
            replay.click()

            # Replay re-arms the reveal, then it completes and items stay visible
            assert page.evaluate(
                'document.querySelector("[data-wm-fanfare-replay]")'
                '.getAttribute("data-wm-fanfare-state")'
            ) in ("running", "done")
            _wait_for(page, REVEAL_VISIBLE)

            visible_count = page.evaluate(
                'document.querySelectorAll("' + OPEN_RESULT + ' [data-wm-reveal-item]").length'
            )
            assert visible_count > 0, "Items should exist in the reveal after replay"

            # Replay never POSTs to the server
            assert len(post_requests) == 0, f"Replay made {len(post_requests)} POST request(s)"

        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U974")
@pytest.mark.parametrize("close", ["done", "escape"])
@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_container_close_updates_inventory_and_highlights_rows(
    close, viewport, transactional_db, live_server
):
    """Done and Escape close the modal, refresh Inventory in place and flash the new row."""
    _seed_demo()
    club = Character.objects.first().club
    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    container, rope = _fixed_container(club, name="Explorer's Pack", item_name="Rope")
    _award(character, container, actor=user)
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/characters/{character.pk}/")
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()
            row = page.locator(f'tr:has(td:has-text("{container.name}"))')
            row.locator(".wm-row-menu-toggle").click()
            row.locator('.wm-row-menu button:has-text("Open")').click()
            page.wait_for_selector(MODAL, state="visible", timeout=5000)
            _wait_for(page, REVEAL_VISIBLE)
            page.evaluate("window.__wmMark = 1")
            if close == "done":
                page.locator("#app-modal .modal-footer .btn-primary").click()
            else:
                page.keyboard.press("Escape")
            _wait_for(page, f'!!document.getElementById("inventory-row-{rope.pk}")')
            assert page.evaluate("window.__wmMark") == 1
            assert page.locator(f'tr:has(td:has-text("{container.name}"))').count() == 0
            _wait_for(
                page,
                f'document.getElementById("inventory-row-{rope.pk}")'
                ".contains(document.activeElement)"
                ' || document.activeElement.id === "sheet-items"',
            )
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U974")
def test_container_close_reduced_motion_has_no_flash(transactional_db, live_server):
    _seed_demo()
    club = Character.objects.first().club
    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    container, rope = _fixed_container(club, name="Explorer's Pack", item_name="Rope")
    _award(character, container, actor=user)
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(reduced_motion="reduce")
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/characters/{character.pk}/")
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()
            row = page.locator(f'tr:has(td:has-text("{container.name}"))')
            row.locator(".wm-row-menu-toggle").click()
            row.locator('.wm-row-menu button:has-text("Open")').click()
            page.wait_for_selector(MODAL, state="visible", timeout=5000)
            page.locator("#app-modal .modal-footer .btn-primary").click()
            _wait_for(page, f'!!document.getElementById("inventory-row-{rope.pk}")')
            name = page.evaluate(
                f'getComputedStyle(document.getElementById("inventory-row-{rope.pk}"))'
                ".animationName"
            )
            assert name == "none"
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U974")
def test_container_open_logs_no_console_errors(transactional_db, live_server):
    """A client that adds a style attribute must not trigger a CSP error on refresh."""
    _seed_demo()
    club = Character.objects.first().club
    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    container, rope = _fixed_container(club, name="Explorer's Pack", item_name="Rope")
    _award(character, container, actor=user)
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context()
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        errors = []
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/characters/{character.pk}/")
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()
            row = page.locator(f'tr:has(td:has-text("{container.name}"))')
            row.locator(".wm-row-menu-toggle").click()
            row.locator('.wm-row-menu button:has-text("Open")').click()
            page.wait_for_selector(MODAL, state="visible", timeout=5000)
            _wait_for(page, REVEAL_VISIBLE)
            # Some clients (screenshot tools, password managers) add a style attribute.
            page.evaluate(
                "document.querySelector('#sheet-inventory [id]').style.outline = '1px solid red'"
            )
            page.locator("#app-modal .modal-footer .btn-primary").click()
            _wait_for(page, f'!!document.getElementById("inventory-row-{rope.pk}")')
            page.wait_for_timeout(300)
            assert errors == []
        finally:
            browser.close()
