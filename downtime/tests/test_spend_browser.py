"""Regression test: double-clicking "Start" spends once.

The spend form (downtime/templates/downtime/play/_jobs.html) posts with HTMX
and the response loads into #app-modal, leaving the page in place. Without
hx-disabled-elt / hx-sync a double-click sends two POSTs and the character is
charged twice. The form now disables its button while the request runs
(hx-disabled-elt="find button") and drops repeat requests while one is in
flight (hx-sync="this:drop"), so a double-click charges exactly once.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.core.management import call_command
from django.db import connection
from django.test import Client

from accounts.models import User
from downtime import services
from downtime.models import DowntimeAction, DowntimeResult
from player_characters.models import Character

DEMO_CLUB_SLUG = "demo"
DEMO_PLAYER_EMAIL = "alice@example.com"
BAKERY_NAME = "Work at a bakery"
MODAL = "#app-modal .modal-content"
SPIN_AGAIN = ".wm-spin-again"
WATCH_AGAIN = ".wm-watch-again"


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


def _db_state(character):
    """Snapshot the character's downtime state.

    Playwright's sync API runs an event loop, which Django's ORM refuses to use
    from the same thread, so the queries run in a worker thread.
    """

    def query():
        try:
            return {
                "balance": services.balance(character),
                "results": DowntimeResult.objects.filter(character=character).count(),
                "point_entries": character.downtime_point_entries.count(),
                "ledger": character.ledger_entries.count(),
            }
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(query).result()


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_spin_again_enabled_at_zero_points(transactional_db, live_server, width):
    """
    Spin again is enabled when balance is 0 after spending the last point.
    Clicking it replays the wheel without changing balance, ledger, or result count.
    """
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Borin")
    action = DowntimeAction.objects.get(club__slug=DEMO_CLUB_SLUG, name=BAKERY_NAME)
    assert action.cost == 1, "Test expects a 1-point action"

    session_id = _session_id(user)
    # Demo session attendance can award extra points, so set the balance to exactly 1.
    extra = services.balance(character) - 1
    if extra > 0:
        services.award(character, -extra, "Test setup: trim to 1 point", kind="remove")
    initial_balance = services.balance(character)
    assert initial_balance == 1, "Borin should start with 1 point"
    initial_results = DowntimeResult.objects.filter(character=character).count()
    initial_point_entries = character.downtime_point_entries.count()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/downtime/")
            page.wait_for_load_state("networkidle")

            page.locator(
                f'li.wm-chalk-job:has(h3:has-text("{BAKERY_NAME}")) '
                "form[hx-post] button[type=submit]"
            ).click()
            page.wait_for_selector(f"{MODAL} [data-downtime-wheel]", state="attached")

            # The spend is committed once the modal shows. Snapshot the state now.
            # The wheel outcome is random, so the coin ledger may or may not gain a
            # row: compare the replay against this snapshot, not against a fixed count.
            after_spend = _db_state(character)
            assert after_spend["balance"] == 0
            assert after_spend["results"] == initial_results + 1
            assert after_spend["point_entries"] == initial_point_entries + 1

            chosen_before = page.locator(f"{MODAL} [data-downtime-wheel]").get_attribute(
                "data-chosen"
            )
            # Tag the first wheel node so a replaced node can be told apart.
            page.evaluate(
                "document.querySelector('#app-modal [data-downtime-wheel]')"
                ".setAttribute('data-first-spin', '1')"
            )

            # "Spin again" must be enabled at 0 points, and the click must hit /replay/.
            spin_again = page.locator(WATCH_AGAIN)
            assert spin_again.is_enabled(), "Watch again should be enabled at 0 points"
            assert page.locator(SPIN_AGAIN).count() == 0, "no paid spin at 0 points"
            with page.expect_response(lambda r: "/replay/" in r.url) as replay:
                spin_again.click()
            assert replay.value.status == 200

            # The replay swaps in a fresh wheel node holding the same stored result.
            _wait_for(
                page,
                "!document.querySelector('#app-modal [data-downtime-wheel]')"
                ".hasAttribute('data-first-spin')",
            )
            wheel = page.locator(f"{MODAL} [data-downtime-wheel]")
            assert wheel.get_attribute("data-chosen") == chosen_before
        finally:
            browser.close()

    # Replay is free: nothing changed since the spend.
    assert _db_state(character) == after_spend


@pytest.mark.browser
def test_double_click_take_the_job_charges_once(transactional_db, live_server):
    """A double-click on "Start" charges the cost once, once only."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    action = DowntimeAction.objects.get(club__slug=DEMO_CLUB_SLUG, name=BAKERY_NAME)
    session_id = _session_id(user)
    initial_balance = services.balance(character)
    initial_results = DowntimeResult.objects.filter(character=character).count()

    held_routes = []
    released = threading.Event()

    def hold_spend(route):
        if route.request.method == "POST":
            held_routes.append(route)
            released.wait(timeout=10)
        route.continue_()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.route("**/spend/*", hold_spend)

            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/downtime/")
            page.wait_for_load_state("networkidle")

            # Double-click "Start" on the bakery job card.
            page.locator(
                f'li.wm-chalk-job:has(h3:has-text("{BAKERY_NAME}")) '
                "form[hx-post] button[type=submit]"
            ).dblclick()

            # Let the held request proceed to the server.
            released.set()

            # The result loads into the modal once the spend completes.
            page.wait_for_selector(MODAL, state="visible", timeout=5000)
        finally:
            browser.close()

    character.refresh_from_db()
    assert services.balance(character) == initial_balance - action.cost
    assert DowntimeResult.objects.filter(character=character).count() == initial_results + 1


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_balance_updates_after_spend(transactional_db, live_server, width):
    """After spending downtime points, the balance and button state update on modal close.

    Steps:
    1. Open downtime page (balance shows 2 points)
    2. Click "Start" on Work at a bakery (cost 1)
    3. Close the result modal with the Close button
    4. Assert balance shows "1 downtime point"
    5. Click "Start" again
    6. Close the result modal
    7. Assert balance shows "0 downtime points"
    8. Assert the "Start" button is disabled with reason text
    """
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    action = DowntimeAction.objects.get(club__slug=DEMO_CLUB_SLUG, name=BAKERY_NAME)
    session_id = _session_id(user)
    # Demo session attendance can award extra points, so set the balance to exactly 2.
    extra = services.balance(character) - 2
    if extra > 0:
        services.award(character, -extra, "Test setup: trim to 2 points", kind="remove")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/downtime/")
            page.wait_for_load_state("networkidle")

            # Initial balance should be 2 points
            balance = page.locator("#downtime-balance")
            expect = __import__("playwright.sync_api", fromlist=["expect"]).expect
            expect(balance).to_contain_text("2 downtime point")

            # First spend: click Start
            job_button = page.locator(
                "li.wm-chalk-job", has=page.locator("h3", has_text=BAKERY_NAME)
            ).locator("form[hx-post] button[type=submit]")
            job_button.click()

            # Wait for modal to appear
            page.wait_for_selector(MODAL, state="visible", timeout=5000)

            # Close the modal with Close button
            page.locator("#app-modal .modal-footer button[data-bs-dismiss='modal']").click()

            # Wait for modal to close
            page.wait_for_selector(MODAL, state="hidden", timeout=5000)

            # Assert balance updated to 1 point
            expect(balance).to_contain_text("1 downtime point")

            # Second spend: click Start again
            job_button.click()

            # Wait for modal to appear
            page.wait_for_selector(MODAL, state="visible", timeout=5000)

            # Close the modal
            page.locator("#app-modal .modal-footer button[data-bs-dismiss='modal']").click()

            # Wait for modal to close
            page.wait_for_selector(MODAL, state="hidden", timeout=5000)

            # Assert balance updated to 0 points
            expect(balance).to_contain_text("0 downtime point")

            # Assert button is disabled with reason text
            expect(job_button).to_be_disabled()
            reason = page.locator(f"#why-{action.pk}")
            expect(reason).to_contain_text("Not enough downtime points")

        finally:
            browser.close()

    # Verify server state matches
    character.refresh_from_db()
    assert services.balance(character) == 0


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_escape_during_fade_in_closes_modal(transactional_db, live_server, width):
    """Escape closes the modal even if pressed during the fade-in.

    Bootstrap 5.3.3 Modal.hide() returns early while _isTransitioning is true,
    so an Escape keydown during the fade-in would be dropped without a retry.
    The modal.js keydown handler remembers the Escape and retries hide() on
    shown.bs.modal.
    """
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    session_id = _session_id(user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/downtime/")
            page.wait_for_load_state("networkidle")

            # Open the spend modal.
            job_button = page.locator(
                "li.wm-chalk-job", has=page.locator("h3", has_text=BAKERY_NAME)
            ).locator("form[hx-post] button[type=submit]")
            job_button.click()

            # Wait for the modal to start showing (class 'show' added).
            _wait_for(
                page,
                "document.getElementById('app-modal').classList.contains('show')",
            )

            # Press Escape right away while the modal is still fading in.
            page.keyboard.press("Escape")

            # The modal should close: 'show' class removed.
            _wait_for(
                page,
                "!document.getElementById('app-modal').classList.contains('show')",
            )
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_escape_after_fade_in_closes_modal(transactional_db, live_server, width):
    """Escape closes the modal after the fade-in completes (regression guard).

    This test should pass both with and without the fix because the modal is
    fully shown and Bootstrap's built-in Escape handler works.
    """
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    session_id = _session_id(user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/downtime/")
            page.wait_for_load_state("networkidle")

            # Open the spend modal.
            job_button = page.locator(
                "li.wm-chalk-job", has=page.locator("h3", has_text=BAKERY_NAME)
            ).locator("form[hx-post] button[type=submit]")
            job_button.click()

            # Wait for the modal to start showing.
            _wait_for(
                page,
                "document.getElementById('app-modal').classList.contains('show')",
            )

            # Set a flag when shown.bs.modal fires, then wait for it.
            page.evaluate(
                "() => {"
                "  const el = document.getElementById('app-modal');"
                "  if (!el.dataset.shownDone) {"
                "    el.addEventListener('shown.bs.modal', () => { el.dataset.shownDone = '1'; });"
                "    el.dataset.shownDone = '0';"
                "  }"
                "}"
            )
            _wait_for(
                page,
                "document.getElementById('app-modal').dataset.shownDone === '1'",
            )

            # Press Escape once the modal is fully settled.
            page.keyboard.press("Escape")

            # The modal should close.
            _wait_for(
                page,
                "!document.getElementById('app-modal').classList.contains('show')",
            )
        finally:
            browser.close()


def _pin_outcome(n_items, coins=130):
    """Pin the bakery to one outcome: coins and n_items items (the first is rare)."""
    from downtime.models import DowntimeEntry, DowntimeEntryItem
    from items.models import Item

    action = DowntimeAction.objects.get(club__slug=DEMO_CLUB_SLUG, name=BAKERY_NAME)
    action.entries.all().delete()
    entry = DowntimeEntry.objects.create(action=action, label="Pinned win", coins=coins, weight=1)
    items = list(Item.objects.filter(club__slug=DEMO_CLUB_SLUG).order_by("pk")[:n_items])
    assert len(items) == n_items
    for i, item in enumerate(items):
        if i == 0:
            Item.objects.filter(pk=item.pk).update(rarity="rare")
        DowntimeEntryItem.objects.create(entry=entry, item=item, quantity=1)
    return action


def _run_win(
    live_server,
    width,
    n_items,
    coins=130,
    reduced=False,
    skip=False,
    check=None,
    height=800,
    scheme="light",
):
    from playwright.sync_api import sync_playwright

    from tests.browser import session_cookie

    _seed_demo()
    _pin_outcome(n_items, coins)
    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    services.award(character, 5, "Test setup")
    session = session_cookie(user)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": width, "height": height},
            color_scheme=scheme,
            reduced_motion="reduce" if reduced else "no-preference",
        )
        context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/downtime/")
            page.wait_for_load_state("networkidle")
            page.locator("li.wm-chalk-job", has=page.locator("h3", has_text=BAKERY_NAME)).locator(
                "form[hx-post] button[type=submit]"
            ).click()
            page.wait_for_selector(MODAL, state="visible", timeout=5000)
            if skip:
                page.locator("[data-wheel-skip]").click()
            page.wait_for_selector(
                "#app-modal [data-wheel-result]:not([data-result-url]):not([hidden])",
                state="visible",
                timeout=15000,
            )
            check(page)
        finally:
            browser.close()


def _ledger_balance(character_name="Aria"):
    from ledger import services as ledger_services

    return ledger_services.coin_balance(
        Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith=character_name)
    )


@pytest.mark.browser
@pytest.mark.story("U975")
@pytest.mark.parametrize("width", [1280, 390])
def test_win_cards_glow_and_purse_match_ledger(transactional_db, live_server, width):
    from playwright.sync_api import expect

    seen = {}

    def check(page):
        result = page.locator("#app-modal [data-wheel-result]")
        expect(result.locator("[data-fanfare]")).to_have_count(1)
        expect(result.locator("li.wm-reward-card[data-wm-reveal-item]")).to_have_count(2)
        expect(result.locator('[data-wm-rarity="glow"]')).to_have_count(1)
        expect(result.locator(".wm-reward-card--coins")).to_have_count(1)
        purse = result.locator("[data-purse-after-cp]")
        expect(purse).to_have_attribute("data-wm-coins-state", "settled", timeout=8000)
        seen["before"] = int(purse.get_attribute("data-purse-before-cp"))
        seen["after"] = int(purse.get_attribute("data-purse-after-cp"))
        # The result is in view and the card text has a colour that differs from its background.
        box = result.bounding_box()
        body = page.locator("#app-modal .modal-body").bounding_box()
        assert box["y"] + 40 < body["y"] + body["height"]
        colours = page.locator("#app-modal li.wm-reward-card").first.evaluate(
            "e => [getComputedStyle(e).color, getComputedStyle(e).backgroundColor]"
        )
        assert colours[0] != colours[1]

    _run_win(live_server, width, 2, check=check)
    assert seen["after"] == _ledger_balance()
    assert seen["after"] - seen["before"] == 130


@pytest.mark.browser
@pytest.mark.story("U975")
def test_win_skip_replay_and_reduced_motion(transactional_db, live_server):
    from playwright.sync_api import expect

    def skipped(page):
        expect(page.locator("#app-modal [data-wm-fanfare-replay]")).to_be_hidden()
        expect(page.locator("#app-modal [data-wm-fanfare-sound]")).to_have_count(0)
        expect(page.locator("#app-modal [data-sound-toggle]")).to_have_count(1)
        expect(page.locator("#app-modal .wm-watch-again")).to_have_count(1)
        expect(page.locator("#app-modal .wm-fanfare--armed")).to_have_count(0)

    _run_win(live_server, 1280, 2, skip=True, check=skipped)

    def reduced(page):
        card = page.locator("#app-modal li.wm-reward-card").first
        assert card.evaluate("e => getComputedStyle(e).opacity") == "1"
        expect(page.locator("#app-modal [data-purse-after-cp]")).to_have_attribute(
            "data-wm-coins-state", "settled"
        )

    _run_win(live_server, 1280, 2, reduced=True, check=reduced)

    def again(page):
        page.locator("#app-modal .wm-watch-again").click()
        page.wait_for_selector(
            "#app-modal [data-wheel-result]:not([data-result-url]):not([hidden])",
            state="visible",
            timeout=15000,
        )
        expect(page.locator("#app-modal li.wm-reward-card")).to_have_count(2)
        expect(page.locator("#app-modal [data-fanfare]")).to_have_count(1)

    _run_win(live_server, 1280, 2, skip=True, check=again)


@pytest.mark.browser
@pytest.mark.story("U975")
@pytest.mark.parametrize("n_items,coins", [(0, 0), (0, 130), (1, 130), (6, 130)])
def test_win_fits_phone(transactional_db, live_server, n_items, coins):
    from playwright.sync_api import expect

    def check(page):
        cards = page.locator("#app-modal .wm-reward-card")
        expect(cards).to_have_count(n_items + (1 if coins else 0))
        body = page.locator("#app-modal .modal-body").bounding_box()
        for card in cards.all():
            assert card.bounding_box()["width"] <= body["width"]
        if not n_items and not coins:
            expect(page.locator("#app-modal [data-fanfare]")).to_have_count(0)
        nxt = page.locator("#app-modal .wm-next-job").first
        if nxt.count():
            top = nxt.bounding_box()["y"]
            assert top < 800 * 2

    _run_win(live_server, 390, n_items, coins=coins, skip=True, check=check)


COIN_CONTRAST_JS = """
() => {
  const parse = (c) => c.match(/[\\d.]+/g).map(Number);
  const lum = ([r, g, b]) => {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const background = (el) => {
    for (let n = el; n; n = n.parentElement) {
      const c = parse(getComputedStyle(n).backgroundColor);
      if (c.length < 4 || c[3] > 0.9) return c;
    }
    return [255, 255, 255];
  };
  return Array.from(document.querySelectorAll('#app-modal .wm-coin-unit')).map((el) => {
    const a = lum(parse(getComputedStyle(el).color)), b = lum(background(el));
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
  });
}
"""


@pytest.mark.browser
@pytest.mark.story("U1025")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("size", [(390, 844), (320, 568), (844, 390), (667, 375)])
def test_win_popup_buttons_fit_the_viewport(transactional_db, live_server, size, scheme):
    width, height = size

    def inside(box):
        return (
            box["x"] >= -0.5
            and box["y"] >= -0.5
            and box["x"] + box["width"] <= width + 0.5
            and box["y"] + box["height"] <= height + 0.5
        )

    def check(page):
        page.wait_for_selector(
            "#app-modal [data-wm-fanfare-state=done]", state="attached", timeout=15000
        )
        page.wait_for_timeout(500)
        footer = page.locator("#app-modal .modal-footer .btn:visible").all()
        assert footer
        for button in footer:
            box = button.bounding_box()
            assert inside(box), f"{button.inner_text()!r} outside {size}: {box}"
            assert box["height"] >= 43.5, f"{button.inner_text()!r} is {box['height']}px tall"
        close = page.locator("#app-modal .modal-header .btn-close")
        assert inside(close.bounding_box())
        for button in page.locator("#app-modal .modal-body .btn:visible").all():
            box = button.bounding_box()
            assert 0 <= box["x"] and box["x"] + box["width"] <= width + 0.5, box
        assert (
            page.locator(
                "#app-modal [data-sound-toggle]:visible, #app-modal [data-wm-fanfare-sound]:visible"
            ).count()
            == 1
        )
        assert (
            page.locator(
                "#app-modal .wm-watch-again:visible, #app-modal [data-wm-fanfare-replay]:visible"
            ).count()
            == 1
        )
        ratios = page.evaluate(COIN_CONTRAST_JS)
        assert ratios
        for ratio in ratios:
            assert ratio >= 4.5, f"coin unit contrast {ratio:.2f} in {scheme} at {size}"

    _run_win(live_server, width, 2, height=height, scheme=scheme, check=check)
