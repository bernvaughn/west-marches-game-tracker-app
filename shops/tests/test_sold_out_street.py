import re
from datetime import date, timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, SiteSettings
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character, JunkMark
from shops.models import FavoriteShop, Rotation, Shop, ShopStock

pytestmark = [pytest.mark.django_db, pytest.mark.story("U187")]


def street_url(club):
    return reverse("shops:index", args=[club.slug])


def make_shop(club, name, items_data, open_date=None, close_date=None):
    """Create an open shop with the given stock.

    items_data: list of (item_name, quantity, retired) tuples.
    """
    shop = Shop.objects.create(club=club, name=name)
    rotation = Rotation.objects.create(
        club=club,
        name=name,
        open_date=open_date or date(2000, 1, 1),
        close_date=close_date,
    )
    rotation.shops.add(shop)
    for item_name, quantity, retired in items_data:
        item = Item.objects.create(club=club, name=item_name, value_cp=100, retired=retired)
        ShopStock.objects.create(shop=shop, item=item, quantity=quantity)
    return shop


def open_stall(club, owner_user, name, item, quantity=1):
    owner = Membership.objects.get(user=owner_user, club=club)
    c = Character.objects.create(club=club, owner=owner, name=name, shop_open=True)
    record(c, "award", [Line(item=item, quantity=quantity)])
    JunkMark.objects.create(character=c, item=item, quantity=quantity)
    return c


def body_of(login, user, club):
    return login(user).get(street_url(club)).content.decode()


# --- Ribbon shows when all live limited rows are 0 ---


def test_ribbon_shows_one_zero_row(login, player, club):
    make_shop(club, "EmptyShelf", [("Torch", 0, False)])
    body = body_of(login, player, club)
    assert "wm-sold-out-ribbon" in body
    assert "Sold out" in body
    assert "EmptyShelf" in body


def test_ribbon_shows_several_zero_rows(login, player, club):
    make_shop(club, "BareCupboard", [("Torch", 0, False), ("Rope", 0, False)])
    body = body_of(login, player, club)
    assert body.count("wm-sold-out-ribbon") == 1
    assert "Sold out" in body


# --- Ribbon hidden ---


def test_ribbon_hidden_when_partly_sold(login, player, club):
    make_shop(club, "MostlyFull", [("Torch", 0, False), ("Rope", 3, False)])
    body = body_of(login, player, club)
    assert "wm-sold-out-ribbon" not in body


def test_ribbon_hidden_when_any_unlimited_row(login, player, club):
    make_shop(club, "NeverEmpty", [("Torch", 0, False), ("Rope", None, False)])
    body = body_of(login, player, club)
    assert "wm-sold-out-ribbon" not in body


def test_ribbon_hidden_when_no_rows(login, player, club):
    make_shop(club, "NoStock", [])
    body = body_of(login, player, club)
    assert "wm-sold-out-ribbon" not in body


def test_ribbon_hidden_when_retired_only(login, player, club):
    make_shop(club, "OnlyRetired", [("Torch", 0, True), ("Rope", 0, True)])
    body = body_of(login, player, club)
    assert "wm-sold-out-ribbon" not in body


# --- Retired rows ignored ---


def test_ribbon_shows_retired_zero_plus_live_zero(login, player, club):
    make_shop(club, "MixedRetired", [("Torch", 0, True), ("Rope", 0, False)])
    body = body_of(login, player, club)
    assert "wm-sold-out-ribbon" in body


def test_ribbon_hidden_retired_zero_plus_live_positive(login, player, club):
    make_shop(club, "MixedRetiredPos", [("Torch", 0, True), ("Rope", 5, False)])
    body = body_of(login, player, club)
    assert "wm-sold-out-ribbon" not in body


# --- Closing soon combination ---


def test_sold_out_and_closing_show_both(login, player, club):
    today = timezone.localdate()
    make_shop(club, "GoingGone", [("Torch", 0, False)], close_date=today + timedelta(days=2))
    body = body_of(login, player, club)
    assert "wm-closing-ribbon" in body
    assert "wm-sold-out-ribbon" in body
    assert "Closing soon" in body and "Sold out" in body
    assert "wm-sold-out-ribbon--stacked" in body
    # Leave note shows days left (leave date counts as an open day: 3 days).
    assert "3 days left" in body
    assert "GoingGone" in body


def test_ribbon_shows_with_closing_soon(login, player, club):
    today = timezone.localdate()
    make_shop(club, "GoingGone", [("Torch", 0, False)], close_date=today + timedelta(days=2))
    body = body_of(login, player, club)
    assert "wm-closing-ribbon" in body
    assert "wm-sold-out-ribbon" in body
    assert "Closing soon" in body and "Sold out" in body
    assert "wm-sold-out-ribbon--stacked" in body


def test_ribbon_no_stacked_without_closing_soon(login, player, club):
    make_shop(club, "JustSoldOut", [("Torch", 0, False)])
    body = body_of(login, player, club)
    assert "wm-sold-out-ribbon" in body
    assert "wm-sold-out-ribbon--stacked" not in body


# --- Stalls never show it ---


def test_no_ribbon_on_player_stall(login, player, club, item):
    make_shop(club, "SoldOutShop", [("Torch", 0, False)])
    open_stall(club, player, "StallOwner", item)
    body = body_of(login, player, club)
    # Exactly one ribbon, on the shop, not the stall
    assert body.count("wm-sold-out-ribbon") == 1
    assert "SoldOutShop" in body
    assert "StallOwner's stall" in body


# --- Street position unchanged ---


def test_sold_out_shop_keeps_street_position(login, player, club, club_features_off):
    club_features_off(club, "map", "graveyard")
    make_shop(club, "Alpha", [("Torch", 0, False)], open_date=date(2000, 1, 1), close_date=None)
    make_shop(club, "Beta", [("Torch", 5, False)], open_date=date(2000, 1, 1), close_date=None)
    make_shop(club, "Gamma", [("Torch", 0, False)], open_date=date(2000, 1, 1), close_date=None)
    body = body_of(login, player, club)
    names = re.findall(r'class="wm-street-name">([^<]+)<', body)
    assert names == ["Alpha", "Beta", "Gamma"]


# --- Constant query count ---


def test_constant_query_count(login, player, club):
    SiteSettings.objects.create(pk=1, donate_url="")
    make_shop(club, "SoldOne", [("Torch", 0, False)])
    client = login(player)

    def query_count():
        with CaptureQueriesContext(connection) as ctx:
            client.get(street_url(club))
        return len(ctx.captured_queries)

    # Warmup render: triggers one-off context-processor queries (e.g. SiteSettings).
    client.get(street_url(club))
    one_count = query_count()
    # Add five more sold-out shops plus one stocked shop: now 7 shops total.
    for i in range(5):
        make_shop(club, f"SoldSix{i}", [("Torch", 0, False)])
    make_shop(club, "StillStocked", [("Torch", 5, False)])
    six_count = query_count()
    assert one_count == six_count


# --- Favourites / Recent tabs ---


def test_ribbon_shows_on_favorites_tab(login, player, club, character):
    shop = make_shop(club, "FavSoldOut", [("Torch", 0, False)])
    shop_ct = ContentType.objects.get_for_model(Shop)
    FavoriteShop.objects.create(character=character, content_type=shop_ct, object_id=shop.pk)
    url = street_url(club) + "?tab=favorites"
    body = login(player).get(url).content.decode()
    assert "wm-sold-out-ribbon" in body
    assert "FavSoldOut" in body
