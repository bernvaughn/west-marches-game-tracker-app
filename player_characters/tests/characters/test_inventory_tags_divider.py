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


FAVORITES_HEAD = 'data-inv-group-body="favorites"'
PACK_HEAD = 'data-inv-group-body="pack"'


@pytest.mark.story("U362")
def test_favorites_group_comes_before_pack(club, login, player, owned, item):
    FavoriteItem.objects.create(character=owned, item=item)
    html = strip_tokens(sheet(login, player, club, owned))
    assert html.index(FAVORITES_HEAD) < html.index("Rope") < html.index(PACK_HEAD)
    assert html.index(PACK_HEAD) < html.index("Bow")


@pytest.mark.story("U362")
def test_no_pack_group_when_all_favorite(club, login, player, owned, item, third_item):
    FavoriteItem.objects.create(character=owned, item=item)
    FavoriteItem.objects.create(character=owned, item=third_item)
    assert PACK_HEAD not in sheet(login, player, club, owned).content.decode()


@pytest.mark.story("U362")
def test_no_favorites_group_when_no_favorites(club, login, player, owned):
    assert FAVORITES_HEAD not in sheet(login, player, club, owned).content.decode()


@pytest.mark.story("U362")
def test_pack_group_when_favorites_and_player_entry(club, login, player, owned, item, third_item):
    FavoriteItem.objects.create(character=owned, item=item)
    FavoriteItem.objects.create(character=owned, item=third_item)
    PlayerItem.objects.create(character=owned, name="Handkerchief", quantity=1, club=club)
    assert PACK_HEAD in sheet(login, player, club, owned).content.decode()
