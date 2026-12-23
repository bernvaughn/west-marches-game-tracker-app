import re
from datetime import date
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.urls import reverse

from shops.models import Rotation, Shop


def normalize_html(html):
    """Normalize HTML for comparison by removing CSRF tokens."""
    return re.sub(r'<input[^>]*name="csrfmiddlewaretoken"[^>]*>', "", html)


pytestmark = [pytest.mark.django_db, pytest.mark.story("U49")]

BUILDINGS = Path(__file__).resolve().parent.parent / "static" / "shops" / "buildings"
KEYS = [v for v, _ in Shop.Building.choices]


def street_url(club):
    return reverse("shops:index", args=[club.slug])


def open_shop(club, name, **kw):
    shop = Shop.objects.create(club=club, name=name, **kw)
    rotation, _ = Rotation.objects.get_or_create(
        club=club, name="Always", defaults={"open_date": date(2000, 1, 1)}
    )
    rotation.shops.add(shop)
    return shop


def street(body):
    return body[body.index('<ul class="wm-street"') :]


def test_order_by_position_name_id(login, player, club, club_features_off):
    club_features_off(club, "map", "graveyard")
    open_shop(club, "Zed", street_position=1)
    open_shop(club, "Beta", street_position=2)
    open_shop(club, "Alpha", street_position=2)
    open_shop(club, "Alpha", street_position=2)
    open_shop(club, "First", street_position=0)
    body = login(player).get(street_url(club)).content.decode()
    names = re.findall(r'class="wm-street-name">([^<]+)<', body)
    assert names == ["First", "Zed", "Alpha", "Alpha", "Beta"]


def test_closed_and_cross_club_not_drawn(login, player, club, other_club):
    Shop.objects.create(club=club, name="Shuttered")
    open_shop(other_club, "Elsewhere")
    open_shop(club, "Lantern")
    body = login(player).get(street_url(club)).content.decode()
    assert "Lantern" in body
    assert "Shuttered" not in body and "Elsewhere" not in body


def test_lot_links_shows_name_symbol_building(login, player, club):
    shop = open_shop(club, "Lantern", symbol="🏮", building="smithy", color="ember")
    body = login(player).get(street_url(club)).content.decode()
    assert reverse("shops:detail", args=[club.slug, shop.id]) in body
    assert "🏮" in body and "Lantern" in body
    assert "wm-building--smithy" in body
    assert "wm-shop-card--ember" in body


def test_same_html_every_load(login, player, club):
    open_shop(club, "A", street_position=3)
    open_shop(club, "B")
    client = login(player)
    first = client.get(street_url(club)).content.decode()
    second = client.get(street_url(club)).content.decode()
    assert normalize_html(street(first)) == normalize_html(street(second))


def test_every_building_has_an_svg_and_no_strays():
    assert len(KEYS) == 18
    assert Shop._meta.get_field("building").default == "general_store"
    assert {p.name for p in BUILDINGS.iterdir()} == {f"{k}.svg" for k in KEYS} | {
        "player_stall.svg"
    }
    css = (
        Path(__file__).resolve().parent.parent.parent / "static" / "css" / "areas" / "shops.css"
    ).read_text()
    for key in KEYS:
        assert finders.find(f"shops/buildings/{key}.svg"), key
        text = (BUILDINGS / f"{key}.svg").read_text()
        assert 'viewBox="0 0 160 160"' in text and 'fill="currentColor"' in text
        assert not re.search(r"stroke|style=|class=|#[0-9a-fA-F]{3,6}", text), key
        assert f".wm-building--{key}" in css, key


def test_street_position_default():
    assert Shop._meta.get_field("street_position").default == 0


def test_picker_and_save(login, club_admin, club, shop):
    client = login(club_admin)
    url = reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk})
    body = client.get(url).content.decode()
    for key in KEYS:
        assert f"wm-building--{key}" in body, key
    assert 'name="street_position"' in body
    data = {"name": "Lantern", "color": "parchment", "silhouette": "hooded_trader",
            "building": "tower", "street_position": "7", "symbol": "",
            "sell_percent": "100", "buy_percent": "50"}  # fmt: skip
    assert client.post(url, data).status_code == 302
    shop.refresh_from_db()
    assert (shop.building, shop.street_position) == ("tower", 7)


def test_empty_building_and_position_save_defaults(login, club_admin, club, shop):
    shop.building, shop.street_position = "tower", 5
    shop.save()
    url = reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk})
    data = {"name": "Lantern", "color": "parchment", "silhouette": "hooded_trader",
            "building": "", "street_position": "", "symbol": "",
            "sell_percent": "100", "buy_percent": "50"}  # fmt: skip
    assert login(club_admin).post(url, data).status_code == 302
    shop.refresh_from_db()
    assert (shop.building, shop.street_position) == ("general_store", 0)


def test_shops_page_links_shops_css_and_not_agent_css(login, player, club):
    body = login(player).get(street_url(club)).content.decode()
    assert "areas/shops.css" in body or "bundles/area-shops.css" in body
    assert "areas/agent.css" not in body
    assert "bundles/area-agent.css" not in body


def test_seed_demo_twice():
    call_command("seed_demo")
    call_command("seed_demo")
    shops = Shop.objects.all()
    assert shops.count() == 3  # General Store + The Rusty Lantern + Wandering Caravan
    assert len({s.building for s in shops}) == 3
    assert len({s.street_position for s in shops}) == 3
    positions = {s.street_position for s in shops}
    assert positions == {0, 1, 2}
    general_store = Shop.objects.get(name="General Store")
    assert general_store.street_position == 0
    assert general_store.building == "general_store"


def test_seed_demo_backfills_old_shops():
    call_command("seed_demo")
    Shop.objects.update(building="general_store", street_position=0)
    call_command("seed_demo")
    assert Shop.objects.get(name="The Rusty Lantern").building == "inn"
