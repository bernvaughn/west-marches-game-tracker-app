"""Browser test: approving a magic item request opens the item create form.

The approve modal's primary button links to items:create?magic_request=<pk>.
Opening it shows the item form pre-filled with the request's name and description
with the rarity locked; submitting creates the item, grants it to the character,
and marks the request approved. Declining still needs a note, works, and closes
the modal.

Run with: uv run pytest -m browser starting_equipment/tests/test_magic_decide_browser.py
"""

import time

import pytest
from django.core.management import call_command
from django.test import Client

from accounts.models import Club, Membership, Message, User
from player_characters.models import Character
from starting_equipment.models import MagicItemRequest, MagicStartingSlot

DEMO_CLUB_SLUG = "demo"
MODAL_CONTENT = "#app-modal .modal-content"


def _seed_demo():
    call_command("seed_demo", verbosity=0)


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _wait_for(page, expression, timeout=8.0):
    # The app CSP has no unsafe-eval, so page.wait_for_function cannot run.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


def _make_pending_request(club):
    """Create Aria Windrunner's magic slot and a pending magic item request."""
    alice = Membership.objects.get(user__email="alice@example.com", club=club)
    character = Character.objects.get(club=club, owner=alice, name="Aria Windrunner")
    slot = MagicStartingSlot.objects.create(
        character=character,
        rarity="uncommon",
        position=1,
        state=MagicStartingSlot.State.REQUESTED,
    )
    request = MagicItemRequest.objects.create(
        club=club,
        character=character,
        slot=slot,
        name="Glimmercap",
        description="A curious little cap that glimmers in the dark.",
        status=MagicItemRequest.Status.PENDING,
    )
    slot.request = request
    slot.save(update_fields=["request"])
    msg = Message.objects.create(
        club=club,
        sender=alice,
        character=character,
        body="Aria Windrunner requests Potion of Healing.",
        kind=Message.Kind.MAGIC_ITEM_REQUEST,
    )
    request.message = msg
    request.save(update_fields=["message"])
    return request


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_approve_magic_item_request_opens_item_form(transactional_db, live_server, width):
    """Approve links to the item create form; submitting approves the request."""
    _seed_demo()
    club = Club.objects.get(slug=DEMO_CLUB_SLUG)
    admin = User.objects.get(email="gm@example.com")
    request = _make_pending_request(club)

    session_id = _session_id(admin)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/messages/?status=all")
            page.wait_for_load_state("networkidle")

            # Open the approve modal for this magic request (URL under .../requests/magic/...).
            page.locator('a[aria-label="Approve"][href*="/magic/"]').click()
            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)

            # Primary button links to items:create?magic_request=<pk>; no submit button.
            expected_url = f"/c/{DEMO_CLUB_SLUG}/items/new/?magic_request={request.pk}"
            link = page.locator(f'{MODAL_CONTENT} a[href="{expected_url}"]')
            link.wait_for(state="visible", timeout=5000)
            assert link.count() == 1
            assert link.inner_text().strip() == "Continue to item creation"
            assert page.locator(f'{MODAL_CONTENT} button[type="submit"]').count() == 0

            # Open the item form.
            link.click()
            page.wait_for_selector(f"{MODAL_CONTENT} #id_name", state="visible", timeout=5000)
            assert page.locator(f"{MODAL_CONTENT} #id_name").input_value() == "Glimmercap"
            assert (
                page.locator(f"{MODAL_CONTENT} #id_description").input_value()
                == "A curious little cap that glimmers in the dark."
            )
            # Rarity locked to the slot's rarity.
            rarity = page.locator(f"{MODAL_CONTENT} #id_rarity")
            assert rarity.input_value() == "uncommon"
            assert rarity.is_disabled()

            # Create the item: modal closes and the request shows as approved.
            page.locator(f'{MODAL_CONTENT} button:has-text("Create item")').click()
            page.wait_for_selector(MODAL_CONTENT, state="hidden", timeout=5000)
            _wait_for(page, "document.body.textContent.includes('Approved')")
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_decline_magic_item_request_needs_note_and_closes(transactional_db, live_server, width):
    """Decline needs a note, then works and closes the modal."""
    _seed_demo()
    club = Club.objects.get(slug=DEMO_CLUB_SLUG)
    admin = User.objects.get(email="gm@example.com")
    _make_pending_request(club)

    session_id = _session_id(admin)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/accounts/messages/?status=all")
            page.wait_for_load_state("networkidle")

            # Decline this specific magic request (its URL is under .../requests/magic/...).
            page.locator('a[aria-label="Decline"][href*="/magic/"]').click()
            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)

            # A note is required: declining without one stays in the modal.
            page.locator(f'{MODAL_CONTENT} button:has-text("Decline")').click()
            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)
            assert page.locator(f"{MODAL_CONTENT} #id_decision_note").is_visible()

            page.locator(f"{MODAL_CONTENT} #id_decision_note").fill("Too powerful for level 5.")
            page.locator(f'{MODAL_CONTENT} button:has-text("Decline")').click()
            page.wait_for_selector(MODAL_CONTENT, state="hidden", timeout=5000)
            _wait_for(page, "document.body.textContent.includes('Declined')")
        finally:
            browser.close()
