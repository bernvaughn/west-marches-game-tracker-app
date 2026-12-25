"""No page calls a player stall a shop."""

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from player_characters.models import JunkMark
from player_characters.player_shop import buy_from

pytestmark = [pytest.mark.story("U1541"), pytest.mark.django_db]

BAD = ("your shop", "my shop", "'s shop", "Player Shops", "Player shop")


def _urls(club, seller, rope):
    slug = club.slug
    return [
        reverse("shops:player_shop", args=[slug, seller.pk]),
        reverse("shops:player_shop_buy", args=[slug, seller.pk, rope.pk]),
        reverse("shops:index", args=[slug]),
        reverse("characters:detail", args=[slug, seller.pk]) + "?tab=inventory",
        reverse("accounts:player_dashboard", args=[slug]),
        reverse("ledger:character_history", args=[slug, seller.pk]),
    ]


def _check(client, urls):
    for url in urls:
        resp = client.get(url)
        assert resp.status_code == 200, url
        body = resp.content.decode()
        for text in BAD:
            assert text not in body, (url, text)


def test_stall_pages_say_stall(client, club, character, player, other_character, other_player):
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    record(character, "award", [Line(item=rope, quantity=3)])
    JunkMark.objects.create(character=character, item=rope, quantity=3)
    character.shop_open = True
    character.save()
    record(other_character, "award", [Line(coins=500)])
    buy_from(other_character, character, rope, 1, actor=other_player)
    urls = _urls(club, character, rope)
    client.force_login(player)
    _check(client, urls)
    client.force_login(other_player)
    _check(client, urls[:3])
