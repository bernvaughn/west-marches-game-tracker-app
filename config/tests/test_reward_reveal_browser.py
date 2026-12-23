import re

import pytest
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from tests.browser import new_page, session_cookie

SECTION = "#component-reward-card"


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U973")
@pytest.mark.parametrize("width,height", [(390, 844), (1280, 800)])
def test_reward_cards_reveal_skip_and_replay(django_user_model, live_server, width, height):
    admin = django_user_model.objects.create_superuser(email="reward@example.com")
    session = session_cookie(admin)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=width, height=height)
        page.goto(live_server.url + reverse("site_design") + "#component-reward-card")
        page.wait_for_load_state("networkidle")
        section = page.locator(SECTION)
        cards = section.locator(".wm-reward-card[data-wm-reveal-item]")
        expect(cards).to_have_count(3)
        replay = section.locator("[data-wm-fanfare-controls] button").first
        expect(replay).to_have_text("Replay")
        requests = []
        page.on("request", lambda r: requests.append(r.url))
        replay.click()
        button = replay
        expect(button).to_have_text("Skip")
        expect(section.locator("[data-fanfare]")).to_have_class(re.compile("wm-fanfare--armed"))
        for i in range(3):
            assert cards.nth(i).evaluate("e => e.style.getPropertyValue('--wm-fanfare-i')") == str(
                i
            )
        glow = section.locator('[data-wm-rarity="glow"]')
        plain = section.locator('[data-wm-rarity="plain"]').first
        assert glow.evaluate("e => getComputedStyle(e).boxShadow") != "none"
        assert plain.evaluate("e => getComputedStyle(e).boxShadow") == "none"

        button.click()
        expect(button).to_have_text("Replay")
        for i in range(3):
            expect(cards.nth(i)).to_have_css("opacity", "1")
        live = section.locator("[data-wm-live]")
        expect(live).to_contain_text("3 Rope")
        expect(live).to_contain_text("1 Potion of healing")
        button.click()
        expect(button).to_have_text("Skip")
        button.click()
        assert [u for u in requests if not u.endswith((".css", ".js", ".svg"))] == []

        if width == 390:
            first = cards.nth(0).bounding_box()
            second = cards.nth(1).bounding_box()
            assert abs(first["y"] - second["y"]) < 2
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U973")
def test_reward_cards_reduced_motion(django_user_model, live_server):
    admin = django_user_model.objects.create_superuser(email="reward2@example.com")
    session = session_cookie(admin)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 390, "height": 844}, reduced_motion="reduce"
        )
        context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
        page = context.new_page()
        page.goto(live_server.url + reverse("site_design"))
        page.wait_for_load_state("networkidle")
        section = page.locator(SECTION)
        expect(section.locator("[data-fanfare]")).not_to_have_class(re.compile("wm-fanfare--armed"))
        cards = section.locator(".wm-reward-card[data-wm-reveal-item]")
        for i in range(3):
            expect(cards.nth(i)).to_have_css("opacity", "1")
            expect(cards.nth(i)).to_have_css("animation-name", "none")
        glow = section.locator('[data-wm-rarity="glow"]')
        assert glow.evaluate("e => getComputedStyle(e).borderTopColor") != "rgba(0, 0, 0, 0)"
        browser.close()
