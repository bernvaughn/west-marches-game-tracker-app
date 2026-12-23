"""Browser test: the magic item request modal submits via its submit button.

A player opens Borin Stonefist's magic step, clicks "Request a new item" on an
open common slot, fills the Item name and Description fields, clicks "Send
request", and the slot shows "Waiting for a club admin to decide".

The modal footer previously held only a Cancel button, so the form could not be
submitted from the browser (``form.requestSubmit()`` worked, but there was no
``type="submit"`` control). This test asserts the submit button exists, then
exercises the full request flow.
"""

import time

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from accounts.models import User
from player_characters.models import Character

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


@pytest.mark.browser
def test_magic_request_modal_sends_request(transactional_db, live_server):
    """Request a new magic item from the modal; slot shows Waiting for a club admin to decide."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Borin Stonefist")
    # Make sure the magic step is open for Borin.
    character.starting_equipment_claimed = True
    character.save(update_fields=["starting_equipment_claimed"])
    session_id = _session_id(user)
    step_url = reverse(
        "starting_equipment:magic_step",
        kwargs={"club_slug": DEMO_CLUB_SLUG, "character_pk": character.pk},
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(live_server.url + step_url)
            page.wait_for_load_state("networkidle")

            # Open the request modal on an open common slot.
            page.locator('button:has-text("Request a new item")').first.click()
            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)

            # The submit button must exist; without it the form cannot be sent.
            submit = page.locator(f'{MODAL_CONTENT} button[type="submit"]')
            submit.wait_for(state="visible", timeout=5000)
            assert submit.count() == 1
            assert submit.inner_text() == "Send request"

            # Fill both required fields.
            page.locator(f"{MODAL_CONTENT} #id_name").fill("Flame Tongue")
            page.locator(f"{MODAL_CONTENT} #id_description").fill(
                "A sword that bursts into flame on command."
            )

            # Submit the request.
            submit.click()

            # The modal closes and the slot shows "Waiting for a club admin to decide".
            page.wait_for_selector(MODAL_CONTENT, state="hidden", timeout=5000)
            _wait_for(
                page,
                "document.body.textContent.includes('Waiting for a club admin to decide')",
            )
            assert page.evaluate("document.body.textContent.includes('Flame Tongue')")
        finally:
            browser.close()


@pytest.mark.browser
def test_magic_request_modal_has_submit_button(transactional_db, live_server):
    """The request modal footer contains a submit button (regression for the bug)."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Borin Stonefist")
    character.starting_equipment_claimed = True
    character.save(update_fields=["starting_equipment_claimed"])
    session_id = _session_id(user)
    step_url = reverse(
        "starting_equipment:magic_step",
        kwargs={"club_slug": DEMO_CLUB_SLUG, "character_pk": character.pk},
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(live_server.url + step_url)
            page.wait_for_load_state("networkidle")

            page.locator('button:has-text("Request a new item")').first.click()
            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)

            # This assertion fails if the modal has no submit button.
            submit = page.locator(f'{MODAL_CONTENT} button[type="submit"]')
            submit.wait_for(state="visible", timeout=5000)
            assert submit.count() >= 1
        finally:
            browser.close()
