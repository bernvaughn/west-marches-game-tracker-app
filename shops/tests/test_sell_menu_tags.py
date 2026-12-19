from datetime import date

import pytest
from django.urls import reverse

from items.tests.factories import make_item_tag
from ledger.services import Line, record
from player_characters.models import JunkMark
from shops.models import Rotation

pytestmark = pytest.mark.django_db


@pytest.fixture
def open_shop(club, shop):
    Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1)).shops.add(shop)
    return shop


def card(client, club, shop):
    url = reverse("shops:detail", args=[club.slug, shop.id])
    b = client.get(url).content.decode()
    return b[b.index('id="your-inventory"') :]


def own(character, item, qty=3):
    record(character, "award", [Line(item=item, quantity=qty)])


@pytest.mark.story("U770")
def test_tags_show_as_sorted_pills(login, player, club, open_shop, character, item):
    own(character, item)
    item.tags.add(make_item_tag(club, "lighting"), make_item_tag(club, "containers"))
    c = card(login(player), club, open_shop)
    assert "wm-trait" in c and "wm-sheet-item-tags" in c
    assert c.index("containers") < c.index("lighting")


@pytest.mark.story("U770")
def test_no_tags_no_pills(login, player, club, open_shop, character, item):
    own(character, item)
    c = card(login(player), club, open_shop)
    assert "wm-trait-pills" not in c and "wm-sheet-item-tags" not in c


@pytest.mark.story("U770")
def test_junk_badge_with_capped_count(login, player, club, open_shop, character, item):
    own(character, item, 3)
    JunkMark.objects.create(character=character, item=item, quantity=9)
    c = card(login(player), club, open_shop)
    assert "Junk</" in c.split("<tbody>")[1] and "&times;3" in c


@pytest.mark.story("U770")
def test_unmarked_item_has_no_badge(login, player, club, open_shop, character, item):
    own(character, item)
    c = card(login(player), club, open_shop)
    assert "&times;" not in c.split("<tbody>")[1]


@pytest.mark.story("U770")
def test_query_count_does_not_grow_with_tagged_rows(
    login, player, club, open_shop, character, item
):
    from items.models import Item
    from shops.views.browse import _inventory_context

    def count_queries(n):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        for i in range(n):
            extra = Item.objects.create(club=club, name=f"Thing {n}-{i}", value_cp=10)
            extra.tags.add(make_item_tag(club, f"tag{n}-{i}"))
            own(character, extra, 1)
        with CaptureQueriesContext(connection) as ctx:
            _inventory_context(character, open_shop)
        return len(ctx)

    few = count_queries(2)
    many = count_queries(6)
    assert many <= few
