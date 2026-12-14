"""Enchant modal view (U221, U222, U224)."""

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_enchantment
from ledger.models import LedgerEntry
from ledger.services import Line, record
from shops.models import ShopEnchantment

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


def url(club, shop, line):
    return reverse("shops:enchant", args=[club.slug, shop.pk, line.pk])


@pytest.fixture
def ready(always_open, rich_character, longsword):
    record(rich_character, "award", [Line(item=longsword, quantity=1)])
    return rich_character


@pytest.mark.story("U221")
def test_step_one_lists_only_eligible(club, shop, enchantment_line, ready, player, login):
    wand = Item.objects.create(club=club, name="Wand", value_cp=5, rarity="rare")
    record(ready, "award", [Line(item=wand, quantity=1)])
    resp = login(player).get(url(club, shop, enchantment_line), **HX)
    body = resp.content.decode()
    assert resp.status_code == 200 and "<html" not in body
    assert "Longsword" in body and "Wand" not in body
    page = login(player).get(url(club, shop, enchantment_line)).content.decode()
    assert "<html" in page


@pytest.mark.story("U221")
def test_step_two_shows_result_price_and_coins(
    club, shop, enchantment_line, ready, longsword, player, login
):
    resp = login(player).get(url(club, shop, enchantment_line) + f"?item={longsword.pk}", **HX)
    body = resp.content.decode()
    assert "Longsword +1" in body
    assert "Coins after" in body
    assert 'name="expected_price" value="1000"' in body


@pytest.mark.story("U221")
def test_post_enchants_and_triggers(club, shop, enchantment_line, ready, longsword, player, login):
    resp = login(player).post(
        url(club, shop, enchantment_line),
        {"item": longsword.pk, "units": 1, "expected_price": 1000},
        **HX,
    )
    assert resp.status_code == 204
    trigger = resp["HX-Trigger"]
    assert "shopStockChanged" in trigger and "appModalClose" in trigger
    assert LedgerEntry.objects.filter(kind="enchanted").count() == 1


@pytest.mark.story("U221")
def test_sold_out_shows_already_sold_no_submit(club, shop, enchantment_line, ready, player, login):
    ShopEnchantment.objects.filter(pk=enchantment_line.pk).update(quantity=0)
    body = login(player).get(url(club, shop, enchantment_line), **HX).content.decode()
    assert "Already sold" in body
    assert 'type="submit"' not in body


@pytest.mark.story("U221")
def test_stale_price_rerenders_at_new_price(
    club, shop, enchantment_line, ready, longsword, player, login
):
    resp = login(player).post(
        url(club, shop, enchantment_line),
        {"item": longsword.pk, "units": 1, "expected_price": 5},
        **HX,
    )
    body = resp.content.decode()
    assert resp.status_code == 200
    assert 'name="expected_price" value="1000"' in body
    assert not LedgerEntry.objects.filter(kind="enchanted").exists()


@pytest.mark.story("U221")
def test_short_coins_shows_error(
    club, shop, enchantment_line, always_open, character, longsword, player, login
):
    record(character, "award", [Line(item=longsword, quantity=1)])
    resp = login(player).post(
        url(club, shop, enchantment_line), {"item": longsword.pk, "units": 1}, **HX
    )
    assert "cannot afford" in resp.content.decode()
    assert not LedgerEntry.objects.filter(kind="enchanted").exists()


@pytest.mark.story("U222")
def test_quest_needed_item_warns_and_still_enchants(
    club, shop, enchantment_line, ready, longsword, player, login
):
    from quests.models import Quest, QuestRequirement

    quest = Quest.objects.create(club=club, name="Sword hunt")
    QuestRequirement.objects.create(quest=quest, item=longsword, quantity=1)
    client = login(player)
    assert "Needed for" in client.get(url(club, shop, enchantment_line), **HX).content.decode()
    two = client.get(url(club, shop, enchantment_line) + f"?item={longsword.pk}", **HX)
    assert "is needed for" in two.content.decode()
    resp = client.post(url(club, shop, enchantment_line), {"item": longsword.pk}, **HX)
    assert resp.status_code == 204


@pytest.mark.story("U222")
def test_choice_required_on_step_one(club, shop, always_open, ready, longsword, player, login):
    e = make_enchantment(
        club, name_pattern="{base} of Warding", flat_cp=10, choices=["Fire"], choice_label="Type"
    )
    line = ShopEnchantment.objects.create(shop=shop, enchantment=e, quantity=1)
    client = login(player)
    body = client.get(url(club, shop, line) + f"?item={longsword.pk}", **HX).content.decode()
    assert "Pick a type" in body
    body = client.get(url(club, shop, line) + f"?item={longsword.pk}&choice=Fire", **HX).content
    assert b"Longsword of Warding (Fire)" in body


@pytest.mark.story("U224")
def test_locked_character_sees_lock_message(
    club, shop, enchantment_line, always_open, locked_character, longsword, player, login
):
    record(locked_character, "award", [Line(item=longsword, quantity=1)])
    body = login(player).get(url(club, shop, enchantment_line), **HX).content.decode()
    assert "Claim" in body or "claim" in body


@pytest.mark.story("U221")
def test_cross_club_and_closed_are_404(
    club, shop, enchantment_line, other_shop, other_club, ready, player, login
):
    e = make_enchantment(other_club, name_pattern="{base} +9", flat_cp=1)
    line = ShopEnchantment.objects.create(shop=other_shop, enchantment=e, quantity=1)
    assert login(player).get(url(club, other_shop, line), **HX).status_code == 404


@pytest.mark.story("U221")
def test_closed_shop_404(club, shop, enchantment_line, player, login):
    assert login(player).get(url(club, shop, enchantment_line), **HX).status_code == 404


@pytest.mark.story("U221")
@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "enchant-ratelimit-tests",
        }
    },
    RATELIMIT_SHOP_BUY_ATTEMPTS=2,
    RATELIMIT_SHOP_BUY_WINDOW=60,
)
def test_rate_limited(club, shop, enchantment_line, ready, player, login):
    cache.clear()
    client = login(player)
    for _ in range(2):
        assert client.post(url(club, shop, enchantment_line), {}, **HX).status_code == 200
    assert client.post(url(club, shop, enchantment_line), {}, **HX).status_code == 429
