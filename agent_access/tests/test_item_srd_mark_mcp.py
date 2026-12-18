"""U718: search_items and get_item return is_srd."""

import pytest

from items.models import Item

pytestmark = [pytest.mark.story("U718"), pytest.mark.django_db]


def _data(res):
    return res["structuredContent"]


def test_search_items_and_get_item_return_is_srd(call, gm_connection, club):
    srd = Item.objects.create(club=club, name="Srdsword", value_cp=1, is_srd=True)
    own = Item.objects.create(club=club, name="Ownsword", value_cp=1)
    err, res = call(gm_connection[1], "search_items", query="sword")
    assert not err
    rows = {r["name"]: r for r in _data(res)["items"]}
    assert rows["Srdsword"]["is_srd"] is True
    assert rows["Ownsword"]["is_srd"] is False
    err, res = call(gm_connection[1], "get_item", item_id=srd.pk)
    assert _data(res)["is_srd"] is True
    err, res = call(gm_connection[1], "get_item", item_id=own.pk)
    assert _data(res)["is_srd"] is False
