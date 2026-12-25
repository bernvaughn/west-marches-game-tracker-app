"""Browser test: Club settings error messages appear on 400 responses.

htmx 2.0.4 does not swap 4xx responses by default. The opt-in handler in
htmx_errors.js allows forms with data-swap-on-400 to swap 400 responses.
This test verifies both the contact email card and the test email card
show their error texts when the server returns 400 via htmx.
"""

import time

import pytest
from django.test import Client, override_settings
from django.urls import reverse

RATELIMIT_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "test-club-settings-browser",
    }
}


def _session_id(user):
    """Log in before Playwright starts: its event loop blocks sync ORM calls."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _wait_for(page, expression, timeout=5.0):
    """Poll instead of wait_for_function (blocked by CSP no unsafe-eval)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


def _init_script_noise(message):
    """Filter out expected CSP noise from Playwright init script injection."""
    return message.location.get("url") == "about:srcdoc" and message.text.startswith(
        "Blocked script execution in 'about:srcdoc'"
    )


def _is_expected_400_error(message):
    """Filter out expected 400 errors from console."""
    return (
        message.type == "error"
        and "Failed to load resource" in message.text
        and "400 (Bad Request)" in message.text
    )


def _wait_for_htmx(page, timeout=5.0):
    """Wait for htmx to be initialized and ready."""
    _wait_for(page, "typeof htmx !== 'undefined' && htmx.config", timeout)


def _open_club_settings(pw, live_server, session_id, club):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": 1280, "height": 720})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    errors = []
    console_messages = []

    def on_console(message):
        if (
            message.type == "error"
            and not _init_script_noise(message)
            and not _is_expected_400_error(message)
        ):
            errors.append(message.text)
        console_messages.append(f"[{message.type}] {message.text}")

    page.on("console", on_console)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(live_server.url + reverse("accounts:club_settings", args=[club.slug]))
    page.wait_for_load_state("networkidle")
    _wait_for_htmx(page)
    return browser, page, errors, console_messages


def _contact_card(page):
    """Return the contact email card form locator."""
    return page.locator(".wm-card", has_text="Contact email").locator("form").first


def _contact_card_container(page):
    """Return the contact email card container (wm-card)."""
    return page.locator(".wm-card", has_text="Contact email")


def _test_card(page):
    """Return the test email card form locator."""
    return page.locator(".wm-card", has_text="Send a test email").locator("form")


def _test_card_container(page):
    """Return the test email card container (wm-card)."""
    return page.locator(".wm-card", has_text="Send a test email")


def _error_text(card, text):
    """Return the error text locator within a card."""
    return card.locator(".text-danger", has_text=text)


def _htmx_marker(page):
    """Return a locator for the htmx swap marker (page should not navigate)."""
    return page.locator("#main")


@pytest.mark.browser
def test_contact_email_invalid_shows_error(transactional_db, live_server, club, club_admin):
    """Invalid contact email shows 'Enter a valid email address.' on 400 via htmx."""
    from playwright.sync_api import sync_playwright

    session_id = _session_id(club_admin)
    with sync_playwright() as pw:
        browser, page, errors, console_messages = _open_club_settings(
            pw, live_server, session_id, club
        )
        try:
            # Prove we are on the htmx page (not a full navigation)
            initial_url = page.url
            page.wait_for_timeout(100)

            # First submission: invalid email that passes browser validation but fails Django
            # Use "a@b" - passes type=email but fails Django's validate_email
            contact = _contact_card(page)
            contact.wait_for(state="visible")
            contact.locator("#id_contact_email").fill("a@b")

            # Click the Save button (real htmx click)
            with page.expect_response(
                lambda r: r.request.method == "POST" and "contact-email" in r.url
            ) as resp_info:
                contact.locator("button[type=submit]").click()
            assert resp_info.value.status == 400
            print(f"First response: {resp_info.value.status}")

            # Page URL should not change (htmx swap, not navigation)
            assert page.url == initial_url

            # After htmx swap, re-locate the form
            contact = _contact_card(page)
            contact.wait_for(state="visible")

            # Error text should appear (htmx swap on 400)
            error = _error_text(contact, "Enter a valid email address.")
            error.wait_for(state="visible", timeout=3000)
            assert error.is_visible()
            print("Error text visible after 400")

            # Second submission: valid email -> 200 -> success should appear, error gone
            contact.locator("#id_contact_email").fill("valid@club.com")
            with page.expect_response(
                lambda r: r.request.method == "POST" and "contact-email" in r.url
            ) as resp_info2:
                contact.locator("button[type=submit]").click()
            assert resp_info2.value.status == 200
            print(f"Second response: {resp_info2.value.status}")

            # Page URL should not change
            assert page.url == initial_url

            # After htmx swap, re-locate the card container
            card = _contact_card_container(page)
            card.wait_for(state="visible")

            # Success alert should appear (in card, not in form), error gone
            success = card.locator(".alert-success", has_text="Contact email saved")
            success.wait_for(state="visible", timeout=3000)
            assert success.is_visible()
            # Error should be gone (form was replaced)
            contact = _contact_card(page)
            error = _error_text(contact, "Enter a valid email address.")
            assert not error.is_visible()
            assert errors == []
        except Exception:
            for msg in console_messages:
                print(f"CONSOLE: {msg}")
            raise
        finally:
            browser.close()


@override_settings(
    MAIL_ENABLED=True,
    RESEND_API_KEY="resend_test_key",
    CACHES=RATELIMIT_CACHE_SETTINGS,
)
@pytest.mark.browser
def test_test_email_no_recipient_shows_error(transactional_db, live_server, club, club_admin):
    """Test email with no recipient shows 'Select a recipient.' on 400 via htmx."""
    from django.core.cache import caches

    caches["default"].clear()

    from playwright.sync_api import sync_playwright

    session_id = _session_id(club_admin)
    with sync_playwright() as pw:
        browser, page, errors, console_messages = _open_club_settings(
            pw, live_server, session_id, club
        )
        try:
            # Prove we are on the htmx page (not a full navigation)
            initial_url = page.url
            page.wait_for_timeout(100)

            test_card = _test_card(page)
            test_card.wait_for(state="visible")
            # Verify button is not disabled
            btn = test_card.locator("button[type=submit]")
            btn.wait_for(state="visible")
            assert not btn.is_disabled()

            # First submission: no recipient (select empty option) -> 400 -> error should appear
            test_card.locator("#id_recipient").select_option(value="")
            with page.expect_response(
                lambda r: r.request.method == "POST" and "test-email" in r.url
            ) as resp_info:
                btn.click()
            assert resp_info.value.status == 400

            # Page URL should not change (htmx swap, not navigation)
            assert page.url == initial_url

            # After htmx swap, re-locate the card
            test_card = _test_card(page)
            test_card.wait_for(state="visible")

            # Error text should appear (htmx swap on 400)
            error = _error_text(test_card, "Select a recipient.")
            error.wait_for(state="visible", timeout=3000)
            assert error.is_visible()

            # Second submission: select recipient -> 200 -> error gone
            test_card.locator("#id_recipient").select_option(index=1)
            with page.expect_response(
                lambda r: r.request.method == "POST" and "test-email" in r.url
            ) as resp_info2:
                btn.click()
            assert resp_info2.value.status == 200

            # Page URL should not change
            assert page.url == initial_url

            # After htmx swap, re-locate the card
            test_card = _test_card(page)
            test_card.wait_for(state="visible")

            # Error gone
            assert not error.is_visible()
            assert errors == []
        except Exception:
            for msg in console_messages:
                print(f"CONSOLE: {msg}")
            raise
        finally:
            browser.close()


@pytest.mark.browser
def test_club_settings_mobile_width(transactional_db, live_server, club, club_admin):
    """Error messages appear at mobile width (390px) via htmx."""
    from playwright.sync_api import sync_playwright

    session_id = _session_id(club_admin)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 720})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        errors = []

        def on_console(message):
            if (
                message.type == "error"
                and not _init_script_noise(message)
                and not _is_expected_400_error(message)
            ):
                errors.append(message.text)

        page.on("console", on_console)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(live_server.url + reverse("accounts:club_settings", args=[club.slug]))
        page.wait_for_load_state("networkidle")
        _wait_for_htmx(page)

        try:
            # Prove we are on the htmx page (not a full navigation)
            initial_url = page.url
            page.wait_for_timeout(100)

            contact = _contact_card(page)
            contact.wait_for(state="visible")
            # Use "a@b" - passes browser type=email but fails Django
            contact.locator("#id_contact_email").fill("a@b")
            with page.expect_response(
                lambda r: r.request.method == "POST" and "contact-email" in r.url
            ) as resp_info:
                contact.locator("button[type=submit]").click()
            assert resp_info.value.status == 400

            # Page URL should not change (htmx swap, not navigation)
            assert page.url == initial_url

            # After htmx swap, re-locate the form
            contact = _contact_card(page)
            contact.wait_for(state="visible")

            error = _error_text(contact, "Enter a valid email address.")
            error.wait_for(state="visible", timeout=3000)
            assert error.is_visible()
            assert errors == []
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U1437")
@pytest.mark.story("U1438")
def test_contact_email_blank_and_remove(transactional_db, live_server, club, club_admin):
    """Blank save shows the error; Remove asks for a confirm, dismiss keeps, accept clears."""
    from playwright.sync_api import sync_playwright

    from mail.models import ClubMailSettings

    ClubMailSettings.objects.update_or_create(club=club, defaults={"contact_email": "a@club.com"})
    session_id = _session_id(club_admin)
    with sync_playwright() as pw:
        browser, page, errors, console_messages = _open_club_settings(
            pw, live_server, session_id, club
        )
        try:
            contact = _contact_card(page)
            contact.wait_for(state="visible")
            contact.locator("#id_contact_email").fill("")
            with page.expect_response(
                lambda r: r.request.method == "POST" and "contact-email" in r.url
            ):
                contact.get_by_role("button", name="Save contact email").click()
            _error_text(_contact_card(page), "Enter an email, or use Remove.").wait_for(
                state="visible", timeout=3000
            )

            remove = page.get_by_role("button", name="Remove contact email")
            page.once("dialog", lambda d: d.dismiss())
            remove.click()
            page.wait_for_timeout(300)
            page.reload()
            assert _contact_card(page).locator("#id_contact_email").input_value() == "a@club.com"
            remove = page.get_by_role("button", name="Remove contact email")

            page.once("dialog", lambda d: d.accept())
            with page.expect_response(
                lambda r: r.request.method == "POST" and "contact-email" in r.url
            ):
                remove.click()
            page.locator(".alert-success", has_text="Contact email removed").wait_for(
                state="visible", timeout=3000
            )
            page.reload()
            assert _contact_card(page).locator("#id_contact_email").input_value() == ""
        finally:
            browser.close()
