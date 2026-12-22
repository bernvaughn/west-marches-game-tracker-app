import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from items.models import Item, ItemTag
from ledger.services import Line, record
from player_characters.models import FavoriteItem
from player_items.models import PlayerItem
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db]

DIVIDER = 'class="wm-inventory-divider'


@pytest.fixture
def owned(character, item, third_item):
    record(character, "award", [Line(item=item, quantity=1), Line(item=third_item, quantity=1)])
    return character


def sheet(login, player, club, character):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return login(player).get(url)


@pytest.mark.story("U361")
def test_tags_show_as_pills_and_untagged_has_none(club, login, player, owned, item, third_item):
    item.tags.add(ItemTag.objects.create(club=club, name="gear"))
    html = sheet(login, player, club, owned).content.decode()
    assert html.count('class="wm-inv-tags"') == 2
    assert html.count('class="wm-trait wm-trait--') == 1
    assert "gear" in html


@pytest.mark.story("U361")
def test_tag_queries_do_not_grow_with_items(club, login, player, character, item):
    tag = ItemTag.objects.create(club=club, name="gear")

    def count():
        with CaptureQueriesContext(connection) as ctx:
            sheet(login, player, club, character)
        return len(ctx)

    record(character, "award", [Line(item=item, quantity=1)])
    item.tags.add(tag)
    one = count()
    for n in range(4):
        extra = Item.objects.create(club=club, name=f"Extra {n}", value_cp=1)
        extra.tags.add(tag)
        record(character, "award", [Line(item=extra, quantity=1)])
    assert count() <= one + 2


@pytest.mark.story("U362")
def test_divider_between_favourite_and_other(club, login, player, owned, item):
    FavoriteItem.objects.create(character=owned, item=item)
    html = strip_tokens(sheet(login, player, club, owned))
    assert html.count(DIVIDER) == 1
    assert html.index("Rope") < html.index(DIVIDER) < html.index("Bow")


@pytest.mark.story("U362")
def test_no_divider_when_all_favourite(club, login, player, owned, item, third_item):
    FavoriteItem.objects.create(character=owned, item=item)
    FavoriteItem.objects.create(character=owned, item=third_item)
    assert DIVIDER not in sheet(login, player, club, owned).content.decode()


@pytest.mark.story("U362")
def test_no_divider_when_no_favourites(club, login, player, owned):
    assert DIVIDER not in sheet(login, player, club, owned).content.decode()


@pytest.mark.story("U362")
def test_divider_when_favourites_and_player_entry(club, login, player, owned, item, third_item):
    FavoriteItem.objects.create(character=owned, item=item)
    FavoriteItem.objects.create(character=owned, item=third_item)
    PlayerItem.objects.create(character=owned, name="Handkerchief", quantity=1, club=club)
    assert sheet(login, player, club, owned).content.decode().count(DIVIDER) == 1
