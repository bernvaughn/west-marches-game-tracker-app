"""Browser test: split a shared parcel on a phone, by tapping and with steppers.

Run with: pytest -m browser play_sessions/tests/test_wrapup_split_browser.py
"""

from contextlib import contextmanager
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


def make_table(club, players, contents, *, coins=1003):
    session = PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    chars = []
    for user, names in players:
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        for name in names:
            char = Character.objects.create(club=club, owner=m, name=name)
            SessionAttendance.objects.create(session=session, character=char, played=True)
            chars.append(char)
    parcel = LootParcel.objects.create(club=club, name="Hoard", coins=coins, kind="shared")
    for name, qty in contents:
        item = Item.objects.create(club=club, name=name, value_cp=100)
        LootParcelLine.objects.create(parcel=parcel, item=item, quantity=qty)
    return session, chars


@contextmanager
def split_page(club, session, game_master, live_server):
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
            expect(page.locator("[data-wrapup-fold][open]")).to_have_count(0)
            yield page
        finally:
            browser.close()


@pytest.mark.story("U2383")
@pytest.mark.story("U239504")
def test_split_by_tapping_on_a_phone(club, game_master, player, other_player, live_server):
    session, chars = make_table(
        club,
        [(player, ("Aria", "Bo")), (other_player, ("Cy", "Di"))],
        [("Sword", 1), ("Dagger", 1), ("Torch", 10)],
        coins=3100,
    )
    with split_page(club, session, game_master, live_server) as page:
        aria = page.locator('[data-wrapup-name="Aria"]')
        aria.locator("summary").click()
        aria.locator('[data-split-input][data-key="coins"][name$="_gp"]').fill("0")
        page.get_by_role("button", name="Split evenly").click()
        page.wait_for_load_state("networkidle")
        coin_line = page.locator('[data-split-piece="coins"]')
        expect(coin_line).to_have_text("31 gp: nothing left")
        line = page.locator("[data-split-unassigned]")
        expect(line).to_have_text("Unassigned: 1 Sword, 1 Dagger, 2 Torch")
        page.get_by_role("button", name="1 Sword (Unassigned)").click()
        page.locator("[data-split-target]", has_text="Aria").click()
        expect(line).to_have_text("Unassigned: 1 Dagger, 2 Torch")
        page.get_by_role("button", name="1 Dagger (Unassigned)").click()
        page.locator("[data-split-target]", has_text="Bo").click()
        page.locator("[data-wrapup-fold] summary", has_text="Cy").click()
        expect(page.locator("[data-wrapup-fold][open]")).to_have_count(1)
        page.get_by_role("button", name="Fewer Torch for Cy").first.click()
        expect(line).to_have_text("Unassigned: 3 Torch")
        page.locator("[data-wrapup-fold] summary", has_text="Di").click()
        page.get_by_role("button", name="More Torch for Di").first.click()
        expect(line).to_have_text("Unassigned: 2 Torch")
        chips = page.locator("[data-split-chips]")
        expect(chips).to_contain_text("7 gp 7 sp 5 cp (Aria)")
        expect(aria.locator("[data-wrapup-extras]")).to_contain_text("+7 gp 7 sp 5 cp")
        aria.locator("summary").click()
        boxes = aria.locator('[data-split-input][data-key="coins"]')
        assert boxes.evaluate_all("els => els.map(el => el.value)") == ["0", "7", "7", "5"]
        boxes.last.fill("0")
        expect(line).to_have_text("Unassigned: 2 Torch, 5 cp")
        page.get_by_role("button", name="More Coins for Aria").click()
        expect(line).to_have_text("Unassigned: 2 Torch")
        page.get_by_role("button", name="Fewer Coins for Aria").click()
        expect(line).to_have_text("Unassigned: 2 Torch, 1 gp")
        page.locator("[data-wrapup-fold] summary", has_text="Bo").click()
        page.get_by_role("button", name="More Coins for Bo").click()
        expect(line).to_have_text("Unassigned: 2 Torch")
        expect(coin_line).to_have_text("31 gp: nothing left")
        expect(chips).to_contain_text("8 gp 7 sp 5 cp (Bo)")
        page.get_by_role("button", name="6 gp 7 sp 5 cp (Aria)").click()
        page.locator('[data-split-target="u"]').click()
        expect(line).to_have_text("Unassigned: 2 Torch, 6 gp 7 sp 5 cp")
        page.get_by_role("button", name="6 gp 7 sp 5 cp (Unassigned)").click()
        page.locator("[data-split-target]", has_text="Bo").click()
        expect(chips).to_contain_text("15 gp 5 sp (Bo)")
        page.get_by_role("button", name="Fewer Coins for Bo").click()
        expect(coin_line).to_have_text("31 gp: 1 gp not assigned")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

        page.get_by_role("button", name="Save wrap-up").click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("2 Torch and 1 gp are not assigned. Save without them?")
        dialog.get_by_role("button", name="Save").click()
        expect(page.get_by_role("heading", name="Wrapped up")).to_be_visible()

    assert SessionWrapup.objects.count() == 1
    coins = sum(line.coins or 0 for line in LedgerLine.objects.filter(item__isnull=True))
    assert coins == 3000
    got = LedgerLine.objects.filter(entry__character=chars[0], item__name="Sword")
    assert got.get().quantity == 1


@pytest.mark.story("U2382")
def test_split_from_panel_with_folds_closed(club, game_master, player, other_player, live_server):
    session, (aria, bo) = make_table(
        club, [(player, ("Aria",)), (other_player, ("Bo",))], [("Sword", 1), ("Torch", 4)]
    )
    with split_page(club, session, game_master, live_server) as page:
        folds = page.locator("[data-wrapup-fold]")
        expect(folds).to_have_count(2)
        height = page.evaluate("document.documentElement.scrollHeight")
        assert height < 3000
        summary = folds.first.locator("summary")
        summary.click()
        expect(page.locator("[data-wrapup-fold][open]")).to_have_count(1)
        summary.click()
        page.get_by_role("button", name="Split evenly").click()
        page.get_by_role("button", name="1 Sword (Unassigned)").click()
        page.locator("[data-split-target]", has_text="Aria").click()
        expect(page.locator("[data-split-unassigned]")).to_have_text("Unassigned: 1 cp")
        expect(page.locator("[data-wrapup-fold][open]")).to_have_count(0)
        page.get_by_role("button", name="Save wrap-up").click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("1 cp")
        dialog.get_by_role("button", name="Save").click()
        expect(page.get_by_role("heading", name="Wrapped up")).to_be_visible()

    for char in (aria, bo):
        lines = LedgerLine.objects.filter(entry__character=char)
        assert lines.get(item__isnull=True).coins == 501
        assert lines.get(item__name="Torch").quantity == 2
    assert LedgerLine.objects.get(item__name="Sword").entry.character == aria
