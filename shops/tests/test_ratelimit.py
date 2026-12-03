"""Rate-limit tests for the shop buy and sell views."""

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from accounts.models import Membership
from ledger.services import Line, record
from player_characters.models import Character
from shops.models import ShopStock

pytestmark = pytest.mark.django_db

SHOP_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "shop-ratelimit-tests",
    }
}


def buy_url(club, shop, stock):
    return reverse("shops:buy", args=[club.slug, shop.pk, stock.pk])


def sell_url(club, shop, item):
    return reverse("shops:sell_item", args=[club.slug, shop.id, item.id])


@pytest.fixture
def loot(character, item):
    record(character, "award", [Line(item=item, quantity=3)])
    return item


@override_settings(
    CACHES=SHOP_CACHE_SETTINGS,
    RATELIMIT_SHOP_BUY_ATTEMPTS=2,
    RATELIMIT_SHOP_BUY_WINDOW=60,
)
def test_buy_429_when_limit_exceeded(club, shop, always_open, stock, rich_character, player, login):
    """Buy returns 429 once a user exceeds the buy rate limit."""
    cache.clear()
    client = login(player)
    url = buy_url(club, shop, stock)
    for _ in range(2):
        resp = client.post(url, {"character": rich_character.pk, "quantity": 1})
        assert resp.status_code == 302, resp.content.decode()[:200]
    resp = client.post(url, {"character": rich_character.pk, "quantity": 1})
    assert resp.status_code == 429
    assert resp["Retry-After"]
    assert "Rate limit exceeded" in resp.content.decode()


@override_settings(
    CACHES=SHOP_CACHE_SETTINGS,
    RATELIMIT_SHOP_BUY_ATTEMPTS=2,
    RATELIMIT_SHOP_BUY_WINDOW=60,
)
def test_buy_succeeds_within_limit(club, shop, always_open, stock, rich_character, player, login):
    """Normal buy still succeeds within the rate limit."""
    cache.clear()
    client = login(player)
    url = buy_url(club, shop, stock)
    for _ in range(2):
        resp = client.post(url, {"character": rich_character.pk, "quantity": 1})
        assert resp.status_code == 302, resp.content.decode()[:200]


@override_settings(
    CACHES=SHOP_CACHE_SETTINGS,
    RATELIMIT_SHOP_BUY_ATTEMPTS=2,
    RATELIMIT_SHOP_BUY_WINDOW=60,
)
def test_buy_get_does_not_count(club, shop, always_open, stock, rich_character, player, login):
    """GET requests to the buy view do not count toward the limit."""
    cache.clear()
    client = login(player)
    url = buy_url(club, shop, stock)
    for _ in range(5):
        resp = client.get(url)
        assert resp.status_code == 200
    # The limit (2) is still fully available: two POSTs succeed.
    for _ in range(2):
        resp = client.post(url, {"character": rich_character.pk, "quantity": 1})
        assert resp.status_code == 302, resp.content.decode()[:200]
    resp = client.post(url, {"character": rich_character.pk, "quantity": 1})
    assert resp.status_code == 429


@override_settings(
    CACHES=SHOP_CACHE_SETTINGS,
    RATELIMIT_SHOP_SELL_ATTEMPTS=2,
    RATELIMIT_SHOP_SELL_WINDOW=60,
)
def test_sell_429_when_limit_exceeded(club, player, login, character, shop, always_open, loot):
    """Sell returns 429 once a user exceeds the sell rate limit."""
    cache.clear()
    client = login(player)
    url = sell_url(club, shop, loot)
    for _ in range(2):
        resp = client.post(url, {"character": character.id, "quantity": 1, "confirmed": "1"})
        assert resp.status_code == 302, resp.content.decode()[:200]
    resp = client.post(url, {"character": character.id, "quantity": 1, "confirmed": "1"})
    assert resp.status_code == 429
    assert resp["Retry-After"]
    assert "Rate limit exceeded" in resp.content.decode()


@override_settings(
    CACHES=SHOP_CACHE_SETTINGS,
    RATELIMIT_SHOP_SELL_ATTEMPTS=2,
    RATELIMIT_SHOP_SELL_WINDOW=60,
)
def test_sell_succeeds_within_limit(club, player, login, character, shop, always_open, loot):
    """Normal sell still succeeds within the rate limit."""
    cache.clear()
    client = login(player)
    url = sell_url(club, shop, loot)
    for _ in range(2):
        resp = client.post(url, {"character": character.id, "quantity": 1, "confirmed": "1"})
        assert resp.status_code == 302, resp.content.decode()[:200]


@override_settings(
    CACHES=SHOP_CACHE_SETTINGS,
    RATELIMIT_SHOP_SELL_ATTEMPTS=2,
    RATELIMIT_SHOP_SELL_WINDOW=60,
)
def test_sell_get_does_not_count(club, player, login, character, shop, always_open, loot):
    """GET requests to the sell view do not count toward the limit."""
    cache.clear()
    client = login(player)
    url = sell_url(club, shop, loot)
    resp = client.get(url)
    assert resp.status_code == 302
    for _ in range(2):
        resp = client.post(url, {"character": character.id, "quantity": 1, "confirmed": "1"})
        assert resp.status_code == 302, resp.content.decode()[:200]
    resp = client.post(url, {"character": character.id, "quantity": 1, "confirmed": "1"})
    assert resp.status_code == 429


@override_settings(
    CACHES=SHOP_CACHE_SETTINGS,
    RATELIMIT_SHOP_BUY_ATTEMPTS=2,
    RATELIMIT_SHOP_BUY_WINDOW=60,
)
def test_buy_limit_keyed_per_user_not_ip(
    club, shop, always_open, item, rich_character, player, other_player, login
):
    """The buy limit is keyed per user: another user can still buy after one user is limited."""
    cache.clear()
    stock = ShopStock.objects.create(shop=shop, item=item, quantity=10)
    url = buy_url(club, shop, stock)

    client_a = login(player)
    for _ in range(2):
        assert (
            client_a.post(url, {"character": rich_character.pk, "quantity": 1}).status_code == 302
        )
    resp_a = client_a.post(url, {"character": rich_character.pk, "quantity": 1})
    assert resp_a.status_code == 429  # user A is limited

    owner = Membership.objects.get(user=other_player, club=club)
    borin = Character.objects.create(club=club, owner=owner, name="Borin")
    record(borin, "award", [Line(coins=1000)])
    client_b = login(other_player)
    resp_b = client_b.post(url, {"character": borin.pk, "quantity": 1})
    assert resp_b.status_code == 302, resp_b.content.decode()[:200]  # user B is not limited
