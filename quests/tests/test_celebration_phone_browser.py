"""Browser check: the turn-in-all celebration fits a phone (story U1018).

Three ready quests, turned in together. The heading is at most two lines,
the first reward card is in view, and no toast covers it. Runs at 390px and
320px in light and dark.

Run with: pytest -n0 -m browser quests/tests/test_celebration_phone_browser.py
"""

import pytest
from django.test import Client
from django.utils import timezone
from playwright.sync_api import sync_playwright

from quests.models import Quest, QuestRequirement, QuestReward

pytestmark = [
    pytest.mark.browser,
    pytest.mark.django_db(transaction=True),
    pytest.mark.story("U1018"),
]


@pytest.fixture
def three_quests(club, item, reward_item, give, character):
    give(character, item, 3)
    for name in ("Bug hunt quest", "Maps for the Cartographer", "Modal quest"):
        q = Quest.objects.create(
            club=club, name=name, start_date=timezone.localdate() - timezone.timedelta(days=1)
        )
        QuestRequirement.objects.create(quest=q, item=item, quantity=1)
        QuestReward.objects.create(quest=q, item=reward_item, quantity=1)
        QuestReward.objects.create(quest=q, coins=500)


@pytest.mark.parametrize("size", [(390, 844), (320, 640)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_celebration_fits_phone(player, club, live_server, three_quests, size, theme):
    client = Client()
    client.force_login(player)
    session_id = client.cookies["sessionid"].value
    slug = club.slug
    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    try:
        context = browser.new_context(viewport={"width": size[0], "height": size[1]})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        page.goto(f"{live_server.url}/c/{slug}/quests/")
        page.evaluate(f"document.documentElement.setAttribute('data-bs-theme', '{theme}')")
        page.get_by_role("button", name="Turn in all").first.click()
        page.wait_for_selector("#quest-celebration-title")
        page.wait_for_selector(".wm-reward-card")
        title = page.locator("#quest-celebration-title")
        assert title.inner_text() == "3 quests complete"
        lines = page.evaluate(
            "() => { const h = document.getElementById('quest-celebration-title');"
            " const lh = parseFloat(getComputedStyle(h).lineHeight);"
            " return h.getBoundingClientRect().height / lh; }"
        )
        assert lines <= 2.05
        page.wait_for_timeout(2500)
        card = page.locator(".wm-reward-card").first.bounding_box()
        assert card["y"] + card["height"] <= size[1]
        for toast in page.locator(".wm-toast").all():
            box = toast.bounding_box()
            if not box:
                continue
            overlap = (
                card["x"] < box["x"] + box["width"]
                and box["x"] < card["x"] + card["width"]
                and card["y"] < box["y"] + box["height"]
                and box["y"] < card["y"] + card["height"]
            )
            assert not overlap, (card, box)
    finally:
        browser.close()
        pw.stop()
