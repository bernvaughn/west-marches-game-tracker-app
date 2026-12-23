"""Browser test: the shared pop-up gets its name from the loaded .modal-title (U891)."""

import pytest
from django.core.management import call_command
from django.test import Client

from accounts.models import User
from scripts.screenshot_pages import MODAL_SELECTORS, PAGES, ROLES, demo_objects, extra_fixtures
from tests.axe import assert_no_axe_violations

pytestmark = [pytest.mark.story("U891"), pytest.mark.browser]

BY_NAME = {p.name: p for p in PAGES}
CASES = [
    ("shops-buy-modal", 'a[data-app-modal][hx-get*="/buy/"]'),
    ("quests-create-modal", MODAL_SELECTORS["quests-create-modal"]),
]


def _session_id(email):
    client = Client()
    client.force_login(User.objects.get(email=email))
    return client.cookies["sessionid"].value


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
@pytest.mark.parametrize("name,selector", CASES)
def test_pop_up_has_a_name(name, selector, viewport, scheme, transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    extra_fixtures()
    demo = demo_objects()
    entry = BY_NAME[name]
    session_id = _session_id(ROLES[entry.role])
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport=viewport, color_scheme=scheme)
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + entry.url(demo))
            page.wait_for_load_state("networkidle")
            trigger = page.locator(selector).first
            trigger.focus()
            page.keyboard.press("Enter")
            page.wait_for_selector("#app-modal.show .modal-title")
            label_id = page.get_attribute("#app-modal", "aria-labelledby")
            assert label_id
            named = page.evaluate(
                """id => {
                  const el = document.getElementById(id);
                  const title = document.querySelector("#app-modal .modal-title");
                  return {inside: !!el && !!el.closest("#app-modal"),
                          text: el ? el.textContent.trim() : "",
                          title: title.textContent.trim()};
                }""",
                label_id,
            )
            assert named["inside"]
            assert named["text"] and named["text"] == named["title"]
            assert_no_axe_violations(page, ["aria-dialog-name"])
            if name == "shops-buy-modal":
                assert page.evaluate("() => !!document.activeElement.closest('#app-modal')")
            page.keyboard.press("Escape")
            page.wait_for_function(
                "() => !document.getElementById('app-modal').hasAttribute('aria-labelledby')"
            )
            assert page.get_attribute("#app-modal", "aria-labelledby") is None
            if name == "shops-buy-modal":
                assert page.evaluate("() => !!document.activeElement.closest('a[data-app-modal]')")
        finally:
            browser.close()
