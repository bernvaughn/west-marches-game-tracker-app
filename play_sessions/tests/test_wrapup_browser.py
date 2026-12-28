"""Browser test: the wrap-up screen works by keyboard at phone and desktop width.

Run with: pytest -m browser play_sessions/tests/test_wrapup_browser.py
"""

from datetime import UTC, datetime

import pytest
from django.test import Client
from playwright.sync_api import expect, sync_playwright

from accounts.models import Membership, User
from items.models import Item
from ledger.models import LootParcel
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance
from player_characters.models import Character

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U576"),
    pytest.mark.django_db(transaction=True),
]


@pytest.mark.parametrize("width", [390, 1280])
def test_wrapup_by_keyboard(club, game_master, player, other_player, live_server, width):
    session = PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    for user, name in ((player, "Aria"), (other_player, "Bram")):
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        char = Character.objects.create(club=club, owner=m, name=name)
        SessionAttendance.objects.create(session=session, character=char, played=True)
    LootParcel.objects.create(club=club, name="Cave", coins=500)

    client = Client()
    client.force_login(game_master)
    cookie = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/sessions/{session.pk}/wrap-up/")
            page.select_option("#parcel-picker", label="Cave")
            page.focus("#parcel-picker")
            page.get_by_role("button", name="Fill from parcel").focus()
            page.keyboard.press("Enter")
            page.wait_for_load_state("networkidle")
            gp = page.locator("input[name$='-coins_gp']")
            assert gp.count() == 2
            for i in range(2):
                expect(gp.nth(i)).to_have_value("5")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            for box in page.locator("input[type=checkbox][name$='-played']").all():
                box.check()
            save = page.get_by_role("button", name="Save wrap-up")
            save.focus()
            page.keyboard.press("Enter")
            expect(page.get_by_role("heading", name="Wrapped up")).to_be_visible()
        finally:
            browser.close()


@pytest.mark.story("U648")
@pytest.mark.parametrize("width", [390, 1280])
def test_wrapup_summary_updates(club, game_master, player, other_player, live_server, width):
    session = PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    for user, name in ((player, "Aria"), (other_player, "Bram")):
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        char = Character.objects.create(club=club, owner=m, name=name)
        SessionAttendance.objects.create(session=session, character=char, played=True)

    client = Client()
    client.force_login(game_master)
    cookie = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/sessions/{session.pk}/wrap-up/")
            expect(page.locator("#wrapup-give")).to_have_text(
                "This will give no XP, points, loot or map credit."
            )
            page.fill("input[name=xp_all]", "300")
            expect(page.locator("#wrapup-give")).to_have_text(
                "This will give 300 XP each to 2 characters."
            )
            expect(page.locator("[data-who-played]")).to_contain_text("Who played (2)")
        finally:
            browser.close()


@pytest.mark.story("U1454")
@pytest.mark.parametrize("width", [390, 1280])
def test_wrapup_shortcuts(club, game_master, player, other_player, live_server, width):
    session = PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    for user, name in ((player, "Aria"), (other_player, "Bram")):
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        char = Character.objects.create(club=club, owner=m, name=name)
        SessionAttendance.objects.create(session=session, character=char, played=True)

    client = Client()
    client.force_login(game_master)
    cookie = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/sessions/{session.pk}/wrap-up/")
            expect(page.locator("input[name$='-0-quantity']").first).to_have_value("1")
            page.fill("input[name=coins_all_gp]", "2")
            expect(page.locator("#wrapup-give")).to_contain_text("coins or items to 2 characters")
            odd = page.locator("[data-wrapup-odd]")
            expect(odd).to_be_hidden()
            page.locator("[data-wrapup-fold] > summary").first.click()
            page.locator("input[name$='-xp']").first.fill("900")
            expect(odd).to_be_visible()
            expect(odd).to_contain_text("raises")
        finally:
            browser.close()


@pytest.mark.story("U2336")
def test_wrapup_folds_on_a_phone(club, game_master, live_server):
    session = PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    for i in range(6):
        user = User.objects.create_user(f"p{i}@example.com", password="pw", display_name=f"P{i}")
        m = Membership.objects.create(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        char = Character.objects.create(club=club, owner=m, name=f"Hero {i}")
        SessionAttendance.objects.create(session=session, character=char, played=True)
    rope = Item.objects.create(club=club, name="Rope")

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
            assert page.evaluate("document.documentElement.scrollHeight") < 3000
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            folds = page.locator("[data-wrapup-fold]")
            assert folds.count() == 6
            assert page.locator("[data-wrapup-fold][open]").count() == 0
            count = page.locator("[data-who-count]")
            expect(count).to_have_text("6")
            first = page.locator("input[type=checkbox][name$='-played']").first
            first.uncheck()
            expect(count).to_have_text("5")
            first.check()
            expect(count).to_have_text("6")
            assert page.locator("[data-wrapup-fold][open]").count() == 0
            folds.first.locator("summary").click()
            row = page.locator("[data-wrapup-row]").first
            row.get_by_role("button", name="Add another item").click()
            hidden = row.locator("input[type=hidden][name$='-item']")
            assert hidden.count() == 2
            assert row.locator("input[type=search]").nth(1).is_visible()
            hidden.nth(1).evaluate(
                "(el, v) => { el.value = v;"
                " el.dispatchEvent(new Event('change', {bubbles: true})); }",
                str(rope.pk),
            )
            expect(row.locator("[data-wrapup-extras]")).to_have_text("1 item")
        finally:
            browser.close()
