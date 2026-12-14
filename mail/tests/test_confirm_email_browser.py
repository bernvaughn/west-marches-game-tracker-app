"""Browser regression: Confirm email change keeps its styling under CSP.

Covers the anonymous confirmation flow on /mail/email/confirm/<token>/ with the
real CSP enforced (style-src 'self', no unsafe-inline):

- GET a valid link: the public card, both email addresses and the Confirm
  change button render; no CSP violations; the token is not consumed.
- POST the form through Chromium: the success screen renders, the email is
  changed in the database and the token is consumed; no CSP violations.
- Reopen the consumed link: the invalid-link message renders; no CSP violations.

Django ORM access happens outside the ``sync_playwright()`` block: Playwright's
sync API runs an event loop on the thread, which Django rejects for ORM calls.
"""

import pytest
from django.urls import reverse
from playwright.sync_api import sync_playwright

from conftest import csp_violations
from mail.models import OneTimeToken
from mail.tokens import consume, issue

pytestmark = [pytest.mark.story("E9")]

NEW_EMAIL = "alice-csp@example.com"


@pytest.fixture
def confirm_token(player, club):
    """A valid, unused email_change token for the player's club."""
    extra = {"new_email": NEW_EMAIL, "old_email": player.email}
    return issue("email_change", player, club=club, extra=extra)


@pytest.fixture
def confirm_url(live_server, confirm_token):
    return live_server.url + reverse("mail_public:confirm_email", args=[confirm_token])


def _open(page, url):
    page.goto(url)
    page.wait_for_load_state("networkidle")


def _assert_no_csp_violations(_csp_guard):
    violations = csp_violations(_csp_guard)
    assert violations == [], "CSP violations detected:\n  " + "\n  ".join(violations)


@pytest.mark.browser
def test_confirm_email_get_shows_styled_page(
    transactional_db, _csp_guard, player, club, confirm_token, confirm_url
):
    """GET on a valid link shows the styled card and leaves the token intact."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 720})
        page = context.new_page()
        console_messages = []

        def on_console(message):
            console_messages.append(f"[{message.type}] {message.text}")

        page.on("console", on_console)
        try:
            _open(page, confirm_url)

            # Public card styling applied from the same-origin stylesheet.
            card = page.locator(".card")
            card.wait_for(state="visible")
            assert card.count() >= 1

            # The change is shown: new email prominent, current email present.
            assert page.get_by_text(NEW_EMAIL).is_visible()
            assert page.get_by_text(player.email).is_visible()
            assert page.get_by_text(
                "Please confirm that you want to change your email address to:"
            ).is_visible()

            # The styled action button is present.
            confirm = page.get_by_role("button", name="Confirm change")
            confirm.wait_for(state="visible")
            assert confirm.is_visible()

            _assert_no_csp_violations(_csp_guard)
        finally:
            if console_messages:
                print("\nCONSOLE:\n" + "\n".join(console_messages))
            browser.close()

    # Anonymous GET is read-only: email unchanged, token not consumed.
    player.refresh_from_db()
    assert player.email != NEW_EMAIL
    token = OneTimeToken.objects.filter(purpose="email_change", user=player, club=club).first()
    assert token is not None
    assert token.used_at is None


@pytest.mark.browser
def test_confirm_email_post_shows_success(
    transactional_db, _csp_guard, player, club, confirm_token, confirm_url
):
    """POST through Chromium changes the email and shows the styled success screen."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 720})
        page = context.new_page()
        console_messages = []

        def on_console(message):
            console_messages.append(f"[{message.type}] {message.text}")

        page.on("console", on_console)
        try:
            # GET first so the anonymous session has its CSRF cookie.
            _open(page, confirm_url)
            assert page.get_by_role("button", name="Confirm change").is_visible()

            with page.expect_navigation():
                page.get_by_role("button", name="Confirm change").click()
            page.wait_for_load_state("networkidle")

            # Success screen with public alert styling.
            assert page.get_by_text("Email address changed successfully.").is_visible()
            assert page.get_by_text(NEW_EMAIL).is_visible()
            assert page.get_by_text(
                "You can now sign in using your new email address."
            ).is_visible()

            _assert_no_csp_violations(_csp_guard)
        finally:
            if console_messages:
                print("\nCONSOLE:\n" + "\n".join(console_messages))
            browser.close()

    # The email was changed and the token consumed.
    player.refresh_from_db()
    assert player.email == NEW_EMAIL
    token = OneTimeToken.objects.filter(purpose="email_change", user=player, club=club).first()
    assert token is not None
    assert token.used_at is not None


@pytest.mark.browser
def test_confirm_email_replay_shows_invalid_link(
    transactional_db, _csp_guard, player, club, confirm_token, confirm_url
):
    """Reopening a consumed link shows the invalid-link message with no CSP violations."""
    # Consume the token through the real consumption path.
    consume(confirm_token, "email_change")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 720})
        page = context.new_page()
        console_messages = []

        def on_console(message):
            console_messages.append(f"[{message.type}] {message.text}")

        page.on("console", on_console)
        try:
            _open(page, confirm_url)

            assert page.get_by_text("Invalid or expired link.").is_visible()
            assert page.get_by_text(
                "This confirmation link is no longer valid. It may have already "
                "been used or expired (links expire after 24 hours)."
            ).is_visible()

            _assert_no_csp_violations(_csp_guard)
        finally:
            if console_messages:
                print("\nCONSOLE:\n" + "\n".join(console_messages))
            browser.close()
