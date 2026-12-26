"""Browser regression test for the inbox Give flow (flow 7).

Covers:
- A single coins grant: Review summary names the character and amount,
  Back returns to the form keeping the values, Review again, Give grants,
  the modal closes and the Granted list shows the grant.
- Batch **Back** returns to the form showing "Batch: 2 grants".
- A map-only batch confirms and shows a Granted entry.

Run with: uv run pytest -m browser accounts/tests/test_inbox_give_browser.py
"""

import time

import pytest
from django.core.management import call_command

from accounts.models import User
from tests.browser import new_page, session_cookie

DEMO_CLUB_SLUG = "demo"
DEMO_GM_EMAIL = "gm@example.com"
MODAL = "#app-modal .modal-content"
MODAL_CLOSED = "document.getElementById('app-modal').classList.contains('show') === false"


def _click_give(page, selector):
    """Open the row's Give menu, then click the item that matches ``selector``."""
    # Alice's messages name Aria. Bob's handled message names no character.
    rows = page.locator("#inbox-list tbody tr").filter(has_text="Alice")
    row = rows.filter(has=page.locator(selector)).first
    row.locator(".wm-inbox-give-toggle").click()
    row.locator(selector).click()


def _wait_for(page, expression, timeout=5.0):
    # The app CSP has no unsafe-eval, so page.wait_for_function cannot run.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


def _seed_demo():
    call_command("seed_demo", verbosity=0)


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_inbox_give_flow_review_back_give_shows_granted(transactional_db, live_server, width):
    """A single coins grant can go Review, Back, Review, Give and lands in Granted."""
    _seed_demo()
    user = User.objects.get(email=DEMO_GM_EMAIL)
    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=width)
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/messages/?status=all")
            page.wait_for_load_state("networkidle")

            # Open Give coins on Alice's message.
            _click_give(page, '[aria-label="Give coins"]')
            page.wait_for_selector(MODAL, state="visible", timeout=5000)

            # Fill 5 gp.
            page.locator('input[name="coins_gp"]').fill("5")

            # Review -> summary names Aria Windrunner and 5 gp.
            page.locator('button:has-text("Review")').click()
            page.wait_for_selector(':has-text("Aria Windrunner")', timeout=5000)
            page.wait_for_selector(':has-text("5 gp")', timeout=5000)

            # Back -> returns to the form keeping the 5 gp.
            page.locator('button:has-text("Back")').click()
            page.wait_for_selector('input[name="coins_gp"]', state="visible", timeout=5000)
            assert page.locator('input[name="coins_gp"]').input_value() == "5"

            # Review again.
            page.locator('button:has-text("Review")').click()
            page.wait_for_selector(':has-text("Aria Windrunner")', timeout=5000)
            page.wait_for_selector(':has-text("5 gp")', timeout=5000)

            # Give -> modal closes.
            page.locator(f'{MODAL} button:has-text("Give")').click()
            page.wait_for_selector(MODAL, state="hidden", timeout=5000)

            # The inbox list reloads (inboxChanged) once the modal closes.
            granted = page.locator(".wm-granted:visible").filter(has_text="Aria Windrunner")
            granted.first.wait_for(timeout=15000)
            assert granted.count() >= 1
            assert "5 gp" in granted.first.inner_text()
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_inbox_give_batch_back_returns_to_form(transactional_db, live_server, width):
    """Batch Back returns to the form showing 'Batch: 2 grants' (no loop)."""
    _seed_demo()
    user = User.objects.get(email=DEMO_GM_EMAIL)
    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=width)
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/messages/?status=all")
            page.wait_for_load_state("networkidle")

            # Batch: add two coins grants.
            _click_give(page, '[aria-label="Give coins"]')
            page.wait_for_selector(MODAL, state="visible", timeout=5000)
            page.locator('input[name="coins_gp"]').fill("10")
            page.locator('button:has-text("Add another item/coin")').click()
            page.wait_for_selector('text="Batch: 1 grant"', timeout=5000)
            page.locator('input[name="coins_gp"]').fill("5")
            page.locator('button:has-text("Add another item/coin")').click()
            page.wait_for_selector('text="Batch: 2 grants"', timeout=5000)

            # Review Batch.
            page.locator('button:has-text("Review Batch")').click()
            page.wait_for_selector('text="Batch Grant Summary"', timeout=5000)

            # Back -> returns to the form showing "Batch: 2 grants".
            page.locator('button:has-text("Back")').click()
            page.wait_for_selector('text="Batch: 2 grants"', timeout=5000)
            assert page.locator('text="Batch: 2 grants"').count() >= 1

            # Back must land on a clean form: no validation errors.
            assert page.locator(f"{MODAL} .invalid-feedback").count() == 0
            assert page.locator(f"{MODAL} :text('This field is required')").count() == 0

            # Review Batch then Give still grants.
            page.locator('button:has-text("Review Batch")').click()
            page.wait_for_selector('text="Batch Grant Summary"', timeout=5000)
            page.locator(f'{MODAL} button:has-text("Give")').click()
            page.wait_for_selector(MODAL, state="hidden", timeout=5000)
            granted = page.locator(".wm-granted:visible").filter(has_text="Aria Windrunner")
            granted.first.wait_for(timeout=15000)
            assert granted.count() >= 1
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_inbox_give_map_only_batch_grants(transactional_db, live_server, width):
    """A map-only batch confirms and shows a Granted entry."""
    _seed_demo()
    user = User.objects.get(email=DEMO_GM_EMAIL)
    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=width)
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/messages/?status=all")
            page.wait_for_load_state("networkidle")

            # Map-only batch: pick Discovered and Wolf Den, add to batch, confirm.
            # The map_kind radios are rendered as labels; click the Discovered label.
            _click_give(page, '[aria-label="Give map credit"]')
            page.wait_for_selector(MODAL, state="visible", timeout=5000)
            page.locator('label[for="id_map_kind_1"]').click()
            page.locator('select[name="location"]').select_option(index=2)
            page.locator('button:has-text("Add another item/coin")').click()
            page.wait_for_selector('text="Batch: 1 grant"', timeout=5000)
            page.locator('button:has-text("Review Batch")').click()
            page.wait_for_selector('text="Batch Grant Summary"', timeout=5000)
            page.locator(f'{MODAL} button:has-text("Give")').click()
            page.wait_for_selector(MODAL, state="hidden", timeout=5000)

            # The inbox list reloads (inboxChanged) once the modal closes.
            granted = page.locator(".wm-granted:visible").filter(has_text="Discovered")
            granted.first.wait_for(timeout=15000)
            assert granted.count() >= 1
        finally:
            browser.close()


# (kind, aria label, optional pre-review action, expected error text after Review)
GIVE_ERROR_CASES = [
    ('[aria-label="Give coins"]', None, "Enter an amount."),
    ('[aria-label="Give items"]', None, "Add at least one item."),
    ('[aria-label="Give map credit"]', 'label[for="id_map_kind_1"]', "Choose a location."),
]


@pytest.mark.browser
@pytest.mark.parametrize("label,pre_action,error", GIVE_ERROR_CASES)
@pytest.mark.parametrize("width", [1280, 390])
def test_inbox_give_escape_closes_after_review_error(
    transactional_db, live_server, label, pre_action, error, width
):
    """Escape closes a Give modal after Review re-renders the form with an error.

    The Review click is an htmx POST that swaps #app-modal .modal-content. The
    focused Review button leaves the DOM, so focus falls to BODY and Escape no
    longer closes the modal unless focus is moved back into the modal.
    """
    _seed_demo()
    user = User.objects.get(email=DEMO_GM_EMAIL)
    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=width)
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/messages/?status=all")
            page.wait_for_load_state("networkidle")

            _click_give(page, label)
            page.wait_for_selector(MODAL, state="visible", timeout=5000)
            if pre_action:
                page.locator(pre_action).click()
            page.locator('button:has-text("Review")').click()
            page.wait_for_selector(f':has-text("{error}")', timeout=5000)

            page.keyboard.press("Escape")
            _wait_for(page, MODAL_CLOSED)
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_inbox_give_escape_closes_after_confirm(transactional_db, live_server, width):
    """Escape closes the Give coins modal after Review reaches the confirm step."""
    _seed_demo()
    user = User.objects.get(email=DEMO_GM_EMAIL)
    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=width)
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/messages/?status=all")
            page.wait_for_load_state("networkidle")

            _click_give(page, '[aria-label="Give coins"]')
            page.wait_for_selector(MODAL, state="visible", timeout=5000)
            page.locator('input[name="coins_gp"]').fill("5")
            page.locator('button:has-text("Review")').click()
            page.wait_for_selector(f'{MODAL} button[name="edit"]', timeout=5000)

            page.keyboard.press("Escape")
            _wait_for(page, MODAL_CLOSED)
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U1067")
@pytest.mark.parametrize("width", [1280, 390])
def test_inbox_give_escape_closes_while_review_sends(transactional_db, live_server, width):
    """Escape closes the pop-up while Review is in flight; the late reply does not reopen it."""
    _seed_demo()
    user = User.objects.get(email=DEMO_GM_EMAIL)
    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    held = []

    def on_route(route):
        if route.request.method == "POST":
            held.append(route)
        else:
            route.continue_()

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=width)
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/messages/?status=all")
            page.wait_for_load_state("networkidle")

            _click_give(page, '[aria-label="Give coins"]')
            page.wait_for_selector(MODAL, state="visible", timeout=5000)
            page.locator('input[name="coins_gp"]').fill("5")
            page.route("**/*", on_route)
            page.locator('button:has-text("Review")').click()
            # submit_once.js disables Review, so focus falls to body.
            _wait_for(page, "document.activeElement === document.body")
            assert held, "the Review POST should be held"

            page.keyboard.press("Escape")
            _wait_for(page, MODAL_CLOSED)

            for route in held:
                route.continue_()
            page.wait_for_timeout(500)
            assert page.evaluate(MODAL_CLOSED)
            assert (
                page.evaluate(
                    "document.querySelector('#app-modal .modal-content').innerHTML.trim()"
                )
                == ""
            )
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U1068")
@pytest.mark.parametrize("width", [1280, 390])
def test_inbox_give_map_credit_reopens_after_close(transactional_db, live_server, width):
    """Give map credit opens again after the first pop-up is closed."""
    _seed_demo()
    user = User.objects.get(email=DEMO_GM_EMAIL)
    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=width)
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/messages/?status=all")
            page.wait_for_load_state("networkidle")

            for _ in range(2):
                _click_give(page, '[aria-label="Give map credit"]')
                page.wait_for_selector(MODAL, state="visible", timeout=5000)
                page.keyboard.press("Escape")
                _wait_for(page, MODAL_CLOSED)
        finally:
            browser.close()
