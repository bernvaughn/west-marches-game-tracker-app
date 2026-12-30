"""The Buy button is unavailable when the character cannot afford the quantity."""

import re

import pytest
from django.urls import reverse

from ledger.models import LedgerEntry
from ledger.services import Line, coin_balance, record
from player_characters.models import JunkMark

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2402")]
HX = {"HTTP_HX_REQUEST": "true"}


def shop_url(club, shop, stock):
    return reverse("shops:buy", args=[club.slug, shop.pk, stock.pk])


def stall_url(club, seller, item):
    return reverse("shops:player_shop_buy", args=[club.slug, seller.pk, item.pk])


@pytest.fixture
def seller(character, item):
    record(character, "award", [Line(item=item, quantity=5)])
    JunkMark.objects.create(character=character, item=item, quantity=5)
    character.shop_open = True
    character.save()
    return character


def button(body):
    return re.search(r'<button id="buy-submit"[^>]*>', body).group(0)


def short_line(body):
    return re.search(r'<p id="buy-short"[^>]*>(.*?)</p>', body, re.S)


def footer(body):
    return body.split("modal-footer")[1]


def test_shop_sheet_short_disables_buy(club, shop, always_open, stock, character, player, login):
    record(character, "award", [Line(coins=50)])
    body = login(player).get(shop_url(club, shop, stock), **HX).content.decode()
    assert " disabled" in button(body)
    assert 'aria-describedby="buy-short"' in button(body)
    assert "You need" in footer(body)
    assert "Sell junk" not in body


def test_shop_sheet_affordable_enables_buy(
    club, shop, always_open, stock, rich_character, player, login
):
    body = login(player).get(shop_url(club, shop, stock) + "?quantity=1", **HX).content.decode()
    assert "disabled" not in button(body)
    line = short_line(body)
    assert line.group(1) == ""
    assert " hidden" in body.split('id="buy-short"')[1].split(">")[0]


def test_shop_sheet_short_with_junk_offers_sell_junk(
    club, shop, always_open, stock, character, player, login, item
):
    record(character, "award", [Line(coins=50), Line(item=item, quantity=2)])
    JunkMark.objects.create(character=character, item=item, quantity=2)
    body = login(player).get(shop_url(club, shop, stock), **HX).content.decode()
    assert "Sell junk" in footer(body)
    assert "Your junk would sell for" in footer(body)


def test_shop_post_while_short_still_refused(
    club, shop, always_open, stock, character, player, login
):
    record(character, "award", [Line(coins=50)])
    before = coin_balance(character)
    resp = login(player).post(shop_url(club, shop, stock), {"quantity": 1}, **HX)
    assert "afford" in resp.content.decode()
    assert coin_balance(character) == before
    assert not LedgerEntry.objects.filter(kind="purchase").exists()


def test_stall_sheet_short_disables_buy(login, club, seller, other_character, item):
    record(other_character, "award", [Line(coins=100)])
    body = (
        login(other_character.owner.user)
        .get(stall_url(club, seller, item) + "?quantity=3", **HX)
        .content.decode()
    )
    assert " disabled" in button(body)
    assert "You need" in footer(body)


def test_stall_sheet_affordable_enables_buy(login, club, seller, other_character, item):
    record(other_character, "award", [Line(coins=1000)])
    body = (
        login(other_character.owner.user)
        .get(stall_url(club, seller, item) + "?quantity=1", **HX)
        .content.decode()
    )
    assert "disabled" not in button(body)
    assert short_line(body).group(1) == ""


def test_stall_sheet_short_with_junk_offers_sell_junk(login, club, seller, other_character, item):
    record(other_character, "award", [Line(coins=100), Line(item=item, quantity=2)])
    JunkMark.objects.create(character=other_character, item=item, quantity=2)
    body = (
        login(other_character.owner.user)
        .get(stall_url(club, seller, item) + "?quantity=3", **HX)
        .content.decode()
    )
    assert "Sell junk" in footer(body)
