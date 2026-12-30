"""Browser test: split a shared parcel on a phone, by tapping and with steppers.

Run with: pytest -m browser play_sessions/tests/test_wrapup_split_browser.py
"""

from datetime import UTC, datetime

import pytest
from django.test import Client
from playwright.sync_api import expect, sync_playwright

from accounts.models import Membership
from items.models import Item
from ledger.models import LedgerLine, LootParcel, LootParcelLine
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance, SessionWrapup
from player_characters.models import Character

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U2368"),
    pytest.mark.django_db(transaction=True),
]


@pytest.mark.story("U2383")
def test_split_by_tapping_on_a_phone(club, game_master, player, other_player, live_server):
    session = PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    chars = []
    for user, names in ((player, ("Aria", "Bo")), (other_player, ("Cy", "Di"))):
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        for name in names:
            char = Character.objects.create(club=club, owner=m, name=name)
            SessionAttendance.objects.create(session=session, character=char, played=True)
            chars.append(char)
    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    dagger = Item.objects.create(club=club, name="Dagger", value_cp=100)
    torch = Item.objects.create(club=club, name="Torch", value_cp=1)
    parcel = LootParcel.objects.create(club=club, name="Hoard", coins=3100, kind="shared")
    for item, qty in ((sword, 1), (dagger, 1), (torch, 10)):
        LootParcelLine.objects.create(parcel=parcel, item=item, quantity=qty)

    client = Client()
    client.force_login(game_master)
    cookie = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 375, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/sessions/{session.pk}/wrap-up/")
            page.select_option("#split-add", label="Hoard")
            page.get_by_role("button", name="Add", exact=True).click()
            page.wait_for_load_state("networkidle")
            page.locator('[data-split-input][data-key="coins"][name$="_gp"]').first.fill("0")
            page.get_by_role("button", name="Split evenly").click()
            page.wait_for_load_state("networkidle")
            line = page.locator("[data-split-unassigned]")
            expect(line).to_have_text("Unassigned: 1 Sword, 1 Dagger, 2 Torch")
            page.get_by_role("button", name="1 Sword (Unassigned)").click()
            page.locator("[data-split-target]", has_text="Aria").click()
            expect(line).to_have_text("Unassigned: 1 Dagger, 2 Torch")
            page.get_by_role("button", name="1 Dagger (Unassigned)").click()
            page.locator("[data-split-target]", has_text="Bo").click()
            page.get_by_role("button", name="Fewer Torch for Cy").first.click()
            expect(line).to_have_text("Unassigned: 3 Torch")
            page.get_by_role("button", name="More Torch for Di").first.click()
            expect(line).to_have_text("Unassigned: 2 Torch")
            chips = page.locator("[data-split-chips]")
            expect(chips).to_contain_text("7 gp 7 sp 5 cp (Aria)")
            aria = page.locator('[data-wrapup-name="Aria"]')
            expect(aria.locator("[data-wrapup-extras]")).to_contain_text("+7 gp 7 sp 5 cp")
            boxes = aria.locator('[data-split-input][data-key="coins"]')
            assert boxes.evaluate_all("els => els.map(el => el.value)") == ["0", "7", "7", "5"]
            boxes.last.fill("0")
            expect(line).to_have_text("Unassigned: 2 Torch, 5 cp")
            page.get_by_role("button", name="More Coins for Aria").click()
            expect(line).to_have_text("Unassigned: 2 Torch")
            page.get_by_role("button", name="Fewer Coins for Aria").click()
            expect(line).to_have_text("Unassigned: 2 Torch, 1 gp")
            page.get_by_role("button", name="More Coins for Bo").click()
            expect(line).to_have_text("Unassigned: 2 Torch")
            expect(chips).to_contain_text("8 gp 7 sp 5 cp (Bo)")
            page.get_by_role("button", name="6 gp 7 sp 5 cp (Aria)").click()
            page.locator('[data-split-target="u"]').click()
            expect(line).to_have_text("Unassigned: 2 Torch, 6 gp 7 sp 5 cp")
            page.get_by_role("button", name="6 gp 7 sp 5 cp (Unassigned)").click()
            page.locator("[data-split-target]", has_text="Bo").click()
            expect(chips).to_contain_text("15 gp 5 sp (Bo)")
            page.get_by_role("button", name="Fewer Coins for Bo").click()
            expect(page.locator('[data-split-piece="coins"]')).to_have_text(
                "31 gp: 1 gp not assigned"
            )
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

            page.get_by_role("button", name="Save wrap-up").click()
            dialog = page.get_by_role("dialog")
            expect(dialog).to_contain_text("2 Torch and 1 gp are not assigned. Save without them?")
            dialog.get_by_role("button", name="Save").click()
            expect(page.get_by_role("heading", name="Wrapped up")).to_be_visible()
        finally:
            browser.close()

    assert SessionWrapup.objects.count() == 1
    coins = sum(line.coins or 0 for line in LedgerLine.objects.filter(item__isnull=True))
    assert coins == 3000
    got = LedgerLine.objects.filter(entry__character=chars[0], item=sword)
    assert got.get().quantity == 1
