import pytest
from django.urls import reverse
from django.utils import timezone

from ledger.services import Line, record
from player_characters.models import JunkMark

pytestmark = pytest.mark.story("U1534")

LINE = "Have something you do not need?"


def town(club, user, login):
    return login(user).get(reverse("shops:index", args=[club.slug])).content.decode()


def open_stall(character, item):
    record(character, "award", [Line(item=item, quantity=3)])
    JunkMark.objects.create(character=character, item=item, quantity=2)
    character.shop_open = True
    character.save()


def test_town_without_open_stall_says_none_and_hints(club, player, character, login):
    body = town(club, player, login)
    assert "Players' stalls:" in body and "none are open today." in body
    assert LINE in body
    link = reverse("characters:detail", args=[club.slug, character.pk])
    assert f"{link}?tab=inventory#sheet-stall" in body


def test_town_lists_open_stall_without_hint_for_owner(club, player, character, item, login):
    open_stall(character, item)
    body = town(club, player, login)
    link = reverse("shops:player_shop", args=[club.slug, character.pk])
    assert f'href="{link}">{character.name}\'s stall</a>' in body
    assert "none are open today." not in body
    assert LINE not in body


def test_town_no_hint_for_dead_character(club, player, character, login):
    character.died_on = timezone.localdate()
    character.save()
    assert LINE not in town(club, player, login)
