"""Phone tables: sell junk, stall and points award fit at 390 px (U637)."""

import pytest
from django.test import Client
from django.urls import reverse
from playwright.sync_api import sync_playwright

from accounts.models import Membership, User
from items.models import Item
from ledger.services import Line, record
from player_characters.junk import set_junk
from player_characters.models import Character
from shops.models import Rotation, Shop

pytestmark = pytest.mark.story("U637")


def _seed(club):
    user = User.objects.create_user("alice@example.com", password="demo-password")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, owner=membership, name="Aria")
    item = Item.objects.create(club=club, name="Silvered chandelier", value_cp=25777)
    record(character, "award", [Line(item=item, quantity=5)])
    set_junk(character, item, 5, user)
    shop = Shop.objects.create(
        club=club, name="General Store", keeper_name="Marta", sell_percent=100, buy_percent=50
    )
    Rotation.objects.create(
        club=club, name="Always open", open_date="2000-01-01", close_date="2099-12-31"
    ).shops.add(shop)
    return user, shop


@pytest.mark.django_db
def test_sell_junk_pays_cell_wraps(club):
    user, shop = _seed(club)
    client = Client()
    client.force_login(user)
    html = client.get(reverse("shops:sell_junk", args=[club.slug, shop.pk])).content.decode()
    assert 'class="num wm-num-wrap"' in html


@pytest.mark.django_db
def test_points_award_class_column_optional(club, game_master):
    client = Client()
    client.force_login(game_master)
    Character.objects.create(
        club=club, owner=Membership.objects.get(user=game_master, club=club), name="Zed"
    )
    html = client.get(reverse("downtime:points_award", args=[club.slug])).content.decode()
    assert 'class="wm-col-optional">Class' in html


@pytest.mark.browser
@pytest.mark.django_db
def test_sell_junk_page_fits_390(live_server, club):
    user, shop = _seed(club)
    client = Client()
    client.force_login(user)
    sid = client.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 800})
            context.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
            page = context.new_page()
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/sell-junk/")
            page.wait_for_load_state("networkidle")
            fits = page.evaluate(
                "() => [...document.querySelectorAll('.wm-table-scroll')]"
                ".every(w => w.scrollWidth <= w.clientWidth)"
            )
            assert fits, "Sell junk table scrolls sideways at 390 px"
        finally:
            browser.close()
