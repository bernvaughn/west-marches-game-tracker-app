"""Browser regression test: saving a quest edit keeps its requirements and rewards.

Run with: pytest -n0 -m browser quests/tests/test_quest_edit_save_browser.py
"""

import pytest
from django.test import Client
from playwright.sync_api import expect, sync_playwright

from items.models import Item
from quests.models import Quest, QuestRequirement, QuestReward

pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]


@pytest.mark.story("U2432")
def test_edit_description_keeps_rows(club, club_admin, live_server):
    parchment = Item.objects.create(club=club, name="Parchment", symbol="📜", value_cp=100)
    quest = Quest.objects.create(club=club, name="Maps", description="old")
    req = QuestRequirement.objects.create(quest=quest, item=parchment, quantity=2)
    rew = QuestReward.objects.create(quest=quest, item=parchment, quantity=1, coins=7)

    client = Client()
    client.force_login(club_admin)
    session_id = client.cookies["sessionid"].value
    edit_url = f"{live_server.url}/c/{club.slug}/quests/manage/{quest.pk}/edit/"

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(edit_url)
            page.fill("textarea[name=description]", "A new description")
            page.get_by_role("button", name="Save").first.click()
            page.wait_for_url(lambda url: not url.endswith("/edit/"))
            page.goto(edit_url)
            expect(page.locator("textarea[name=description]")).to_have_value("A new description")
            expect(page.locator("input[name=req-0-quantity]")).to_have_value("2")
            expect(page.locator("input[name=rew-0-coins_cp]")).to_have_value("7")
        finally:
            context.close()
            browser.close()

    assert list(quest.requirements.values_list("pk", "item_id", "quantity")) == [
        (req.pk, parchment.pk, 2)
    ]
    assert list(quest.rewards.values_list("pk", "coins")) == [(rew.pk, 7)]
