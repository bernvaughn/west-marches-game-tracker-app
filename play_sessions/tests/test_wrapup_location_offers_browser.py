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
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance
from player_characters.models import Character

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U2372"),
    pytest.mark.django_db(transaction=True),
]


def test_ticking_a_location_shows_and_hides_its_offer(club, game_master, live_server):
    session = PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=2)
    )
    member = Membership.objects.get(user=game_master, club=club)
    PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    char = Character.objects.create(club=club, owner=member, name="Aria")
    SessionAttendance.objects.create(session=session, character=char, played=True)
    tile = Tile.objects.create(map=HexMap.objects.create(club=club, name="Map"), q=1, r=1)
    tower = Location.objects.create(tile=tile, name="The Old Watchtower")
    LootParcel.objects.create(
        club=club, name="Goblin hoard", coins=100, kind="shared", location=tower
    )
    url = reverse("play_sessions:wrapup", args=[club.slug, session.pk])
    client = Client()
    client.force_login(game_master)
    cookie = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}{url}")
            offer = page.locator(f'[data-offer-location="{tower.pk}"]')
            expect(offer).to_be_hidden()
            page.get_by_label("The Old Watchtower").check()
            expect(offer).to_be_visible()
            expect(offer).to_contain_text("The Old Watchtower holds: Goblin hoard")
            page.get_by_label("The Old Watchtower").uncheck()
            expect(offer).to_be_hidden()
        finally:
            browser.close()
