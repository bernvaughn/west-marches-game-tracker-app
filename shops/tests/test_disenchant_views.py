import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from items.tests.factories import make_enchantment, make_generated_item
from ledger.coins import format_coins
from ledger.models import LedgerEntry
from ledger.services import Line, item_quantities, record
from ledger.tests.helpers import coin_plain

pytestmark = [pytest.mark.django_db, pytest.mark.story("U223")]

HX = {"HTTP_HX_REQUEST": "true"}
CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "disenchant-tests",
    }
}


@pytest.fixture
def owner(character, plus_one_longsword):
    record(character, "award", [Line(item=plus_one_longsword, quantity=1)])
    return character


@pytest.fixture
def ready(shop, always_open, enchantment_line):
    return shop


def url(club, shop, item):
    return reverse("shops:remove_enchantment", args=[club.slug, shop.pk, item.pk])


def detail(client, club, shop):
    return client.get(reverse("shops:detail", args=[club.slug, shop.pk])).content.decode()


def test_modal_shows_base_and_credit(club, player, login, owner, ready, plus_one_longsword):
    resp = login(player).get(url(club, ready, plus_one_longsword), **HX)
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "Remove enchantment" in body
    assert "Longsword" in body
    assert format_coins(500) in coin_plain(body)


def test_plain_get_redirects(club, player, login, owner, ready, plus_one_longsword):
    resp = login(player).get(url(club, ready, plus_one_longsword))
    assert resp.status_code == 302


def test_post_swaps_and_triggers(club, player, login, owner, ready, longsword, plus_one_longsword):
    resp = login(player).post(
        url(club, ready, plus_one_longsword), {"units": 1, "expected_credit": 500}, **HX
    )
    assert resp.status_code == 204
    assert "shopStockChanged" in resp["HX-Trigger"]
    assert item_quantities(owner)[longsword.pk] == 1
    assert LedgerEntry.objects.filter(kind="disenchanted").count() == 1


def test_stale_credit_rerenders(club, player, login, owner, ready, plus_one_longsword):
    resp = login(player).post(
        url(club, ready, plus_one_longsword), {"units": 1, "expected_credit": 1}, **HX
    )
    assert resp.status_code == 200
    assert "price changed" in resp.content.decode().lower()
    assert not LedgerEntry.objects.filter(kind="disenchanted").exists()


def test_404_for_closed_shop(
    club, player, login, owner, shop, enchantment_line, plus_one_longsword
):
    assert login(player).get(url(club, shop, plus_one_longsword), **HX).status_code == 404


def test_404_for_non_offering_shop(
    club, player, login, owner, shop, always_open, plus_one_longsword
):
    assert login(player).get(url(club, shop, plus_one_longsword), **HX).status_code == 404


def test_404_for_other_club_item(club, player, login, ready, other_club):
    from items.models import Item

    foreign = Item.objects.create(club=other_club, name="Foreign", value_cp=1)
    assert login(player).get(url(club, ready, foreign), **HX).status_code == 404


@override_settings(CACHES=CACHE, RATELIMIT_SHOP_SELL_ATTEMPTS=2, RATELIMIT_SHOP_SELL_WINDOW=60)
def test_rate_limit(club, player, login, owner, ready, plus_one_longsword):
    cache.clear()
    client = login(player)
    for _ in range(2):
        client.post(url(club, ready, plus_one_longsword), {"units": 1}, **HX)
    resp = client.post(url(club, ready, plus_one_longsword), {"units": 1}, **HX)
    assert resp.status_code == 429


def test_card_button_at_offering_shop(club, player, login, owner, ready, plus_one_longsword):
    body = detail(login(player), club, ready)
    assert f"Remove enchantment from {plus_one_longsword.name}" in body


def test_card_no_button_without_line(club, player, login, owner, shop, always_open):
    assert "Remove enchantment from" not in detail(login(player), club, shop)


def test_card_shows_reason_for_cursed(club, player, login, character, ready, longsword):
    curse = make_enchantment(club, name_pattern="{base} cursed", cannot_be_removed=True)
    cursed = make_generated_item(longsword, curse)
    record(character, "award", [Line(item=cursed, quantity=1)])
    body = detail(login(player), club, ready)
    assert "wm-inv-cannot-remove" in body
    assert f"{cursed.name} cannot be removed." in body
    assert "Remove enchantment from" not in body


@pytest.mark.story("U224")
def test_card_no_button_for_dead(club, player, login, owner, ready):
    from datetime import date

    owner.died_on = date(2026, 11, 14)
    owner.save(update_fields=["died_on", "death_note"])
    assert "Remove enchantment from" not in detail(login(player), club, ready)
