"""The item sheet slots (export, import, grid) and the item list filter helper."""

import pytest
from django.test import RequestFactory
from django.urls import reverse

from items.listing import ItemListFilter
from items.models import Item, ItemTag
from sandbox.policy import BLOCKED_NAME_WORDS

pytestmark = [pytest.mark.story("U565"), pytest.mark.django_db]

NAMES = ["sheet_import_csv", "sheet_grid"]


def url(name, club):
    return reverse(f"items:{name}", args=[club.slug])


@pytest.mark.parametrize("name", [n for n in NAMES if n != "sheet_import_csv"])
def test_admin_gets_404(club, club_admin_client, name):
    assert club_admin_client.get(url(name, club)).status_code == 404


@pytest.mark.parametrize("name", [*NAMES, "sheet_export_csv"])
def test_player_gets_403(club, player, login, name):
    assert login(player).get(url(name, club)).status_code == 403


@pytest.mark.parametrize("name", [*NAMES, "sheet_export_csv"])
def test_anonymous_redirects(club, client, name):
    assert client.get(url(name, club)).status_code == 302


def test_admin_sheet_links(club, club_admin_client, player, login):
    links = club_admin_client.get(url("index", club)).context["sheet_links"]
    assert sorted(link["label"] for link in links) == ["Download CSV", "Import CSV"]
    assert login(player).get(url("index", club)).context["sheet_links"] == []


def test_blocked_words_match_names():
    for name in ("sheet_export_csv", "sheet_import_csv"):
        assert any(word in name for word in BLOCKED_NAME_WORDS)


def _filter(club, user, query, is_admin):
    request = RequestFactory().get(url("index", club), query)
    request.user = user
    request.club = club
    request.membership = user.memberships.get(club=club)
    return ItemListFilter.from_request(request, is_admin)


def test_filter_values(club, club_admin):
    tag = ItemTag.objects.create(club=club, name="Tool")
    a = Item.objects.create(club=club, name="A", value_cp=1, weight_hundredth_lb=500)
    b = Item.objects.create(club=club, name="B", value_cp=1, weight_hundredth_lb=100)
    c = Item.objects.create(club=club, name="C", value_cp=1, retired=True)
    a.tags.add(tag)
    b.tags.add(tag)

    f = _filter(club, club_admin, {"weight": "asc"}, True)
    assert [i.name for i in f.items] == ["B", "A"]
    assert f.weight_asc_url == "?weight=asc"
    f = _filter(club, club_admin, {"tag": [tag.pk, "x"], "retired": "1"}, True)
    assert {i.pk for i in f.items} == {a.pk, b.pk}
    assert f.filter_parts == [("tag", str(tag.pk))]
    assert f.active_filter_count == 1
    assert f.querystring() == f"?tag={tag.pk}&retired=1"
    f = _filter(club, club_admin, {"no_weight": "1", "retired": "1"}, True)
    assert [i.pk for i in f.items] == [c.pk]
    assert f.clear_url.endswith("?retired=1")
    f = _filter(club, club_admin, {"retired": "1"}, False)
    assert not f.show_retired
    assert c.pk not in {i.pk for i in f.items}
