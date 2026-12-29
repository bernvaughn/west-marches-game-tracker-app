"""U393: the Downtime filter chips are keyboard reachable and the job link has a word."""

from pathlib import Path

import pytest
from django.core.management import call_command
from django.test import Client

DEMO_PLAYER_EMAIL = "alice@example.com"
URL = "/c/demo/downtime/"


def _client():
    from accounts.models import User

    call_command("seed_demo", verbosity=0)
    client = Client()
    client.force_login(User.objects.get(email=DEMO_PLAYER_EMAIL))
    return client


@pytest.mark.story("U393")
@pytest.mark.django_db
def test_group_labels_have_no_stray_margin():
    html = _client().get(URL).content.decode()
    assert "fw-bold text-muted small mb-1" not in html
    assert 'aria-label="Availability"' in html


@pytest.mark.story("U393")
@pytest.mark.django_db
def test_find_in_town_link_shows_the_word():
    html = _client().get(URL).content.decode()
    if "find-in-town" not in html and "Find in town" not in html:
        pytest.skip("no live adventure card in the seed")
    assert 'title="Find in town"' not in html


@pytest.mark.story("U393")
def test_chip_checkbox_stays_in_tab_order():
    css = Path("static/css/areas/downtime.css").read_text()
    assert ".wm-filter-chip input { display: none" not in css
    assert ".wm-downtime-filters .wm-filter-chip input" in css


@pytest.mark.story("U393")
@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_tab_reaches_chips_and_space_toggles(transactional_db, live_server, width):
    from playwright.sync_api import sync_playwright

    client = _client()
    sid = client.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": width, "height": 800})
        ctx.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
        page = ctx.new_page()
        page.goto(live_server.url + URL)
        page.get_by_text("Filter and sort").click()
        page.locator('#downtime-filters input[name="cost"]').first.focus()
        seen = []
        for _ in range(8):
            seen.append(
                page.evaluate(
                    "() => { const e = document.activeElement; return e.name + ':' + e.value; }"
                )
            )
            page.keyboard.press("Tab")
        assert seen[:3] == ["cost:1", "cost:2", "cost:3+"]
        assert "type:adventure" in seen and "availability:now" in seen
        page.locator('#downtime-filters input[name="cost"][value="2"]').focus()
        outline = page.evaluate(
            "() => getComputedStyle(document.activeElement.closest('label')).outlineStyle"
        )
        assert outline != "none"
        page.keyboard.press("Space")
        page.wait_for_url("**cost=2**")
        browser.close()


@pytest.mark.browser
@pytest.mark.story("U2356")
@pytest.mark.parametrize("width", [375, 1280])
def test_filter_fold_opens_with_enter_and_does_not_scroll_sideways(
    transactional_db, live_server, width
):
    from playwright.sync_api import sync_playwright

    client = _client()
    sid = client.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": width, "height": 800})
        ctx.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
        page = ctx.new_page()
        page.goto(live_server.url + URL)
        summary = page.locator("#downtime-filters summary")
        summary.focus()
        assert not page.locator("#downtime-filters details").evaluate("e => e.open")
        page.keyboard.press("Enter")
        assert page.locator("#downtime-filters details").evaluate("e => e.open")
        assert page.locator('#downtime-filters input[name="cost"]').first.is_visible()
        wide = page.evaluate(
            "() => document.documentElement.scrollWidth > document.documentElement.clientWidth"
        )
        assert not wide
        browser.close()
