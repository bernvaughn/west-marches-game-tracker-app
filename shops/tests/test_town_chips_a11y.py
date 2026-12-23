"""The Town kind chips say which one is selected with aria-current (U884)."""

import html
import re

import pytest
from django.urls import reverse

from tests.axe import assert_no_axe_violations
from tests.browser import session_cookie

pytestmark = pytest.mark.story("U884")

CHIP = re.compile(r'<a class="wm-kind-chip[^>]*>')


@pytest.mark.django_db
def test_selected_chip_has_aria_current(login, player, club, character):
    town = reverse("shops:index", args=[club.slug])
    client = login(player)
    plain = CHIP.findall(client.get(town).content.decode())
    assert len(plain) > 1
    assert all("aria-current" not in chip and "aria-checked" not in chip for chip in plain)
    # Each chip is a plain link: follow the Quest chip with no JavaScript.
    quest = next(chip for chip in plain if "kind=quest" in chip)
    href = html.unescape(re.search(r'href="([^"]+)"', quest).group(1))
    chips = CHIP.findall(client.get(href).content.decode())
    assert len(chips) == len(plain)
    current = [chip for chip in chips if 'aria-current="true"' in chip]
    assert len(current) == 1
    assert "wm-kind-chip--selected" in current[0]
    assert "kind=quest" not in current[0]
    assert [chip for chip in chips if "wm-kind-chip--selected" in chip] == current
    assert sum("aria-current" in chip for chip in chips) == 1
    assert all("aria-checked" not in chip for chip in chips)


@pytest.mark.browser
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1280])
def test_chips_pass_axe(width, scheme, transactional_db, live_server, player, club, character):
    from playwright.sync_api import sync_playwright

    town = reverse("shops:index", args=[club.slug])
    session = session_cookie(player)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(
                viewport={"width": width, "height": 844},
                color_scheme=scheme,
            )
            context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
            page = context.new_page()
            page.goto(f"{live_server.url}{town}?kind=quest")
            page.wait_for_load_state("networkidle")
            if width < 768:
                page.click(".wm-town-filter-toggle")
                page.wait_for_selector("#wm-town-filters.show")
            assert page.locator("a.wm-kind-chip").first.is_visible()
            assert page.locator('a.wm-kind-chip[aria-current="true"]').count() == 1
            assert_no_axe_violations(page, ["aria-allowed-attr"])
        finally:
            browser.close()
