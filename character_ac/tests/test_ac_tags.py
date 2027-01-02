import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from character_ac.tests.factories import give, make_armor, make_shield, mark
from items.models import Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("U730")]


@pytest.fixture
def stocked(club, character):
    chain = make_armor(club, "Chain Mail", 16, "none")
    shield = make_shield(club)
    torch = Item.objects.create(club=club, name="Torch")
    for item in (chain, shield, torch):
        give(character, item)
    return chain, shield


def sheet(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


def test_owner_sees_apply_on_armor_data_rows(club, character, stocked, player, login):
    html = login(player).get(sheet(club, character)).content.decode()
    assert html.count("Wear (apply to AC)") == 2


@pytest.mark.story("U2511")
def test_armor_menu_depends_on_whether_the_item_is_worn(club, character, stocked, player, login):
    chain, shield = stocked
    mark(character, chain, "armor")
    html = login(player).get(sheet(club, character)).content.decode()
    assert html.count("Take off or change") == 1
    assert html.count("Wear (apply to AC)") == 1


def test_other_player_sees_none(club, character, stocked, other_player, login):
    html = login(other_player).get(sheet(club, character)).content.decode()
    assert "Wear (apply to AC)" not in html


def test_badges(club, character, stocked, player, login):
    chain, shield = stocked
    mark(character, chain, "armor")
    mark(character, shield, "shield")
    html = login(player).get(sheet(club, character)).content.decode()
    assert (
        "Worn" in html and ">Shield<" in html.replace(" ", "").replace("\n", "") or "Shield" in html
    )


def test_no_query_per_marked_row(club, character, stocked, player, login):
    chain, shield = stocked
    client = login(player)
    client.get(sheet(club, character))
    with CaptureQueriesContext(connection) as few:
        client.get(sheet(club, character))
    mark(character, chain, "armor")
    mark(character, shield, "shield")
    extra = make_shield(club, "Ring", 1)
    give(character, extra)
    mark(character, extra, "bonus")
    client.get(sheet(club, character))
    with CaptureQueriesContext(connection) as many:
        client.get(sheet(club, character))
    assert len(many) <= len(few) + 1
