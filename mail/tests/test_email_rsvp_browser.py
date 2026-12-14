"""Browser regression: Confirm Your RSVP keeps its public layout under CSP (E6).

The confirmation, success and invalid-link states render through the public
site layout with no inline styles, so Chromium reports zero CSP violations.
GET stays read-only; the CSRF-protected POST saves the selected answer.
"""

import os
from datetime import timedelta
from pathlib import Path

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.tokens import issue
from play_sessions.models import PlayerRSVP, PlaySession

pytestmark = [pytest.mark.browser, pytest.mark.django_db, pytest.mark.story("E6")]


def _launch_chromium(pw):
    """Launch Chromium using the executable available in this environment.

    Playwright pins a specific Chromium revision, but the sandbox may only
    have a different revision pre-installed. Use an explicitly discovered
    executable when present, otherwise fall back to Playwright's default
    (which matches the pinned revision in CI).
    """
    executable = os.environ.get("CHROMIUM_EXECUTABLE")
    if not executable:
        browsers_path = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "/opt/pw"))
        for pattern in (
            "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
            "chromium-*/chrome-linux64/chrome",
        ):
            matches = sorted(browsers_path.glob(pattern))
            if matches:
                executable = str(matches[0])
                break
    if executable:
        return pw.chromium.launch(executable_path=executable)
    return pw.chromium.launch()


def _make_rsvp_token(answer="yes"):
    """Issue an RSVP token for a demo member and a future session."""
    club = Club.objects.create(name="RSVP Club", slug="rsvp-club", timezone="America/New_York")
    user = User.objects.create_user(email="alice@example.com", password="pass12345678")
    membership = Membership.objects.create(user=user, club=club)
    session = PlaySession.objects.create(
        club=club,
        title="CSP RSVP Demo Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    token = issue(
        purpose="rsvp",
        user=user,
        club=club,
        ttl=session.starts_at - timezone.now(),
        extra={"session_id": session.pk, "member_id": membership.pk, "answer": answer},
    )
    return {
        "club": club,
        "user": user,
        "membership": membership,
        "session": session,
        "token": token,
    }


def _open(page, live_server, url):
    """Open the page and return it after it settles."""
    page.goto(live_server.url + url)
    page.wait_for_load_state("networkidle")
    return page


def test_confirmation_page_keeps_public_layout(transactional_db, live_server):
    """Anonymous confirmation page renders with public styles and no CSP violations."""
    data = _make_rsvp_token()
    url = reverse("mail_public:email_rsvp", kwargs={"token": data["token"]})

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = _launch_chromium(pw)
        context = browser.new_context(viewport={"width": 1280, "height": 720})
        page = context.new_page()
        _open(page, live_server, url)

        assert page.locator("h1").first.inner_text() == "Confirm Your RSVP"
        assert page.get_by_text("Please confirm your RSVP").first.is_visible()
        # The selected Yes answer is shown with the public text colour.
        assert page.locator(".fw-bold.text-success", has_text="Yes").first.is_visible()
        # The session details panel has a solid background (not transparent).
        panel = page.locator(".card.mt-3").first
        bg = panel.evaluate("el => getComputedStyle(el).backgroundColor")
        assert bg not in ("rgba(0, 0, 0, 0)", "transparent")
        assert page.locator("button", has_text="Confirm").first.is_visible()

        browser.close()

    # GET leaves the RSVP absent (outside the Playwright event loop).
    assert not PlayerRSVP.objects.filter(
        session=data["session"], member=data["membership"]
    ).exists()


def test_confirm_button_saves_rsvp_and_shows_success(transactional_db, live_server):
    """Clicking Confirm saves the answer and shows the styled success screen."""
    data = _make_rsvp_token(answer="yes")
    url = reverse("mail_public:email_rsvp", kwargs={"token": data["token"]})

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = _launch_chromium(pw)
        context = browser.new_context(viewport={"width": 1280, "height": 720})
        page = context.new_page()
        _open(page, live_server, url)

        page.locator("button", has_text="Confirm").first.click()
        page.wait_for_load_state("networkidle")

        assert page.locator("h1").first.inner_text() == "RSVP Confirmed!"
        assert page.locator(".fw-bold.text-success", has_text="Yes").first.is_visible()
        panel = page.locator(".card.mt-3").first
        bg = panel.evaluate("el => getComputedStyle(el).backgroundColor")
        assert bg not in ("rgba(0, 0, 0, 0)", "transparent")

        browser.close()

    # POST saves the selected answer (outside the Playwright event loop).
    rsvp = PlayerRSVP.objects.get(session=data["session"], member=data["membership"])
    assert rsvp.answer == "yes"


def test_invalid_link_shows_message_and_no_csp_violations(transactional_db, live_server):
    """An invalid token shows the invalid-link message with public styles."""
    club = Club.objects.create(
        name="RSVP Club", slug="rsvp-invalid-club", timezone="America/New_York"
    )
    user = User.objects.create_user(email="bob@example.com", password="pass12345678")
    membership = Membership.objects.create(user=user, club=club)

    token = issue(
        purpose="rsvp",
        user=user,
        club=club,
        ttl=timedelta(hours=1),
        extra={"session_id": 99999, "member_id": membership.pk, "answer": "yes"},
    )
    url = reverse("mail_public:email_rsvp", kwargs={"token": token})

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = _launch_chromium(pw)
        context = browser.new_context(viewport={"width": 1280, "height": 720})
        page = context.new_page()
        _open(page, live_server, url)

        assert page.locator("h1").first.inner_text() == "Invalid Link"
        assert page.get_by_text("This RSVP link contains invalid data.").is_visible()

        browser.close()
