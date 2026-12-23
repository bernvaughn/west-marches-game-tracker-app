"""A failed form moves focus to the first field with an error (U892)."""

import pytest
from django.urls import reverse

from accounts import invites
from accounts.models import User
from tests.axe import assert_no_axe_violations
from tests.browser import new_page, session_cookie

pytestmark = [pytest.mark.browser, pytest.mark.story("U892")]

STATE_JS = """() => {
  const bad = [...document.querySelectorAll('[aria-invalid="true"]')];
  return {
    active: document.activeElement.id,
    bad: bad.map(el => ({
      id: el.id,
      refs: (el.getAttribute('aria-describedby') || '').split(/\\s+/).filter(Boolean)
        .map(r => !!document.getElementById(r)),
    })),
  };
}"""


def _wait_for(page, expr, timeout=5000):
    page.wait_for_function(expr, timeout=timeout)


def _assert_state(page, first):
    _wait_for(page, f"document.activeElement.id === '{first}'")
    state = page.evaluate(STATE_JS)
    assert state["active"] == first
    assert len(state["bad"]) >= 2
    for item in state["bad"]:
        assert item["refs"] and all(item["refs"]), item


def test_join_form_focuses_first_error(transactional_db, live_server, club, club_admin, player):
    from playwright.sync_api import sync_playwright

    link = invites.create_link(club, created_by=club_admin)
    url = live_server.url + reverse("join_new_account", args=[link.token])
    with sync_playwright() as pw:
        for width in (390, 1280):
            for scheme in ("light", "dark"):
                browser = pw.chromium.launch()
                context = browser.new_context(
                    viewport={"width": width, "height": 800}, color_scheme=scheme
                )
                page = context.new_page()
                page.goto(url)
                assert page.get_attribute("#id_display_name", "autocomplete") == "nickname"
                page.fill("#id_email", player.email)
                page.fill("#id_display_name", "Ann")
                page.fill("#id_password1", "one-Strong-pass-1")
                page.fill("#id_password2", "other-Strong-pass-2")
                page.click("button[type=submit]")
                _assert_state(page, "id_email")
                assert_no_axe_violations(page, ["aria-valid-attr-value"])
                browser.close()


def test_form_layout_form_focuses_first_error(transactional_db, live_server, player):
    from playwright.sync_api import sync_playwright

    session = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session)
        page.goto(live_server.url + reverse("password_change"))
        page.fill("#id_old_password", "definitely-wrong")
        page.fill("#id_new_password1", "one-Strong-pass-1")
        page.fill("#id_new_password2", "other-Strong-pass-2")
        page.click("main button[type=submit]")
        _assert_state(page, "id_old_password")
        browser.close()
    assert User.objects.filter(pk=player.pk).exists()
