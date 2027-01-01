"""Browser test: ticking a location on the wrap-up shows its parcel offer.

Run with: pytest -m browser play_sessions/tests/test_wrapup_location_offers_browser.py
"""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import expect, sync_playwright

from accounts.models import Membership
from ledger.models import LootParcel
from map.models import HexMap, Location, Tile
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance, SessionTable
from player_characters.models import Character

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U2372"),
    pytest.mark.django_db(transaction=True),
]


@pytest.mark.story("U2384")
@pytest.mark.parametrize("guest", [False, True])
def test_ticking_a_location_shows_and_hides_its_offer(
    club, game_master, player, live_server, guest
):
    session = PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=2)
    )
    member = Membership.objects.get(user=game_master, club=club)
    PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    char = Character.objects.create(club=club, owner=member, name="Aria")
    table = None
    if guest:
        table = SessionTable.objects.create(
            session=session, gm=player, gm_is_guest=True, name="Ford"
        )
    SessionAttendance.objects.create(session=session, character=char, played=True, table=table)
    tile = Tile.objects.create(map=HexMap.objects.create(club=club, name="Map"), q=1, r=1)
    tower = Location.objects.create(tile=tile, name="The Old Watchtower")
    LootParcel.objects.create(
        club=club, name="Goblin hoard", coins=100, kind="shared", location=tower
    )
    LootParcel.objects.create(club=club, name="Pouch", coins=20, kind="each", location=tower)
    url = reverse("play_sessions:wrapup", args=[club.slug, session.pk])
    if guest:
        url += f"?table={table.pk}"
    client = Client()
    client.force_login(player if guest else game_master)
    cookie = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 375, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}{url}")
            watchtower = page.get_by_role("group", name="Locations to credit").get_by_label(
                "The Old Watchtower"
            )
            tile_box = page.get_by_role("group", name="Tiles visited").get_by_label(
                "The Old Watchtower"
            )
            tiles_summary = page.get_by_text("Tiles visited (optional)")
            tiles_summary.click()  # the tile list sits in a closed details
            expect(tile_box).to_have_attribute("name", "visited_tiles")
            tiles_summary.click()
            offer = page.locator(f'[data-offer-location="{tower.pk}"]').filter(
                has_text="Goblin hoard"
            )
            expect(offer).to_be_hidden()
            watchtower.check()
            expect(offer).to_be_visible()
            expect(offer).to_contain_text("The Old Watchtower holds: Goblin hoard")
            watchtower.uncheck()
            expect(offer).to_be_hidden()
            watchtower.check()
            page.get_by_label("Credit as").select_option("explored")
            page.get_by_role("link", name="Use this parcel Pouch").click()
            expect(watchtower).to_be_checked()
            expect(page.get_by_label("Credit as")).to_have_value("explored")
            offer.get_by_role("button", name="Use this parcel").click()
            expect(page.locator("[data-split-block]")).to_contain_text("Goblin hoard")
            expect(watchtower).to_be_checked()
        finally:
            browser.close()
