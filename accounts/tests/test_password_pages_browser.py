"""Password pages tick the rules while typing and can show the password."""

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from accounts import invites
from accounts.models import User
from accounts.tests import test_join_confirm as signup
from mail.tokens import issue
from tests.browser import new_page, session_cookie

pytestmark = [pytest.mark.browser, pytest.mark.story("U2467")]

# One password is typed in steps. Each step adds the next kind.
TYPED = ["password_no_lower", "password_no_upper", "password_no_number", "password_no_symbol"]

STATE_JS = """() => {
  const out = {};
  document.querySelectorAll('.wm-password-rules li[data-rule]').forEach(li => {
    out[li.dataset.rule] = li.textContent.includes('Not met') ? 'no'
      : (li.textContent.includes('Met') ? 'yes' : 'plain');
  });
  return out;
}"""
SCROLL_JS = "() => document.documentElement.scrollWidth <= window.innerWidth"


def _check_typing(page, field):
    states = page.evaluate(STATE_JS)
    assert states["password_too_short"] == "plain"
    assert states["password_too_common"] == "plain"
    field.fill("")
    field.press_sequentially("Zq7!")
    assert page.evaluate(STATE_JS)["password_too_short"] == "no"
    field.fill("")
    field.press_sequentially("zzzzzzzz")
    states = page.evaluate(STATE_JS)
    assert states["password_too_short"] == "yes"
    assert states["password_no_lower"] == "yes"
    assert states["password_no_upper"] == "no"
    assert states["password_no_number"] == "no"
    assert states["password_no_symbol"] == "no"
    assert states["password_too_common"] == "plain"
    field.fill("")
    field.press_sequentially("Zz1!zzzz")
    states = page.evaluate(STATE_JS)
    for code in TYPED:
        assert states[code] == "yes", code
    field.fill("")
    assert page.evaluate(STATE_JS)["password_no_upper"] == "plain"


def _check_show(page, form_selector="form"):
    button = page.locator(f"{form_selector} button.wm-show-password")
    assert button.count() == 1
    assert button.get_attribute("aria-pressed") == "false"
    for field in page.locator('input[autocomplete="new-password"]').all():
        field.fill("Zq7!mkwp")
    button.click()
    assert button.get_attribute("aria-pressed") == "true"
    assert button.inner_text() == "Hide password"
    for field in page.locator('input[autocomplete="new-password"]').all():
        assert field.get_attribute("type") == "text"
        assert field.input_value() == "Zq7!mkwp"
    button.click()
    for field in page.locator('input[autocomplete="new-password"]').all():
        assert field.get_attribute("type") == "password"
    for field in page.locator('input[autocomplete="new-password"]').all():
        field.fill("")


def _run(pw, url, field_selector, session=None, live=None, scheme="light"):
    browser = pw.chromium.launch()
    try:
        context = browser.new_context(viewport={"width": 375, "height": 800}, color_scheme=scheme)
        if session:
            context.add_cookies([{"name": "sessionid", "value": session, "url": live}])
        page = context.new_page()
        page.goto(url)
        page.wait_for_selector(field_selector)
        assert page.evaluate(SCROLL_JS)
        _check_typing(page, page.locator(field_selector).first)
        _check_show(page)
        assert page.evaluate(SCROLL_JS)
    finally:
        browser.close()


def test_join_page(transactional_db, live_server, club, club_admin):
    from playwright.sync_api import sync_playwright

    link = invites.create_link(club, created_by=club_admin)
    url = live_server.url + reverse("join_new_account", args=[link.token])
    with sync_playwright() as pw:
        for scheme in ("light", "dark"):
            _run(pw, url, "#id_password1", scheme=scheme)


def test_join_confirm_page(transactional_db, live_server, club, club_admin):
    from playwright.sync_api import sync_playwright

    with override_settings(MAIL_ENABLED=True, CACHES=signup.CACHE):
        cache.clear()
        link = invites.create_link(club, created_by=club_admin, auto_approve=True)
        signup.sign_up_only(link)
        path = signup.confirm_path_from_mail()
    with sync_playwright() as pw:
        _run(pw, live_server.url + path, "#id_new_password1")


@pytest.mark.parametrize("forced", [False, True])
def test_change_pages(transactional_db, live_server, club, player, forced):
    from playwright.sync_api import sync_playwright

    if forced:
        User.objects.filter(pk=player.pk).update(must_change_password=True)
    session = session_cookie(player)
    with sync_playwright() as pw:
        _run(
            pw,
            live_server.url + reverse("password_change"),
            "#id_new_password1",
            session=session,
            live=live_server.url,
        )


@pytest.mark.parametrize(
    "purpose,name",
    [
        ("password_reset", "mail_public:reset_password"),
        ("welcome", "mail_public:welcome_set_password"),
    ],
)
def test_mail_pages(transactional_db, live_server, club, player, purpose, name):
    from playwright.sync_api import sync_playwright

    raw = issue(purpose, player, club=club) if purpose == "welcome" else issue(purpose, player)
    url = live_server.url + reverse(name, args=[raw])
    with sync_playwright() as pw:
        _run(pw, url, "#id_password")


def _length_only(page, field, expect_at_12):
    field.fill("Zq7!mkwpxyt")
    assert page.evaluate(STATE_JS)["password_too_short"] == "no"
    field.fill("Zq7!mkwpxytv")
    assert page.evaluate(STATE_JS)["password_too_short"] == "yes"
    assert expect_at_12


def test_site_admin_change_needs_twelve(transactional_db, live_server, site_admin):
    from playwright.sync_api import sync_playwright

    session = session_cookie(site_admin)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=375)
        try:
            page.goto(live_server.url + reverse("password_change"))
            page.wait_for_selector("#id_new_password1")
            assert "At least 12 characters." in page.inner_text(".wm-password-rules")
            _length_only(page, page.locator("#id_new_password1"), True)
            assert page.evaluate(SCROLL_JS)
        finally:
            browser.close()


def test_site_admin_reset_needs_twelve(transactional_db, live_server, site_admin):
    from playwright.sync_api import sync_playwright

    raw = issue("password_reset", site_admin)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 375, "height": 800})
            page.goto(live_server.url + reverse("mail_public:reset_password", args=[raw]))
            page.wait_for_selector("#id_password")
            assert "At least 12 characters." in page.inner_text(".wm-password-rules")
            _length_only(page, page.locator("#id_password"), True)
        finally:
            browser.close()
